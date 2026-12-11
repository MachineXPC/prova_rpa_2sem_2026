from modules.lote import normalizar_valor, normalizar_data, validar_cnpj, decidir_status, formatar_cnpj


def test_normalizar_valor_com_simbolo_e_milhar():
    assert normalizar_valor("R$ 12.500,00") == 12500.0


def test_normalizar_valor_com_ponto_decimal():
    assert normalizar_valor("830.40") == 830.4


def test_normalizar_valor_vazio():
    assert normalizar_valor("") is None


def test_normalizar_data_formato_iso():
    assert normalizar_data("10/12/2026") == "10/12/2026"

def test_validar_cnpj_sem_mascara():
    assert validar_cnpj("11222333000181") is True


def test_validar_cnpj_todos_digitos_iguais():
    assert validar_cnpj("11111111111111") is False


def test_validar_cnpj_tamanho_errado():
    assert validar_cnpj("123") is False


def test_normalizar_valor_formato_brasileiro():
    assert normalizar_valor("1.250,00") == 1250.0


def test_normalizar_valor_invalido():
    assert normalizar_valor("abc") is None


def test_normalizar_data_valida():
    assert normalizar_data("10/12/2026") == "10/12/2026"


def test_normalizar_data_invalida():
    assert normalizar_data("31/02/2026") is None


def test_validar_cnpj_valido():
    assert validar_cnpj("11.222.333/0001-81") is True


def test_validar_cnpj_invalido():
    assert validar_cnpj("11.222.333/0001-00") is False


def test_status_valor_vazio():
    assert decidir_status(None, "11.222.333/0001-81", "Tecnologia", 10000.0, 5000.0) == "ERRO_CRITICO"


def test_status_valor_zero():
    assert decidir_status(0.0, "11.222.333/0001-81", "Tecnologia", 10000.0, 5000.0) == "ERRO_CRITICO"


def test_status_cnpj_invalido():
    assert decidir_status(500.0, "11.222.333/0001-00", "Tecnologia", 10000.0, 5000.0) == "REJEITADO_CADASTRO"


def test_status_acima_da_alcada():
    assert decidir_status(12000.0, "11.222.333/0001-81", "Tecnologia", 10000.0, 5000.0) == "AUDITORIA"


def test_status_alcada_maior_aprova():
    assert decidir_status(12000.0, "11.222.333/0001-81", "Tecnologia", 20000.0, 5000.0) == "APROVADO"


def test_status_marketing_acima():
    assert decidir_status(6000.0, "55.666.777/0001-81", "Marketing", 10000.0, 5000.0) == "AUDITORIA"


def test_status_marketing_dentro():
    assert decidir_status(4000.0, "55.666.777/0001-81", "Marketing", 10000.0, 5000.0) == "APROVADO"


def test_formatar_cnpj():
    assert formatar_cnpj("11222333000181") == "11.222.333/0001-81"