from modules.faturas import _valor_para_float, detectar_anomalias, extrair_campos

TEXTO_A = """CONTAFACIL BPO
Numero: NF-2026-0101
Emissao: 05/01/2026
Vencimento: 20/01/2026
CNPJ: 11.222.333/0001-81
Contato: faturamento@alfatec.com.br
VALOR TOTAL: R$ 1.500,00"""

TEXTO_B = """FATURA / INVOICE
Doc No. NF-2026-0102
Supplier ID 22333444000181
Issue date 2026-01-06
Due 2026-01-21
E-mail para duvidas: contas@brilholimpeza.com.br
Total: 2380.75"""

TEXTO_C = """INVOICE
Invoice number: NF-2026-0109
Tax ID: 123456789
Date: 2026-01-08 Due date: 2026-02-08
Billing contact: pay@exemplo.com
Total: USD 1,200.00"""


def test_extrai_leiaute_a():
    c = extrair_campos(TEXTO_A)
    assert c["numero"] == "NF-2026-0101"
    assert c["documento"] == "11222333000181"
    assert c["emissao"] == "05/01/2026"
    assert c["vencimento"] == "20/01/2026"
    assert c["valor_original"] == 1500.0
    assert c["email_contato"] == "faturamento@alfatec.com.br"


def test_extrai_leiaute_b():
    c = extrair_campos(TEXTO_B)
    assert c["numero"] == "NF-2026-0102"
    assert c["documento"] == "22333444000181"
    assert c["emissao"] == "06/01/2026"
    assert c["vencimento"] == "21/01/2026"
    assert c["valor_original"] == 2380.75


def test_extrai_leiaute_c():
    c = extrair_campos(TEXTO_C)
    assert c["documento"] == "123456789"
    assert c["emissao"] == "08/01/2026"
    assert c["vencimento"] == "08/02/2026"
    assert c["valor_original"] == 1200.0


def test_campo_ausente_vira_none():
    c = extrair_campos("Numero: NF-2026-0114\nCNPJ: 11.222.333/0001-81")
    assert c["valor_original"] is None
    assert c["emissao"] is None


def test_valor_formatos():
    assert _valor_para_float("R$", "1.500,00") == 1500.0
    assert _valor_para_float(None, "1500.00") == 1500.0
    assert _valor_para_float("USD", "1,200.00") == 1200.0


def test_anomalias():
    faturas = [
        {"arquivo": "a.pdf", "numero": "NF-2026-0001", "emissao": "10/01/2026",
         "vencimento": "05/01/2026", "valor_brl": 20000.0},
        {"arquivo": "b.pdf", "numero": "NF-2026-0001", "emissao": "10/01/2026",
         "vencimento": "20/01/2026", "valor_brl": 100.0},
    ]
    tipos = [(a["arquivo"], a["tipo"]) for a in detectar_anomalias(faturas, 10000.0)]
    assert ("a.pdf", "NUMERO_DUPLICADO") in tipos
    assert ("b.pdf", "NUMERO_DUPLICADO") in tipos
    assert ("a.pdf", "VENCIMENTO_ANTES_EMISSAO") in tipos
    assert ("a.pdf", "VALOR_ACIMA_ALCADA") in tipos
    assert ("b.pdf", "VALOR_ACIMA_ALCADA") not in tipos