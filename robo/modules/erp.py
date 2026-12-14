import csv
import logging
import queue
import threading
from pathlib import Path

import pandas as pd
import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from modules import estado as est

log = logging.getLogger(__name__)


class ErroTemporario(Exception):
    """503 ou erro de conexao: vale a pena tentar de novo."""


# ---------------------------------------------------------------
# Pontos que dependem da API do servidor (sistema/servidor.py).
# Se o servidor usar outros nomes de campo, e so mexer aqui.
# ---------------------------------------------------------------
def montar_payload(fatura: dict) -> dict:
    return {
        "numero": fatura["numero"],
        "documento": fatura["documento"],
        "vencimento": fatura["vencimento"],
        "valor_brl": fatura["valor_brl"],
    }


def extrair_id(resposta: requests.Response) -> str:
    # O servidor responde 201 com {"id_erp": "ERP-XXXXXX", "numero": "..."}.
    try:
        return str(resposta.json().get("id_erp", ""))
    except (ValueError, AttributeError):
        return ""


# 4.1 - Ler as faturas do relatorio
def ler_faturas(caminho_relatorio: str) -> list[dict]:
    df = pd.read_excel(caminho_relatorio, sheet_name="faturas", dtype=str)
    faturas = []
    for _, linha in df.iterrows():
        if pd.isna(linha["valor_brl"]):
            continue  # sem valor em reais (ex.: USD sem cotacao): nao lanca
        if pd.isna(linha["numero"]):
            log.warning("Fatura %s sem numero: nao sera lancada", linha["arquivo"])
            continue
        faturas.append({
            "numero": linha["numero"],
            "documento": None if pd.isna(linha["documento"]) else linha["documento"],
            "vencimento": None if pd.isna(linha["vencimento"]) else linha["vencimento"],
            "valor_brl": round(float(linha["valor_brl"]), 2),
        })
    return faturas


# 4.2 - Enviar uma fatura (uma tentativa)
def _post(fatura: dict, url: str, token: str, timeout: float) -> tuple[str, str]:
    try:
        resposta = requests.post(
            url,
            json=montar_payload(fatura),
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as erro:
        raise ErroTemporario(f"erro de conexao: {erro!r}") from erro

    if resposta.status_code == 201:
        return "LANCADO", extrair_id(resposta)
    if resposta.status_code == 409:
        return "JA_LANCADO", extrair_id(resposta)
    if resposta.status_code == 503:
        raise ErroTemporario("HTTP 503")
    # 400, 401 e qualquer outro codigo: falha sem repetir
    log.warning("%s: HTTP %s", fatura["numero"], resposta.status_code)
    return "FALHA", ""


# 4.3 - Retry com tenacity
def enviar_fatura(fatura: dict, url: str, token: str, timeout: float,
                  max_tentativas: int, espera: float = 0.5) -> dict:
    tentativas = 0

    @retry(
        stop=stop_after_attempt(max_tentativas),
        wait=wait_exponential(multiplier=espera, max=8),
        retry=retry_if_exception_type(ErroTemporario),
        reraise=True,
    )
    def tentar() -> tuple[str, str]:
        nonlocal tentativas
        tentativas += 1
        return _post(fatura, url, token, timeout)

    try:
        status, id_erp = tentar()
    except ErroTemporario as erro:
        log.error("%s: desistiu apos %d tentativas (%s)", fatura["numero"], tentativas, erro)
        status, id_erp = "FALHA", ""

    return {
        "numero": fatura["numero"],
        "status": status,
        "id_erp": id_erp,
        "tentativas": tentativas,
    }


# 4.4 - Fila com workers
def _registrar_estado(estado: dict | None, caminho_estado: str | None, resultado: dict) -> None:
    """Chamar sempre com a trava segurada. So LANCADO e JA_LANCADO entram no estado."""
    if estado is None or resultado["status"] not in ("LANCADO", "JA_LANCADO"):
        return
    est.marcar_concluido(estado, "erp", resultado["numero"],
                         {"status": resultado["status"], "id_erp": resultado["id_erp"]})
    if caminho_estado:
        est.salvar(estado, caminho_estado)  # a cada item: interrupcao nao perde o que ja foi feito


def _worker(fila: queue.Queue, resultados: list, trava: threading.Lock, parar: threading.Event,
            estado: dict | None, caminho_estado: str | None, **envio) -> None:
    while True:
        item = fila.get()
        try:
            if item is None:  # sinal de encerramento
                return
            if parar.is_set():  # interrompido: descarta o que sobrou na fila
                continue
            indice, fatura = item
            try:
                resultado = enviar_fatura(fatura, **envio)
            except Exception:
                # Um erro inesperado nao pode matar o worker, senao fila.join() trava.
                log.exception("Erro inesperado ao lancar %s", fatura["numero"])
                resultado = {"numero": fatura["numero"], "status": "FALHA",
                             "id_erp": "", "tentativas": 0}
            with trava:
                resultados[indice] = resultado
                _registrar_estado(estado, caminho_estado, resultado)
        finally:
            fila.task_done()


def processar_fila(faturas: list[dict], url: str, token: str, timeout: float,
                   max_tentativas: int, num_workers: int = 3, espera: float = 0.5,
                   estado: dict | None = None, caminho_estado: str | None = None) -> list[dict]:
    resultados: list = [None] * len(faturas)  # cada fatura grava na sua posicao: ordem preservada

    # Idempotencia: o que o estado ja marca como lancado nem entra na fila.
    pendentes = []
    for indice, fatura in enumerate(faturas):
        anterior = est.consultar(estado, "erp", fatura["numero"]) if estado is not None else None
        if anterior:
            resultados[indice] = {"numero": fatura["numero"], "status": "JA_LANCADO",
                                  "id_erp": anterior.get("id_erp", ""), "tentativas": 0}
        else:
            pendentes.append((indice, fatura))
    if not pendentes:
        return resultados

    fila: queue.Queue = queue.Queue()
    trava = threading.Lock()
    parar = threading.Event()
    envio = dict(url=url, token=token, timeout=timeout,
                 max_tentativas=max_tentativas, espera=espera)

    workers = [
        threading.Thread(target=_worker, args=(fila, resultados, trava, parar, estado, caminho_estado),
                         kwargs=envio)
        for _ in range(num_workers)
    ]
    for w in workers:
        w.start()

    try:
        for item in pendentes:  # produtor
            fila.put(item)
        for _ in workers:
            fila.put(None)  # um sinal de encerramento por worker
        fila.join()
    except KeyboardInterrupt:
        parar.set()
        log.warning("Interrompido pelo usuario: aguardando os envios em andamento terminarem")
        for _ in workers:
            fila.put(None)  # garante que nenhum worker fique esperando (sobras sao inofensivas)
        raise
    finally:
        for w in workers:
            w.join()
    return resultados


# 5 - Salvar o CSV
def salvar_lancamentos(resultados: list[dict], caminho: str) -> None:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    campos = ["numero", "status", "id_erp", "tentativas"]
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(resultados)


def executar_erp(caminho_relatorio: str, caminho_saida: str, url: str, token: str,
                 timeout: float, max_tentativas: int, caminho_estado: str | None = None,
                 num_workers: int = 3) -> list[dict]:
    faturas = ler_faturas(caminho_relatorio)
    estado = est.carregar(caminho_estado) if caminho_estado else None
    resultados = processar_fila(faturas, url, token, timeout, max_tentativas, num_workers,
                                estado=estado, caminho_estado=caminho_estado)
    salvar_lancamentos(resultados, caminho_saida)
    return resultados