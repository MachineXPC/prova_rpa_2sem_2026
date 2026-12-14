import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

# Estrutura do estado: uma secao por etapa, cada uma indexada pelo numero da fatura.
#   {"erp": {"NF-2026-0001": {"status": "LANCADO", "id_erp": "ERP-AB12CD"}},
#    "portal": {"NF-2026-0002": {...}}}


def carregar(caminho: str) -> dict:
    """Le o estado. Arquivo ausente ou corrompido devolve um estado vazio."""
    arquivo = Path(caminho)
    try:
        with open(arquivo, encoding="utf-8") as f:
            estado = json.load(f)
    except FileNotFoundError:
        log.info("Sem estado anterior em %s: comecando do zero", caminho)
        return {}
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        log.warning("Estado em %s corrompido ou ilegivel: comecando do zero", caminho)
        return {}
    if not isinstance(estado, dict):
        log.warning("Estado em %s com formato inesperado: comecando do zero", caminho)
        return {}
    return estado


def salvar(estado: dict, caminho: str) -> None:
    """Grava de forma segura: escreve num arquivo temporario e troca com os.replace.

    os.replace e atomico: se o robo for interrompido no meio da escrita, o arquivo
    antigo continua inteiro (so o temporario fica incompleto).
    """
    arquivo = Path(caminho)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporario, arquivo)


def limpar(caminho: str) -> None:
    """Apaga o arquivo de estado, se existir."""
    try:
        Path(caminho).unlink()
        log.info("Estado %s apagado", caminho)
    except FileNotFoundError:
        pass


def marcar_concluido(estado: dict, etapa: str, chave: str, dados: dict) -> None:
    estado.setdefault(etapa, {})[chave] = dados


def consultar(estado: dict, etapa: str, chave: str) -> dict | None:
    return estado.get(etapa, {}).get(chave)
