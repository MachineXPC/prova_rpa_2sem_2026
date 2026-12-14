import csv
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd
import pytest

from modules import erp

TOKEN = "tk-teste"


class _Handler(BaseHTTPRequestHandler):
    # numero -> lista de (status, corpo). Cada POST consome o primeiro item;
    # quando sobra so um, ele se repete para sempre.
    roteiro: dict = {}
    recebidos: list = []
    trava = threading.Lock()

    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length", 0))
        dados = json.loads(self.rfile.read(tamanho) or b"{}")
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            status, corpo = 401, {}
        elif any(c not in dados for c in ("numero", "documento", "vencimento", "valor_brl")):
            status, corpo = 400, {"erro": "campos obrigatorios ausentes"}  # como o servidor real
        else:
            with self.trava:
                _Handler.recebidos.append(dados)
                passos = self.roteiro.get(dados.get("numero"), [(201, {"id_erp": "ERP-1"})])
                status, corpo = passos.pop(0) if len(passos) > 1 else passos[0]
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def servidor():
    _Handler.roteiro = {}
    _Handler.recebidos = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.url = f"http://127.0.0.1:{srv.server_port}/api/erp/lancamentos"
    yield srv
    srv.shutdown()


def _fatura(numero="NF-2026-0001"):
    return {"numero": numero, "documento": "11.222.333/0001-81",
            "vencimento": "20/01/2026", "valor_brl": 1500.0}


def _enviar(servidor, fatura=None, token=TOKEN, max_tentativas=3):
    return erp.enviar_fatura(fatura or _fatura(), servidor.url, token, 2.0,
                             max_tentativas, espera=0.01)


# ---------- codigos HTTP ----------

def test_201_lancado_guarda_id(servidor):
    _Handler.roteiro = {"NF-2026-0001": [(201, {"id_erp": "ERP-77"})]}
    r = _enviar(servidor)
    assert r == {"numero": "NF-2026-0001", "status": "LANCADO", "id_erp": "ERP-77", "tentativas": 1}


def test_envia_payload_e_token(servidor):
    _enviar(servidor)
    assert _Handler.recebidos == [{
        "numero": "NF-2026-0001", "documento": "11.222.333/0001-81",
        "vencimento": "20/01/2026", "valor_brl": 1500.0,
    }]


def test_409_ja_lancado_sem_reenviar(servidor):
    _Handler.roteiro = {"NF-2026-0001": [(409, {})]}
    r = _enviar(servidor)
    assert r["status"] == "JA_LANCADO"
    assert r["tentativas"] == 1


def test_400_falha_sem_repetir(servidor):
    _Handler.roteiro = {"NF-2026-0001": [(400, {})]}
    r = _enviar(servidor)
    assert (r["status"], r["tentativas"]) == ("FALHA", 1)


def test_401_falha_sem_repetir(servidor):
    r = _enviar(servidor, token="token-errado")
    assert (r["status"], r["tentativas"]) == ("FALHA", 1)


def test_503_repete_ate_dar_certo(servidor):
    _Handler.roteiro = {"NF-2026-0001": [(503, {}), (503, {}), (201, {"id_erp": "ERP-9"})]}
    r = _enviar(servidor, max_tentativas=3)
    assert (r["status"], r["id_erp"], r["tentativas"]) == ("LANCADO", "ERP-9", 3)


def test_503_sempre_desiste_no_limite(servidor):
    _Handler.roteiro = {"NF-2026-0001": [(503, {})]}
    r = _enviar(servidor, max_tentativas=3)
    assert (r["status"], r["tentativas"]) == ("FALHA", 3)


def test_erro_de_conexao_repete_e_desiste():
    with socket.socket() as s:  # porta livre onde ninguem escuta
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    r = erp.enviar_fatura(_fatura(), f"http://127.0.0.1:{porta}/x", TOKEN, 1.0, 3, espera=0.01)
    assert (r["status"], r["tentativas"]) == ("FALHA", 3)


# ---------- fila com workers ----------

def test_fila_processa_todas_na_ordem(servidor):
    faturas = [_fatura(f"NF-2026-{i:04d}") for i in range(1, 11)]
    _Handler.roteiro = {
        "NF-2026-0003": [(409, {})],
        "NF-2026-0005": [(400, {})],
        "NF-2026-0007": [(503, {}), (201, {"id_erp": "ERP-7"})],
    }
    resultados = erp.processar_fila(faturas, servidor.url, TOKEN, 2.0, 3, num_workers=3, espera=0.01)

    assert [r["numero"] for r in resultados] == [f["numero"] for f in faturas]
    status = {r["numero"]: r["status"] for r in resultados}
    assert status["NF-2026-0001"] == "LANCADO"
    assert status["NF-2026-0003"] == "JA_LANCADO"
    assert status["NF-2026-0005"] == "FALHA"
    assert status["NF-2026-0007"] == "LANCADO"
    assert resultados[6]["tentativas"] == 2


def test_fila_vazia_nao_trava(servidor):
    assert erp.processar_fila([], servidor.url, TOKEN, 2.0, 3, num_workers=2) == []


# ---------- leitura do relatorio e CSV ----------

def test_ler_faturas_pula_sem_valor_brl(tmp_path):
    caminho = tmp_path / "relatorio_faturas.xlsx"
    df = pd.DataFrame([
        {"arquivo": "a.pdf", "numero": "NF-2026-0001", "documento": "11.222.333/0001-81",
         "vencimento": "20/01/2026", "valor_brl": 1500.126},
        {"arquivo": "b.pdf", "numero": "NF-2026-0002", "documento": "123456789",
         "vencimento": "08/02/2026", "valor_brl": None},
    ])
    with pd.ExcelWriter(caminho, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="faturas", index=False)
    faturas = erp.ler_faturas(str(caminho))
    assert faturas == [{"numero": "NF-2026-0001", "documento": "11.222.333/0001-81",
                        "vencimento": "20/01/2026", "valor_brl": 1500.13}]


def test_salvar_lancamentos(tmp_path):
    caminho = tmp_path / "saida" / "lancamentos_erp.csv"
    erp.salvar_lancamentos(
        [{"numero": "NF-2026-0001", "status": "LANCADO", "id_erp": "ERP-1", "tentativas": 2}],
        str(caminho),
    )
    with open(caminho, encoding="utf-8", newline="") as f:
        linhas = list(csv.reader(f))
    assert linhas == [["numero", "status", "id_erp", "tentativas"],
                      ["NF-2026-0001", "LANCADO", "ERP-1", "2"]]