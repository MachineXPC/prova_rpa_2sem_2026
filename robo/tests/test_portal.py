import csv
from types import SimpleNamespace

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.service import Service

from modules import estado, portal
from modules.portal import CENTROS_CUSTO, ErroAprovacao, ErroLogin

try:
    from tests.portal_falso import PortalFalso, SENHA, USUARIO
except ImportError:  # pytest sem pacote "tests"
    from portal_falso import PortalFalso, SENHA, USUARIO

RA = "6326017"
LIMITE = 10000.00


# ====================================================================
# Parte 1: regras do fluxo, sem navegador (driver e portal simulados)
# ====================================================================

def _fatura(numero="FT-1", categoria="Tecnologia", valor=100.0):
    return {"numero": numero, "fornecedor": "X", "cnpj": "1", "categoria": categoria,
            "valor": valor, "vencimento": "01/01/2026"}


@pytest.fixture
def sem_navegador(monkeypatch):
    chamadas = []

    def falso_aprovar(driver, url, fatura, centro_custo, ra, timeout=10):
        chamadas.append((fatura["numero"], centro_custo, ra))
        return "PRT-" + fatura["numero"].replace("-", "")

    monkeypatch.setattr(portal, "aprovar_fatura", falso_aprovar)
    monkeypatch.setattr(portal, "_voltar_para", lambda driver, janela: None)
    return chamadas


def _processar(fatura, estado_dict, caminho, limite=LIMITE):
    driver = SimpleNamespace(current_window_handle="aba-1")
    return portal._processar_fatura(driver, "http://x", fatura, RA, limite, estado_dict, str(caminho), 1)


def test_mapa_categoria_centro_de_custo():
    assert CENTROS_CUSTO == {"Tecnologia": "CC-100", "Limpeza": "CC-200", "Logistica": "CC-300",
                             "Escritorio": "CC-400", "Marketing": "CC-500"}


def test_valor_no_limite_aprova_e_acima_aguarda_humano(sem_navegador, tmp_path):
    caminho = tmp_path / "estado.json"
    e = {}
    r1 = _processar(_fatura("FT-1", valor=10000.00), e, caminho)
    r2 = _processar(_fatura("FT-2", valor=10000.01), e, caminho)
    assert (r1["status"], r1["centro_custo"]) == ("APROVADA", "CC-100")
    assert (r2["status"], r2["protocolo"]) == ("AGUARDANDO_HUMANO", "")
    assert [c[0] for c in sem_navegador] == ["FT-1"]  # a maior nem chega ao portal


def test_aprovacao_registra_no_estado_etapa_portal(sem_navegador, tmp_path):
    caminho = tmp_path / "estado.json"
    _processar(_fatura("FT-1", categoria="Marketing"), {}, caminho)
    salvo = estado.carregar(str(caminho))
    assert salvo["portal"]["FT-1"] == {"status": "APROVADA", "centro_custo": "CC-500",
                                       "protocolo": "PRT-FT1"}


def test_ja_aprovada_nao_aprova_de_novo_e_mantem_centro_e_protocolo(sem_navegador, tmp_path):
    e = {"portal": {"FT-1": {"status": "APROVADA", "centro_custo": "CC-300", "protocolo": "PRT-ANTIGO"}}}
    r = _processar(_fatura("FT-1", categoria="Tecnologia"), e, tmp_path / "estado.json")
    assert r == {"numero": "FT-1", "centro_custo": "CC-300", "protocolo": "PRT-ANTIGO",
                 "status": "APROVADA"}
    assert sem_navegador == []


def test_categoria_desconhecida_vira_falha_sem_ir_ao_portal(sem_navegador, tmp_path):
    r = _processar(_fatura(categoria="Jardinagem"), {}, tmp_path / "estado.json")
    assert r["status"] == "FALHA"
    assert sem_navegador == []


def test_valor_ilegivel_vira_falha(sem_navegador, tmp_path):
    assert _processar(_fatura(valor=None), {}, tmp_path / "estado.json")["status"] == "FALHA"


def test_falha_na_aprovacao_registra_e_nao_entra_no_estado(monkeypatch, tmp_path, caplog):
    def quebra(*args, **kwargs):
        raise ErroAprovacao("centro de custo invalido")

    voltou = []
    monkeypatch.setattr(portal, "aprovar_fatura", quebra)
    monkeypatch.setattr(portal, "_voltar_para", lambda driver, janela: voltou.append(janela))
    e = {}
    with caplog.at_level("ERROR"):
        r = _processar(_fatura("FT-9"), e, tmp_path / "estado.json")
    assert (r["status"], r["centro_custo"]) == ("FALHA", "CC-100")
    assert "portal" not in e
    assert "FT-9" in caplog.text and "centro de custo invalido" in caplog.text
    assert voltou == ["aba-1"]  # tentou voltar para a aba original


