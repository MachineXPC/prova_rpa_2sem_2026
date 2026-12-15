"""Comando desktop: lanca no ERP desktop, pela tela, os pagamentos APROVADO do lote."""
import csv
import logging
import time
from pathlib import Path

import pyautogui
import pygetwindow

from config import settings

log = logging.getLogger(__name__)

STATUS_APROVADO = "APROVADO"
PAUSA_ENTRE_ACOES = 0.3  # segundos que o pyautogui espera depois de cada acao
PAUSA_APOS_ATIVAR = 0.5  # tempo para o Windows passar o foco para a janela do ERP

# Colunas do lote_resultado.csv que a tela do ERP precisa, na ordem em que sao digitadas.
CAMPO_ID = "id_pagamento"
CAMPOS_PAGAMENTO = (CAMPO_ID, "cnpj", "valor", "vencimento")

ARQUIVO_ANTES = "antes.png"
ARQUIVO_DEPOIS = "depois.png"


def ler_aprovados(caminho_csv: str) -> list[dict]:
    """Devolve so as linhas APROVADO do lote_resultado.csv, na ordem do arquivo."""
    with open(caminho_csv, encoding="utf-8-sig", newline="") as f:
        return [linha for linha in csv.DictReader(f) if linha.get("status") == STATUS_APROVADO]


def formatar_valor(valor: str) -> str:
    """O ERP espera virgula decimal: "1250.00" vira "1250,00"."""
    return valor.replace(".", ",")


def ativar_janela(titulo: str) -> bool:
    """Traz a janela do ERP para a frente. Devolve False se ela nao for encontrada."""
    # getWindowsWithTitle compara por trecho do titulo: um titulo vazio casaria com TODAS as janelas.
    if not titulo.strip():
        log.error("Titulo da janela do ERP vazio: defina JANELA_ERP no .env")
        return False

    janelas = pygetwindow.getWindowsWithTitle(titulo)
    if not janelas:
        log.error("Janela do ERP %r nao encontrada: abra o ERP antes de rodar o desktop", titulo)
        return False
    if len(janelas) > 1:
        log.warning("%d janelas com %r no titulo: usando a primeira", len(janelas), titulo)

    janela = janelas[0]
    if janela.isMinimized:
        janela.restore()
    try:
        janela.activate()
    except pygetwindow.PyGetWindowException as erro:
        # No Windows o activate() pode levantar erro mesmo quando o foco passou para a janela.
        if not janela.isActive:
            log.error("Nao foi possivel ativar a janela %r: %s", titulo, erro)
            return False
        log.warning("activate() avisou %s, mas a janela %r ficou ativa", erro, titulo)
    return True


def lancar_pagamento(pagamento: dict) -> None:
    """Digita um pagamento na tela do ERP: ID, CNPJ, valor e vencimento, e confirma com Enter."""
    pyautogui.write(str(pagamento[CAMPO_ID]))
    pyautogui.press("tab")
    pyautogui.write(pagamento["cnpj"])
    pyautogui.press("tab")
    pyautogui.write(formatar_valor(pagamento["valor"]))
    pyautogui.press("tab")
    pyautogui.write(pagamento["vencimento"])
    pyautogui.press("enter")


def executar_desktop(caminho_csv: str, pasta_evidencias: str, titulo_janela: str | None = None) -> int:
    """Lanca os pagamentos APROVADO no ERP desktop e devolve quantos foram lancados.

    Devolve 0 sem digitar nada se nao houver pagamento aprovado ou se a janela do ERP
    nao estiver aberta. Mover o mouse para um canto da tela interrompe tudo (FAILSAFE).
    """
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = PAUSA_ENTRE_ACOES
    titulo = settings.JANELA_ERP if titulo_janela is None else titulo_janela

    aprovados = ler_aprovados(caminho_csv)
    if not aprovados:
        log.info("Nenhum pagamento APROVADO em %s: nada a lancar", caminho_csv)
        return 0
    faltando = [campo for campo in CAMPOS_PAGAMENTO if campo not in aprovados[0]]
    if faltando:
        # Falha antes de tocar na tela: digitar com coluna faltando desalinharia os campos do ERP.
        raise ValueError(f"Colunas ausentes em {caminho_csv}: {', '.join(faltando)}")

    if not ativar_janela(titulo):
        return 0
    time.sleep(PAUSA_APOS_ATIVAR)

    pasta = Path(pasta_evidencias)
    pasta.mkdir(parents=True, exist_ok=True)
    pyautogui.screenshot(str(pasta / ARQUIVO_ANTES))

    lancados = 0
    for pagamento in aprovados:
        lancar_pagamento(pagamento)
        lancados += 1
        log.info("Pagamento %s lancado no ERP desktop (%d/%d)",
                 pagamento[CAMPO_ID], lancados, len(aprovados))

    pyautogui.screenshot(str(pasta / ARQUIVO_DEPOIS))
    return lancados