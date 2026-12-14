import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from config import settings
from modules import cotacao

ATRASO = 0.3  # cada resposta demora 0,3 s; em paralelo o total fica perto de 0,3 s


RESPOSTAS_PADRAO = {
    "/api/cotacao/USD-BRL": (200, {"USDBRL": {"code": "USD", "bid": "5.1234"}}),
    "/api/cotacao/EUR-BRL": (200, {"EURBRL": {"code": "EUR", "bid": "5.5678"}}),
}


class _Handler(BaseHTTPRequestHandler):
    respostas = dict(RESPOSTAS_PADRAO)

    def do_GET(self):
        time.sleep(ATRASO)
        status, corpo = self.respostas.get(self.path, (404, {}))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def servidor(monkeypatch):
    # Cada teste comeca com as respostas padrao e pode alterar a sua copia.
    _Handler.respostas = dict(RESPOSTAS_PADRAO)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "PORTAL_URL", f"http://127.0.0.1:{srv.server_port}")
    yield srv
    srv.shutdown()


def test_buscar_cotacao_devolve_float(servidor):
    valor = cotacao.buscar_cotacao("USD")
    assert valor == 5.1234
    assert isinstance(valor, float)


def test_buscar_cotacoes_traz_as_duas_moedas(servidor):
    assert cotacao.buscar_cotacoes() == {"USD": 5.1234, "EUR": 5.5678}


def test_buscas_acontecem_em_paralelo(servidor):
    inicio = time.perf_counter()
    cotacao.buscar_cotacoes()
    total = time.perf_counter() - inicio
    assert total < ATRASO * 1.8  # sequencial seria >= 0,6 s


def test_http_diferente_de_200_nao_derruba(servidor):
    servidor.RequestHandlerClass.respostas["/api/cotacao/EUR-BRL"] = (500, {})
    assert cotacao.buscar_cotacoes() == {"USD": 5.1234}


def test_buscar_cotacao_http_erro_levanta(servidor):
    servidor.RequestHandlerClass.respostas["/api/cotacao/USD-BRL"] = (500, {})
    with pytest.raises(RuntimeError):
        cotacao.buscar_cotacao("USD")


def test_json_inesperado_nao_derruba(servidor):
    servidor.RequestHandlerClass.respostas["/api/cotacao/USD-BRL"] = (200, {"outro": 1})
    assert cotacao.buscar_cotacoes() == {"EUR": 5.5678}