def _driver_falso():
    return SimpleNamespace(saiu=False, quit=lambda: None)


def test_executar_portal_sempre_fecha_o_driver(monkeypatch, tmp_path):
    fechou = []
    driver = SimpleNamespace(quit=lambda: fechou.append(True))

    def login_quebrado(*args, **kwargs):
        raise ErroLogin("senha errada")

    monkeypatch.setattr(portal, "fazer_login", login_quebrado)
    with pytest.raises(ErroLogin):
        portal.executar_portal("http://x", "u", "s", RA, LIMITE, str(tmp_path), str(tmp_path / "e.json"),
                               criar_driver_fn=lambda: driver)
    assert fechou == [True]


def test_falha_fica_fora_do_csv_de_aprovacoes(monkeypatch, tmp_path, sem_navegador):
    driver = SimpleNamespace(quit=lambda: None, current_window_handle="aba-1")
    monkeypatch.setattr(portal, "fazer_login", lambda *a, **k: None)
    monkeypatch.setattr(portal, "extrair_pendencias", lambda *a, **k: [
        _fatura("FT-1", "Tecnologia", 100.0), _fatura("FT-2", "Jardinagem", 100.0)])  # categoria sem CC
    resultados = portal.executar_portal("http://x", "u", "s", RA, LIMITE, str(tmp_path / "saida"),
                                        str(tmp_path / "e.json"), criar_driver_fn=lambda: driver)
    assert [r["status"] for r in resultados] == ["APROVADA", "FALHA"]  # o retorno mostra a falha
    with open(tmp_path / "saida" / "portal_aprovacoes.csv", encoding="utf-8", newline="") as f:
        assert [l["numero"] for l in csv.DictReader(f)] == ["FT-1"]  # o arquivo nao


