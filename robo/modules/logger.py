import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configurar_logger(pasta_logs: str) -> None:
    Path(pasta_logs).mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s | %(levelname)s | %(threadName)s | %(message)s")
    arquivo = RotatingFileHandler(pasta_logs + "/robo.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    arquivo.setFormatter(formato)
    console = logging.StreamHandler()
    console.setFormatter(formato)
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.handlers.clear()
    raiz.addHandler(arquivo)
    raiz.addHandler(console)