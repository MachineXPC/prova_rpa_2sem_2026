import csv
import logging
import time
from pathlib import Path
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from config import settings
from modules.lote import normalizar_valor

log = logging.getLogger(__name__)


def ler_robots(url_robots: str) -> RobotFileParser:
    rp = RobotFileParser()
    rp.set_url(url_robots)
    rp.read()
    return rp


def extrair_preco(texto: str) -> float:
    valor = normalizar_valor(texto)
    if valor is None:
        raise ValueError(f"Preco invalido: {texto!r}")
    return valor


def _limpar(texto: str) -> str:
    return " ".join(texto.split())


def extrair_produtos(html: str) -> list[dict]:
    sopa = BeautifulSoup(html, "html.parser")
    produtos = []
    for card in sopa.select("article.produto-card"):
        promo = card.select_one(".preco--promocional")
        if promo:
            texto_preco = promo.get_text()
            em_promocao = "sim"
        else:
            texto_preco = card.select_one(".preco--regular").get_text()
            em_promocao = "nao"
        produtos.append({
            "sku": card.select_one(".sku").get_text(strip=True),
            "nome": _limpar(card.select_one(".produto-nome").get_text()),
            "fornecedor": _limpar(card.select_one(".fornecedor").get_text()),
            "preco": extrair_preco(texto_preco),
            "em_promocao": em_promocao,
        })
    return produtos


def raspar_catalogo(url_inicial: str, user_agent: str, url_robots: str) -> list[dict]:
    rp = ler_robots(url_robots)
    sessao = requests.Session()
    sessao.headers["User-Agent"] = user_agent
    delay = rp.crawl_delay(user_agent) or 1
    url = url_inicial
    produtos = []
    while url:
        if not rp.can_fetch(user_agent, url):
            log.warning("robots.txt proibe acessar %s", url)
            break
        resp = sessao.get(url, timeout=settings.TIMEOUT_SEGUNDOS)
        if resp.status_code != 200:
            log.warning("Status %s em %s", resp.status_code, url)
            break
        produtos.extend(extrair_produtos(resp.text))
        log.info("Lida a pagina %s (%d produtos no total)", url, len(produtos))
        sopa = BeautifulSoup(resp.text, "html.parser")
        prox = sopa.select_one("a.proxima")
        if prox:
            url = urljoin(url, prox["href"])
            time.sleep(delay)
        else:
            url = None
    return sorted(produtos, key=lambda p: p["sku"])


def salvar_catalogo(produtos: list[dict], caminho: str) -> None:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    campos = ["sku", "nome", "fornecedor", "preco", "em_promocao"]
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        for p in produtos:
            escritor.writerow({**p, "preco": f"{p['preco']:.2f}"})