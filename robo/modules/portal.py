import csv
import logging
import re
from collections.abc import Callable
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import (
    NoAlertPresentException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from modules import estado as est
from modules.lote import normalizar_valor

log = logging.getLogger(__name__)

# categoria (como aparece na tabela do portal) -> codigo do centro de custo
CENTROS_CUSTO = {
    "Tecnologia": "CC-100",
    "Limpeza": "CC-200",
    "Logistica": "CC-300",
    "Escritorio": "CC-400",
    "Marketing": "CC-500",
}

CAMPOS_PENDENCIAS = ["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"]
CAMPOS_APROVACOES = ["numero", "centro_custo", "status", "protocolo"]

LINHAS_XPATH = "//table[@id='tabela-faturas']/tbody/tr"


class ErroLogin(Exception):
    pass


class ErroAprovacao(Exception):
    pass


def _url(base: str, caminho: str) -> str:
    return base.rstrip("/") + "/" + caminho.lstrip("/")


# 1 - Driver
def criar_driver(headless: bool = False) -> webdriver.Chrome:
    opcoes = webdriver.ChromeOptions()
    if headless:
        opcoes.add_argument("--headless=new")
    return webdriver.Chrome(options=opcoes)


# 2 - Login
def fazer_login(driver: WebDriver, url: str, usuario: str, senha: str, timeout: float = 10) -> None:
    espera = WebDriverWait(driver, timeout)
    url_login = _url(url, "portal/login.html")
    driver.get(url_login)

    espera.until(EC.presence_of_element_located((By.ID, "usuario"))).send_keys(usuario)
    driver.find_element(By.CSS_SELECTOR, "input#senha").send_keys(senha)
    driver.find_element(By.XPATH, "//button[@id='entrar']").click()

    try:
        # Login certo sai da pagina de login; login errado fica nela.
        espera.until(EC.url_changes(url_login))
    except TimeoutException as erro:
        raise ErroLogin("Login nao concluiu: usuario/senha invalidos ou portal fora do ar") from erro


# 3 - Extrair as faturas pendentes (com paginacao)
def _pagina_pronta(driver: WebDriver, pagina: int, primeiro_anterior: str | None) -> bool:
    """A tabela carrega por JavaScript: so vale quando indicador, linhas e botao concordam."""
    info = driver.find_element(By.CSS_SELECTOR, "span#info-pagina").text
    m = re.search(r"Pagina (\d+) de (\d+)", info)
    if not m or int(m.group(1)) != pagina:
        return False
    linhas = driver.find_elements(By.XPATH, LINHAS_XPATH)
    if not linhas:
        return False
    if linhas[0].get_attribute("data-numero") == primeiro_anterior:
        return False  # ainda mostra a pagina anterior
    ultima = pagina == int(m.group(2))
    proxima_ativa = driver.find_element(By.CSS_SELECTOR, "button#proxima").is_enabled()
    return ultima != proxima_ativa  # na ultima pagina o botao tem que estar desabilitado


def _ler_pagina(driver: WebDriver) -> list[dict]:
    pendencias = []
    for linha in driver.find_elements(By.XPATH, LINHAS_XPATH):
        def celula(classe: str) -> str:
            return linha.find_element(By.CSS_SELECTOR, f"td.{classe}").text.strip()

        pendencias.append({
            "numero": linha.get_attribute("data-numero"),
            "fornecedor": celula("fornecedor"),
            "cnpj": celula("cnpj"),
            "categoria": celula("categoria"),
            "valor": normalizar_valor(celula("valor")),  # "3.200,00" -> 3200.0
            "vencimento": celula("vencimento"),
        })
    return pendencias


def extrair_pendencias(driver: WebDriver, url: str, timeout: float = 10) -> list[dict]:
    espera = WebDriverWait(driver, timeout, ignored_exceptions=(StaleElementReferenceException,))
    driver.get(_url(url, "portal/faturas.html"))

    pendencias = []
    pagina = 1
    primeiro_anterior = None
    while True:
        espera.until(lambda d: _pagina_pronta(d, pagina, primeiro_anterior))
        linhas = _ler_pagina(driver)
        pendencias.extend(linhas)
        proxima = driver.find_element(By.CSS_SELECTOR, "button#proxima")
        if not proxima.is_enabled():  # ultima pagina: o botao fica desabilitado (nao some)
            break
        primeiro_anterior = linhas[0]["numero"]
        proxima.click()
        pagina += 1
    log.info("%d faturas pendentes lidas em %d pagina(s)", len(pendencias), pagina)
    return pendencias


# 4 - Aprovar uma fatura
def _voltar_para(driver: WebDriver, janela_original: str) -> None:
    """Fecha abas extras, descarta alerta pendente e volta para a aba original."""
    try:
        driver.switch_to.alert.dismiss()
    except NoAlertPresentException:
        pass
    for janela in driver.window_handles:
        if janela != janela_original:
            driver.switch_to.window(janela)
            driver.close()
    driver.switch_to.window(janela_original)
    driver.switch_to.default_content()


def aprovar_fatura(driver: WebDriver, url: str, fatura: dict, centro_custo: str, ra: str,
                   timeout: float = 10) -> str:
    """Aprova a fatura no portal e devolve o protocolo."""
    espera = WebDriverWait(driver, timeout)
    numero = fatura["numero"]
    janela_original = driver.current_window_handle

    driver.get(_url(url, f"portal/aprovar.html?numero={numero}"))
    espera.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, "span#numero"), numero))

    Select(espera.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "select#centro-custo")))
           ).select_by_value(centro_custo)

    # A observacao fica dentro de um iframe: entra, escreve e volta.
    espera.until(EC.frame_to_be_available_and_switch_to_it((By.XPATH, "//iframe[@id='frame-observacao']")))
    try:
        area = espera.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "textarea#observacao")))
        area.clear()
        area.send_keys(f"Aprovado pelo robo - RA {ra}")
    finally:
        driver.switch_to.default_content()

    abas_antes = set(driver.window_handles)
    driver.find_element(By.XPATH, "//button[@id='aprovar']").click()
    espera.until(EC.alert_is_present())
    driver.switch_to.alert.accept()

    try:
        # Aprovada: aparece o link do comprovante, e o clique nele abre a nova aba.
        espera.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a#link-comprovante"))).click()
        espera.until(EC.number_of_windows_to_be(len(abas_antes) + 1))
    except TimeoutException as erro:
        # Aprovacao recusada: o link nem aparece e o div#resultado mostra o motivo.
        mensagem = driver.find_element(By.CSS_SELECTOR, "div#resultado").text.strip()
        raise ErroAprovacao(mensagem or "o link do comprovante nao apareceu") from erro

    nova_aba = (set(driver.window_handles) - abas_antes).pop()
    driver.switch_to.window(nova_aba)
    try:
        espera.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, "div#comprovante"), "PRT-"))
        texto = driver.find_element(By.XPATH, "//div[@id='comprovante']").text
        protocolo = re.search(r"PRT-[0-9A-Za-z]+", texto).group(0)
    finally:
        driver.close()
        driver.switch_to.window(janela_original)
    return protocolo


