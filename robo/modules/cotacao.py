import asyncio
import logging
import time

import requests

from config import settings

log = logging.getLogger(__name__)

MOEDAS = ["USD", "EUR"]


def buscar_cotacao(moeda: str) -> float:
    """Busca o bid de MOEDA-BRL. Levanta excecao se algo der errado."""
    url = f"{settings.PORTAL_URL}/api/cotacao/{moeda}-BRL"
    resposta = requests.get(url, timeout=settings.TIMEOUT_SEGUNDOS)
    if resposta.status_code != 200:
        raise RuntimeError(f"Cotacao {moeda}-BRL: HTTP {resposta.status_code}")
    dados = resposta.json()
    # Formato AwesomeAPI: {"USDBRL": {"code": "USD", "bid": "5.1234", ...}}
    # O bid vem como texto, por isso o float().
    return float(dados[f"{moeda}BRL"]["bid"])


async def _buscar_todas() -> dict[str, float]:
    resultados = await asyncio.gather(
        *(asyncio.to_thread(buscar_cotacao, moeda) for moeda in MOEDAS),
        return_exceptions=True,
    )
    cotacoes = {}
    for moeda, resultado in zip(MOEDAS, resultados):
        if isinstance(resultado, Exception):
            # Uma moeda que falha nao derruba o robo: fica sem cotacao
            # e as faturas dela ficam sem valor_brl.
            log.error("Falha ao buscar cotacao %s-BRL: %r", moeda, resultado)
        else:
            cotacoes[moeda] = resultado
    return cotacoes


def buscar_cotacoes() -> dict[str, float]:
    """Busca USD-BRL e EUR-BRL ao mesmo tempo. Devolve ex.: {"USD": 5.1, "EUR": 5.5}."""
    inicio = time.perf_counter()
    cotacoes = asyncio.run(_buscar_todas())
    total = time.perf_counter() - inicio
    log.info("Cotacoes %s obtidas em %.2f s", cotacoes, total)
    return cotacoes
