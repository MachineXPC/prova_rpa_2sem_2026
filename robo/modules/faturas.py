import logging
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
from pypdf import PdfReader

from modules.lote import formatar_cnpj, normalizar_data, normalizar_valor

log = logging.getLogger(__name__)

CAMPOS_OBRIGATORIOS = ["numero", "documento", "emissao", "vencimento", "valor_original"]

COLUNAS_FATURAS = [
    "arquivo", "numero", "documento", "razao_social", "categoria", "emissao",
    "vencimento", "moeda", "valor_original", "cotacao", "valor_brl", "email_contato",
]

_DATA = r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})"
RE_NUMERO = re.compile(r"NF-2026-\d{4}")
RE_DOCUMENTO = re.compile(r"(?:CNPJ|Supplier ID|Tax ID)\s*:?\s*([\d./-]+)")
RE_EMISSAO = re.compile(r"(?:Emiss[aã]o|Issue date|\bDate)\s*:?\s*" + _DATA)
RE_VENCIMENTO = re.compile(r"(?:Vencimento|Due date|Due)\s*:?\s*" + _DATA)
RE_VALOR = re.compile(r"(?:VALOR TOTAL|Total)\s*:?\s*(R\$|USD|EUR)?\s*([\d.,]*\d)")
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


# 3.1 - Ler o texto do PDF
def ler_texto(caminho: str) -> str | None:
    try:
        leitor = PdfReader(caminho)
        texto = ""
        for pagina in leitor.pages:
            texto += (pagina.extract_text() or "") + "\n"
        return texto
    except Exception:
        log.exception("Nao foi possivel ler %s", caminho)
        return None


# 3.2 - Extrair campos
def _valor_para_float(simbolo: str | None, numero: str) -> float | None:
    if simbolo == "R$":
        return normalizar_valor(numero)  # ponto de milhar, virgula decimal
    try:
        return float(numero.replace(",", ""))  # USD/EUR e "Total: 1500.00": virgula e milhar
    except ValueError:
        return None


def extrair_campos(texto: str) -> dict:
    campos = dict.fromkeys(
        ["numero", "documento", "emissao", "vencimento", "valor_original", "email_contato"]
    )

    m = RE_NUMERO.search(texto)
    if m:
        campos["numero"] = m.group(0)

    m = RE_DOCUMENTO.search(texto)
    if m:
        digitos = re.sub(r"\D", "", m.group(1))
        if len(digitos) in (9, 14):
            campos["documento"] = digitos

    m = RE_EMISSAO.search(texto)
    if m:
        campos["emissao"] = normalizar_data(m.group(1))

    m = RE_VENCIMENTO.search(texto)
    if m:
        campos["vencimento"] = normalizar_data(m.group(1))

    m = RE_VALOR.search(texto)
    if m:
        campos["valor_original"] = _valor_para_float(m.group(1), m.group(2))

    m = RE_EMAIL.search(texto)
    if m:
        campos["email_contato"] = m.group(0)

    return campos


# 3.3 - Cadastro de fornecedores
def carregar_fornecedores(caminho: str) -> dict[str, dict]:
    df = pd.read_excel(caminho, dtype=str)
    fornecedores = {}
    for _, linha in df.iterrows():
        chave = re.sub(r"\D", "", linha["documento"])
        fornecedores[chave] = {
            "razao_social": linha["razao_social"],
            "categoria": linha["categoria"],
            "moeda": linha["moeda"],
        }
    return fornecedores


# 3.4 - Converter para reais
def obter_cotacao(moeda: str | None, cotacoes: dict[str, float]) -> float | None:
    if moeda is None:
        return None
    return 1.0 if moeda == "BRL" else cotacoes.get(moeda)


def converter_para_brl(valor: float | None, cotacao: float | None) -> float | None:
    if valor is None or cotacao is None:
        return None
    return round(valor * cotacao, 2)


# 3.5 - Anomalias
def _data(texto: str) -> datetime:
    return datetime.strptime(texto, "%d/%m/%Y")