# 5 - Fluxo completo
def salvar_csv(linhas: list[dict], caminho: Path, campos: list[str]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        for linha in linhas:
            # valor com 2 casas, como no resto do projeto
            escritor.writerow({**linha, **({"valor": f"{linha['valor']:.2f}"}
                                           if isinstance(linha.get("valor"), float) else {})})


def _processar_fatura(driver: WebDriver, url: str, fatura: dict, ra: str, limite_alcada: float,
                      estado: dict, caminho_estado: str, timeout: float) -> dict:
    numero = fatura["numero"]
    resultado = {"numero": numero, "centro_custo": "", "protocolo": "", "status": ""}

    anterior = est.consultar(estado, "portal", numero)
    if anterior:  # idempotencia: ja aprovada, nao aprova de novo e mantem centro e protocolo
        return {"numero": numero, "centro_custo": anterior["centro_custo"],
                "protocolo": anterior["protocolo"], "status": "APROVADA"}

    if fatura["valor"] is None:
        log.error("%s: valor ilegivel, fatura nao aprovada", numero)
        return {**resultado, "status": "FALHA"}
    if fatura["valor"] > limite_alcada:
        log.warning("%s: R$ %.2f acima da alcada, aguarda um humano", numero, fatura["valor"])
        return {**resultado, "status": "AGUARDANDO_HUMANO"}

    centro_custo = CENTROS_CUSTO.get(fatura["categoria"])
    if centro_custo is None:
        log.error("%s: categoria %r sem centro de custo", numero, fatura["categoria"])
        return {**resultado, "status": "FALHA"}

    janela_original = driver.current_window_handle
    try:
        protocolo = aprovar_fatura(driver, url, fatura, centro_custo, ra, timeout)
    except Exception as erro:  # uma falha nao derruba o lote: registra e segue
        log.error("%s: falha ao aprovar (%s: %s)", numero, type(erro).__name__, erro)
        try:
            _voltar_para(driver, janela_original)
        except Exception:
            log.exception("%s: nao consegui voltar para a aba original", numero)
        return {**resultado, "centro_custo": centro_custo, "status": "FALHA"}

    est.marcar_concluido(estado, "portal", numero,
                         {"status": "APROVADA", "centro_custo": centro_custo, "protocolo": protocolo})
    est.salvar(estado, caminho_estado)
    log.info("%s aprovada: %s, protocolo %s", numero, centro_custo, protocolo)
    return {"numero": numero, "centro_custo": centro_custo, "protocolo": protocolo, "status": "APROVADA"}


def executar_portal(url: str, usuario: str, senha: str, ra: str, limite_alcada: float,
                    saida_dir: str, caminho_estado: str, timeout: float = 10,
                    criar_driver_fn: Callable[[], WebDriver] = criar_driver) -> list[dict]:
    estado = est.carregar(caminho_estado)
    saida = Path(saida_dir)
    resultados = []

    driver = criar_driver_fn()
    try:
        fazer_login(driver, url, usuario, senha, timeout)
        pendencias = extrair_pendencias(driver, url, timeout)
        salvar_csv(pendencias, saida / "portal_pendencias.csv", CAMPOS_PENDENCIAS)
        for fatura in pendencias:
            resultados.append(_processar_fatura(driver, url, fatura, ra, limite_alcada,
                                                estado, caminho_estado, timeout))
        # O CSV so tem os status do enunciado (APROVADA / AGUARDANDO_HUMANO).
        # FALHA fica no log e nao entra no arquivo (nem na contagem de aprovacoes do e-mail).
        salvar_csv([r for r in resultados if r["status"] != "FALHA"],
                   saida / "portal_aprovacoes.csv", CAMPOS_APROVACOES)
    finally:
        driver.quit()
    return resultados