def test_executar_portal_gera_os_dois_csv(monkeypatch, tmp_path, sem_navegador):
    driver = SimpleNamespace(quit=lambda: None, current_window_handle="aba-1")
    monkeypatch.setattr(portal, "fazer_login", lambda *a, **k: None)
    monkeypatch.setattr(portal, "extrair_pendencias", lambda *a, **k: [
        _fatura("FT-1", "Tecnologia", 3200.0), _fatura("FT-2", "Marketing", 25000.0)])
    resultados = portal.executar_portal("http://x", "u", "s", RA, LIMITE, str(tmp_path / "saida"),
                                        str(tmp_path / "e.json"), criar_driver_fn=lambda: driver)
    assert [r["status"] for r in resultados] == ["APROVADA", "AGUARDANDO_HUMANO"]

    with open(tmp_path / "saida" / "portal_pendencias.csv", encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert list(linhas[0]) == ["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"]
    assert linhas[0]["valor"] == "3200.00"
    with open(tmp_path / "saida" / "portal_aprovacoes.csv", encoding="utf-8", newline="") as f:
        aprov = list(csv.DictReader(f))
    assert list(aprov[0]) == ["numero", "centro_custo", "status", "protocolo"]
    assert [a["status"] for a in aprov] == ["APROVADA", "AGUARDANDO_HUMANO"]


# ====================================================================
# Parte 2: com um Chrome de verdade contra a replica do portal
# ====================================================================

def _abrir_chrome():
    opcoes = webdriver.ChromeOptions()
    for arg in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage"):
        opcoes.add_argument(arg)
    servico = None
    try:  # so para ambientes onde o chromedriver precisa ser fornecido a parte
        import chromedriver_py
        servico = Service(chromedriver_py.binary_path)
    except ImportError:
        pass
    return webdriver.Chrome(service=servico, options=opcoes) if servico else webdriver.Chrome(options=opcoes)


@pytest.fixture
def navegador():
    try:
        driver = _abrir_chrome()
    except WebDriverException as erro:
        pytest.skip(f"Chrome/chromedriver indisponivel: {str(erro)[:80]}")
    yield driver
    try:
        driver.quit()
    except Exception:  # ja fechado pelo proprio teste
        pass


@pytest.fixture
def site():
    servidor = PortalFalso(atraso=0.3).iniciar()
    yield servidor
    servidor.parar()


def test_login_certo_sai_da_pagina_de_login(navegador, site):
    portal.fazer_login(navegador, site.url, USUARIO, SENHA, timeout=10)
    assert "login.html" not in navegador.current_url


def test_login_errado_levanta_erro_login(navegador, site):
    with pytest.raises(ErroLogin):
        portal.fazer_login(navegador, site.url, USUARIO, "senha-errada", timeout=3)


def test_extrair_pendencias_le_as_duas_paginas(navegador, site):
    portal.fazer_login(navegador, site.url, USUARIO, SENHA)
    pendencias = portal.extrair_pendencias(navegador, site.url)
    assert [p["numero"] for p in pendencias] == [f"FT-50{i:02d}" for i in range(1, 14)]
    assert pendencias[0] == {"numero": "FT-5001", "fornecedor": "Alfa Tecnologia Ltda",
                             "cnpj": "11.222.333/0001-81", "categoria": "Tecnologia",
                             "valor": 3200.0, "vencimento": "02/12/2026"}
    assert pendencias[11]["valor"] == 10000.01  # "10.000,01" lido como numero


def test_aprovar_fatura_devolve_protocolo_e_volta_para_a_aba_original(navegador, site):
    portal.fazer_login(navegador, site.url, USUARIO, SENHA)
    protocolo = portal.aprovar_fatura(navegador, site.url, _fatura("FT-5001"), "CC-100", RA)
    assert protocolo.startswith("PRT-") and len(protocolo) == 12
    assert site.aprovacoes == [{"numero": "FT-5001", "centro_custo": "CC-100",
                                "observacao": f"Aprovado pelo robo - RA {RA}", "protocolo": protocolo}]
    assert len(navegador.window_handles) == 1  # aba do comprovante foi fechada
    assert "aprovar.html" in navegador.current_url


def test_aprovar_fatura_com_erro_do_portal_levanta_com_a_mensagem(navegador, site):
    site.falhar.add("FT-5001")
    portal.fazer_login(navegador, site.url, USUARIO, SENHA)
    with pytest.raises(ErroAprovacao, match="erro simulado"):
        portal.aprovar_fatura(navegador, site.url, _fatura("FT-5001"), "CC-100", RA, timeout=3)


def test_fluxo_completo_com_falha_no_meio_e_segunda_execucao(navegador, site, tmp_path):
    site.falhar.add("FT-5009")
    caminho_estado = str(tmp_path / "estado" / "estado.json")
    saida = str(tmp_path / "saida")
    fechamentos = []
    quit_original = navegador.quit
    navegador.quit = lambda: (fechamentos.append(True), quit_original())

    r1 = portal.executar_portal(site.url, USUARIO, SENHA, RA, LIMITE, saida, caminho_estado,
                                timeout=4, criar_driver_fn=lambda: navegador)
    status = {r["numero"]: r["status"] for r in r1}
    assert [n for n, s in status.items() if s == "AGUARDANDO_HUMANO"] == ["FT-5003", "FT-5008", "FT-5012"]
    assert status["FT-5009"] == "FALHA"  # falhou, mas o resto seguiu
    assert sum(s == "APROVADA" for s in status.values()) == 9
    assert len(site.aprovacoes) == 9
    assert list(estado.carregar(caminho_estado)["portal"]) == [
        n for n, s in status.items() if s == "APROVADA"]
    assert fechamentos == [True]  # driver.quit() foi chamado no finally

    protocolos_1 = {r["numero"]: r["protocolo"] for r in r1 if r["status"] == "APROVADA"}

    # Segunda execucao, navegador novo: o portal volta a aceitar FT-5009.
    site.falhar.clear()
    navegador2 = _abrir_chrome()
    try:
        r2 = portal.executar_portal(site.url, USUARIO, SENHA, RA, LIMITE, saida, caminho_estado,
                                    timeout=4, criar_driver_fn=lambda: navegador2)
    finally:
        try:
            navegador2.quit()
        except Exception:  # ja fechado pelo executar_portal
            pass
    status2 = {r["numero"]: r["status"] for r in r2}
    assert sum(s == "APROVADA" for s in status2.values()) == 10  # as 9 de antes + FT-5009
    assert len(site.aprovacoes) == 10  # so FT-5009 foi ao portal de novo
    for r in r2:
        if r["numero"] in protocolos_1:
            assert r["protocolo"] == protocolos_1[r["numero"]]  # mantem o protocolo
    with open(tmp_path / "saida" / "portal_aprovacoes.csv", encoding="utf-8", newline="") as f:
        csv2 = list(csv.DictReader(f))
    assert list(csv2[0]) == ["numero", "centro_custo", "status", "protocolo"]
    assert {l["status"] for l in csv2} == {"APROVADA", "AGUARDANDO_HUMANO"}
    assert len(csv2) == 13