def detectar_anomalias(faturas: list[dict], limite_alcada: float) -> list[dict]:
    anomalias = []
    contagem = Counter(f["numero"] for f in faturas if f["numero"])

    for f in faturas:
        if f["numero"] and contagem[f["numero"]] > 1:
            envolvidos = [x["arquivo"] for x in faturas if x["numero"] == f["numero"]]
            anomalias.append({
                "arquivo": f["arquivo"],
                "tipo": "NUMERO_DUPLICADO",
                "detalhe": f"{f['numero']} aparece em: {', '.join(envolvidos)}",
            })
        if f["emissao"] and f["vencimento"] and _data(f["vencimento"]) < _data(f["emissao"]):
            anomalias.append({
                "arquivo": f["arquivo"],
                "tipo": "VENCIMENTO_ANTES_EMISSAO",
                "detalhe": f"emissao {f['emissao']}, vencimento {f['vencimento']}",
            })
        if f.get("valor_brl") is not None and f["valor_brl"] > limite_alcada:
            anomalias.append({
                "arquivo": f["arquivo"],
                "tipo": "VALOR_ACIMA_ALCADA",
                "detalhe": f"R$ {f['valor_brl']:.2f} acima de R$ {limite_alcada:.2f}",
            })
    return anomalias


# 3.3 a 3.5 - Juntar tudo
def analisar_faturas(pasta: str, caminho_fornecedores: str, limite_alcada: float,
                     cotacoes: dict[str, float] | None = None) -> dict:
    fornecedores = carregar_fornecedores(caminho_fornecedores)
    cotacoes = cotacoes or {}
    faturas = []
    pendencias = []

    for arquivo in sorted(Path(pasta).glob("*.pdf")):
        texto = ler_texto(str(arquivo))
        if texto is None:
            pendencias.append({"arquivo": arquivo.name, "motivo": "ARQUIVO_ILEGIVEL"})
            continue

        fatura = {"arquivo": arquivo.name, **extrair_campos(texto)}
        fatura.update({"razao_social": None, "categoria": None, "moeda": None})

        for campo in CAMPOS_OBRIGATORIOS:
            if fatura[campo] is None:
                pendencias.append({"arquivo": arquivo.name, "motivo": f"CAMPO_AUSENTE:{campo}"})

        if fatura["documento"]:
            cadastro = fornecedores.get(fatura["documento"])
            if cadastro is None:
                pendencias.append({"arquivo": arquivo.name, "motivo": "FORNECEDOR_NAO_CADASTRADO"})
            else:
                fatura.update(cadastro)

        fatura["cotacao"] = obter_cotacao(fatura["moeda"], cotacoes)
        fatura["valor_brl"] = converter_para_brl(fatura["valor_original"], fatura["cotacao"])
        faturas.append(fatura)

    anomalias = detectar_anomalias(faturas, limite_alcada)
    return {"faturas": faturas, "pendencias": pendencias, "anomalias": anomalias}


# 3.6 - Relatorio em Excel
def formatar_documento(documento: str | None) -> str | None:
    if not isinstance(documento, str):
        return None
    if len(documento) == 14:
        return formatar_cnpj(documento)
    return documento  # NIF: 9 digitos


def gerar_relatorio(resultado: dict, caminho: str) -> None:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)

    df_faturas = pd.DataFrame(resultado["faturas"], columns=COLUNAS_FATURAS)
    df_faturas["documento"] = df_faturas["documento"].apply(formatar_documento)
    df_faturas = df_faturas.sort_values("numero")

    df_pendencias = pd.DataFrame(resultado["pendencias"], columns=["arquivo", "motivo"])
    df_pendencias = df_pendencias.sort_values("arquivo")

    cadastrados = df_faturas.dropna(subset=["razao_social"])
    df_resumo = (
        cadastrados.groupby("razao_social", as_index=False)
        .agg(qtd_faturas=("arquivo", "count"), total_brl=("valor_brl", "sum"))
        .sort_values("total_brl", ascending=False)
    )
    df_resumo["total_brl"] = df_resumo["total_brl"].round(2)

    df_anomalias = pd.DataFrame(resultado["anomalias"], columns=["arquivo", "tipo", "detalhe"])
    df_anomalias = df_anomalias.sort_values(["arquivo", "tipo"])

    with pd.ExcelWriter(caminho, engine="openpyxl") as escritor:
        df_faturas.to_excel(escritor, sheet_name="faturas", index=False)
        df_pendencias.to_excel(escritor, sheet_name="pendencias", index=False)
        df_resumo.to_excel(escritor, sheet_name="resumo_fornecedor", index=False)
        df_anomalias.to_excel(escritor, sheet_name="anomalias", index=False)