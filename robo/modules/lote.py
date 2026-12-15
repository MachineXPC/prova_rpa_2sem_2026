import csv
import logging
import re
from datetime import datetime
from pathlib import Path

import pandas as pd


log = logging.getLogger(__name__)


def carregar_categorias(caminho: str) -> dict[str, str]:
    df = pd.read_excel(caminho, dtype=str)
    categorias = {}
    for _, linha in df.iterrows():
        chave = re.sub(r"\D", "", linha["documento"])
        categorias[chave] = linha["categoria"]
    return categorias


def decidir_status(valor: float | None, cnpj: str, categoria: str | None,
                   limite_alcada: float, limite_marketing: float) -> str:
    if valor is None or valor <= 0:
        return "ERRO_CRITICO"
    if not validar_cnpj(cnpj):
        return "REJEITADO_CADASTRO"
    if valor > limite_alcada:
        return "AUDITORIA"
    if categoria == "Marketing" and valor > limite_marketing:
        return "AUDITORIA"
    return "APROVADO"


def normalizar_valor(texto: str) -> float | None:
    texto = texto.strip()
    texto = texto.replace("R$", "").strip()

    if texto == "":
        return None

    if "," in texto:
        texto = texto.replace(".", "")
        texto = texto.replace(",", ".")

    try:
        return float(texto)
    except ValueError:
        return None


def normalizar_data(texto: str) -> str | None:
    texto = texto.strip()

    try:
        data = datetime.strptime(texto, "%d/%m/%Y")
    except ValueError:
        try:
            data = datetime.strptime(texto, "%Y-%m-%d")
        except ValueError:
            return None

    return data.strftime("%d/%m/%Y")


def _calcula_digito(base: str, pesos: list[int]) -> int:
    soma = sum(int(d) * p for d, p in zip(base, pesos))
    resto = soma % 11
    if resto < 2:
        return 0
    return 11 - resto


def validar_cnpj(texto: str) -> bool:
    digitos = "".join(c for c in texto if c.isdigit())

    if len(digitos) != 14:
        return False

    if digitos == digitos[0] * 14:
        return False

    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    base = digitos[:12]
    dv1 = _calcula_digito(base, pesos1)
    dv2 = _calcula_digito(base + str(dv1), pesos2)

    return digitos[12:] == f"{dv1}{dv2}"


def formatar_cnpj(texto: str) -> str:
    d = re.sub(r"\D", "", texto)
    return f"{d[0:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:14]}"


def processar_lote(caminho_csv: str, categorias: dict[str, str], limite_alcada: float, limite_marketing: float) -> list[dict]:
    resultados = []
    nome_lote = Path(caminho_csv).stem
    try:
        with open(caminho_csv, encoding="utf-8", newline="") as f:
            linhas = list(csv.DictReader(f, delimiter=";"))
    except (FileNotFoundError, OSError):
        log.error("Nao foi possivel ler %s", caminho_csv)
        return resultados
    finally:
        log.info("Fim da tentativa de leitura de %s", caminho_csv)
    for i, linha in enumerate(linhas):
        cnpj = linha["cnpj_fornecedor"].strip()
        valor_txt = linha["valor"].strip()
        venc_txt = linha["vencimento"].strip()
        valor_num = normalizar_valor(valor_txt)
        categoria = categorias.get(re.sub(r"\D", "", cnpj))
        status = decidir_status(valor_num, cnpj, categoria, limite_alcada, limite_marketing)
        resultados.append({
            "lote": nome_lote,
            "id_pagamento": linha["id_pagamento"].strip(),
            "cnpj": formatar_cnpj(cnpj) if validar_cnpj(cnpj) else cnpj,
            "valor": f"{valor_num:.2f}" if valor_num is not None else "",
            "vencimento": normalizar_data(venc_txt) or "",
            "status": status,
        })
        id_pagamento = linha["id_pagamento"].strip()
        if status in ("AUDITORIA", "REJEITADO_CADASTRO"):
            log.warning("%s %s -> %s", nome_lote, id_pagamento, status)
        else:
            log.info("%s %s -> %s", nome_lote, id_pagamento, status)
        if status == "ERRO_CRITICO":
            log.error("%s interrompido em %s", nome_lote, id_pagamento)
            for restante in linhas[i + 1:]:
                resultados.append({
                    "lote": nome_lote,
                    "id_pagamento": restante["id_pagamento"].strip(),
                    "cnpj": "",
                    "valor": "",
                    "vencimento": "",
                    "status": "NAO_PROCESSADO",
                })
            break
    return resultados


def salvar_resultado(resultados: list[dict], caminho: str) -> None:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    campos = ["lote", "id_pagamento", "cnpj", "valor", "vencimento", "status"]
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(resultados)


def executar_lote(pasta_lotes: str, caminho_fornecedores: str, saida: str, limite_alcada: float, limite_marketing: float) -> list[dict]:
    categorias = carregar_categorias(caminho_fornecedores)
    todos = []
    for arquivo in sorted(Path(pasta_lotes).glob("lote_*.csv")):
        todos.extend(processar_lote(str(arquivo), categorias, limite_alcada, limite_marketing))
    salvar_resultado(todos, saida)
    return todos