import csv
import importlib
import logging
import sys
import types

import pytest

CABECALHO = ["id_pagamento", "cnpj", "valor", "vencimento", "status"]


class GuiFalsa:
    """Imita o pyautogui: guarda tudo o que o robo faria na tela, sem tocar nela."""

    FAILSAFE = False
    PAUSE = 0.1

    def __init__(self):
        self.eventos = []

    def write(self, texto):
        self.eventos.append(("write", texto))

    def press(self, tecla):
        self.eventos.append(("press", tecla))

    def screenshot(self, caminho):
        from pathlib import Path
        self.eventos.append(("screenshot", Path(caminho).name))
        Path(caminho).write_bytes(b"png")


class JanelaFalsa:
    def __init__(self, ativa=True, minimizada=False, erro_ao_ativar=False):
        self.isActive = ativa
        self.isMinimized = minimizada
        self.erro_ao_ativar = erro_ao_ativar
        self.chamadas = []

    def activate(self):
        self.chamadas.append("activate")
        if self.erro_ao_ativar:
            raise sys.modules["pygetwindow"].PyGetWindowException("Error code from Windows: 0")

    def restore(self):
        self.chamadas.append("restore")


@pytest.fixture
def ambiente(monkeypatch):
    """Importa modules.desktop com pyautogui e pygetwindow falsos (o teste roda em qualquer maquina)."""
    gui = GuiFalsa()
    janelas = types.ModuleType("pygetwindow")
    janelas.PyGetWindowException = type("PyGetWindowException", (Exception,), {})
    janelas.encontradas = []
    janelas.titulos_pedidos = []

    def getWindowsWithTitle(titulo):
        janelas.titulos_pedidos.append(titulo)
        return janelas.encontradas

    janelas.getWindowsWithTitle = getWindowsWithTitle

    monkeypatch.setitem(sys.modules, "pyautogui", gui)
    monkeypatch.setitem(sys.modules, "pygetwindow", janelas)
    sys.modules.pop("modules.desktop", None)
    modulo = importlib.import_module("modules.desktop")
    monkeypatch.setattr(modulo, "PAUSA_APOS_ATIVAR", 0)
    yield modulo, gui, janelas
    sys.modules.pop("modules.desktop", None)


def escrever_csv(caminho, linhas, cabecalho=CABECALHO, encoding="utf-8"):
    with open(caminho, "w", newline="", encoding=encoding) as f:
        escritor = csv.DictWriter(f, fieldnames=cabecalho, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(linhas)


LINHAS = [
    {"id_pagamento": "PAG-001", "cnpj": "11.222.333/0001-81", "valor": "1250.00",
     "vencimento": "2026-12-20", "status": "APROVADO"},
    {"id_pagamento": "PAG-002", "cnpj": "22.333.444/0001-55", "valor": "99999.00",
     "vencimento": "2026-12-21", "status": "AUDITORIA"},
    {"id_pagamento": "PAG-003", "cnpj": "33.444.555/0001-91", "valor": "80.50",
     "vencimento": "2026-12-22", "status": "APROVADO"},
    {"id_pagamento": "PAG-004", "cnpj": "", "valor": "", "vencimento": "", "status": "NAO_PROCESSADO"},
    {"id_pagamento": "PAG-005", "cnpj": "44.555.666/0001-02", "valor": "10.00",
     "vencimento": "2026-12-23", "status": "REJEITADO_CADASTRO"},
    {"id_pagamento": "PAG-006", "cnpj": "55.666.777/0001-13", "valor": "7.00",
     "vencimento": "2026-12-24", "status": "APROVADO"},
]


# ---------- ler_aprovados ----------

def test_ler_aprovados_devolve_so_aprovado_na_ordem_do_arquivo(ambiente, tmp_path):
    desktop, _, _ = ambiente
    caminho = tmp_path / "lote_resultado.csv"
    escrever_csv(caminho, LINHAS)
    aprovados = desktop.ler_aprovados(str(caminho))
    assert [p["id_pagamento"] for p in aprovados] == ["PAG-001", "PAG-003", "PAG-006"]
    assert all(p["status"] == "APROVADO" for p in aprovados)


def test_ler_aprovados_aceita_arquivo_com_bom(ambiente, tmp_path):
    desktop, _, _ = ambiente
    caminho = tmp_path / "lote_resultado.csv"
    escrever_csv(caminho, LINHAS, encoding="utf-8-sig")
    assert len(desktop.ler_aprovados(str(caminho))) == 3


def test_ler_aprovados_sem_nenhum_aprovado_devolve_lista_vazia(ambiente, tmp_path):
    desktop, _, _ = ambiente
    caminho = tmp_path / "lote_resultado.csv"
    escrever_csv(caminho, [LINHAS[1], LINHAS[3]])
    assert desktop.ler_aprovados(str(caminho)) == []


# ---------- formatar_valor ----------

@pytest.mark.parametrize("entrada, esperado", [
    ("1250.00", "1250,00"),
    ("80.50", "80,50"),
    ("7", "7"),
])
def test_formatar_valor_troca_ponto_por_virgula(ambiente, entrada, esperado):
    desktop, _, _ = ambiente
    assert desktop.formatar_valor(entrada) == esperado


# ---------- ativar_janela ----------

def test_ativar_janela_lista_vazia_registra_erro_e_devolve_false(ambiente, caplog):
    desktop, _, janelas = ambiente
    janelas.encontradas = []
    with caplog.at_level(logging.ERROR):
        assert desktop.ativar_janela("ERP Legado") is False
    assert "nao encontrada" in caplog.text


def test_ativar_janela_encontrada_chama_activate_e_devolve_true(ambiente):
    desktop, _, janelas = ambiente
    janela = JanelaFalsa()
    janelas.encontradas = [janela]
    assert desktop.ativar_janela("ERP Legado") is True
    assert janela.chamadas == ["activate"]
    assert janelas.titulos_pedidos == ["ERP Legado"]


def test_ativar_janela_minimizada_restaura_antes_de_ativar(ambiente):
    desktop, _, janelas = ambiente
    janela = JanelaFalsa(minimizada=True)
    janelas.encontradas = [janela]
    assert desktop.ativar_janela("ERP Legado") is True
    assert janela.chamadas == ["restore", "activate"]


@pytest.mark.parametrize("titulo", ["", "   "])
def test_ativar_janela_titulo_vazio_nao_procura_nada(ambiente, caplog, titulo):
    """Titulo vazio casaria com todas as janelas: nem pode chegar a procurar."""
    desktop, _, janelas = ambiente
    janelas.encontradas = [JanelaFalsa()]
    with caplog.at_level(logging.ERROR):
        assert desktop.ativar_janela(titulo) is False
    assert janelas.titulos_pedidos == []
    assert "JANELA_ERP" in caplog.text


def test_ativar_janela_varias_encontradas_usa_a_primeira_e_avisa(ambiente, caplog):
    desktop, _, janelas = ambiente
    primeira, segunda = JanelaFalsa(), JanelaFalsa()
    janelas.encontradas = [primeira, segunda]
    with caplog.at_level(logging.WARNING):
        assert desktop.ativar_janela("ERP") is True
    assert primeira.chamadas == ["activate"] and segunda.chamadas == []
    assert "usando a primeira" in caplog.text


def test_ativar_janela_erro_do_windows_mas_janela_ficou_ativa_devolve_true(ambiente):
    desktop, _, janelas = ambiente
    janelas.encontradas = [JanelaFalsa(ativa=True, erro_ao_ativar=True)]
    assert desktop.ativar_janela("ERP") is True


def test_ativar_janela_erro_do_windows_e_janela_inativa_devolve_false(ambiente, caplog):
    desktop, _, janelas = ambiente
    janelas.encontradas = [JanelaFalsa(ativa=False, erro_ao_ativar=True)]
    with caplog.at_level(logging.ERROR):
        assert desktop.ativar_janela("ERP") is False
    assert "Nao foi possivel ativar" in caplog.text


# ---------- lancar_pagamento ----------

def test_lancar_pagamento_digita_campos_na_ordem_com_tab_e_enter(ambiente):
    desktop, gui, _ = ambiente
    desktop.lancar_pagamento(LINHAS[0])
    assert gui.eventos == [
        ("write", "PAG-001"), ("press", "tab"),
        ("write", "11.222.333/0001-81"), ("press", "tab"),
        ("write", "1250,00"), ("press", "tab"),
        ("write", "2026-12-20"), ("press", "enter"),
    ]


# ---------- executar_desktop ----------

def preparar(ambiente, tmp_path, linhas=LINHAS, janela=True):
    desktop, gui, janelas = ambiente
    caminho = tmp_path / "lote_resultado.csv"
    escrever_csv(caminho, linhas)
    janelas.encontradas = [JanelaFalsa()] if janela else []
    return desktop, gui, janelas, str(caminho), tmp_path / "evidencias" / "nova"


def test_executar_desktop_fluxo_completo(ambiente, tmp_path):
    desktop, gui, janelas, csv_, pasta = preparar(ambiente, tmp_path)
    n = desktop.executar_desktop(csv_, str(pasta), titulo_janela="ERP Legado - Contas a Pagar")

    assert n == 3
    assert gui.FAILSAFE is True and gui.PAUSE == 0.3
    # captura antes, os 3 aprovados na ordem do arquivo, captura depois
    assert gui.eventos[0] == ("screenshot", "antes.png")
    assert gui.eventos[-1] == ("screenshot", "depois.png")
    ids = [texto for tipo, texto in gui.eventos if tipo == "write" and texto.startswith("PAG-")]
    assert ids == ["PAG-001", "PAG-003", "PAG-006"]
    assert sum(1 for e in gui.eventos if e == ("press", "enter")) == 3
    # a pasta (inclusive a pasta pai que nao existia) foi criada e tem as duas capturas
    assert sorted(p.name for p in pasta.iterdir()) == ["antes.png", "depois.png"]


def test_executar_desktop_usa_o_titulo_do_settings_quando_nao_recebe(ambiente, tmp_path, monkeypatch):
    desktop, gui, janelas, csv_, pasta = preparar(ambiente, tmp_path)
    monkeypatch.setattr(desktop.settings, "JANELA_ERP", "Titulo do settings")
    assert desktop.executar_desktop(csv_, str(pasta)) == 3
    assert janelas.titulos_pedidos == ["Titulo do settings"]


def test_executar_desktop_janela_fechada_devolve_0_sem_digitar_nem_criar_pasta(ambiente, tmp_path):
    desktop, gui, janelas, csv_, pasta = preparar(ambiente, tmp_path, janela=False)
    assert desktop.executar_desktop(csv_, str(pasta), titulo_janela="ERP") == 0
    assert gui.eventos == []
    assert not pasta.exists()


def test_executar_desktop_sem_aprovados_nao_mexe_na_tela(ambiente, tmp_path):
    desktop, gui, janelas, csv_, pasta = preparar(ambiente, tmp_path, linhas=[LINHAS[1], LINHAS[3]])
    assert desktop.executar_desktop(csv_, str(pasta), titulo_janela="ERP") == 0
    assert gui.eventos == []
    assert janelas.titulos_pedidos == []
    assert not pasta.exists()


def test_executar_desktop_coluna_ausente_falha_antes_de_tocar_na_tela(ambiente, tmp_path):
    desktop, gui, janelas = ambiente
    caminho = tmp_path / "lote_resultado.csv"
    escrever_csv(caminho, LINHAS, cabecalho=["id", "cnpj", "valor", "vencimento", "status"])
    janelas.encontradas = [JanelaFalsa()]
    with pytest.raises(ValueError, match="id_pagamento"):
        desktop.executar_desktop(str(caminho), str(tmp_path / "ev"), titulo_janela="ERP")
    assert gui.eventos == [] and janelas.titulos_pedidos == []


def test_executar_desktop_csv_inexistente_levanta_erro(ambiente, tmp_path):
    desktop, gui, _ = ambiente
    with pytest.raises(FileNotFoundError):
        desktop.executar_desktop(str(tmp_path / "nao_existe.csv"), str(tmp_path / "ev"), titulo_janela="ERP")
    assert gui.eventos == []


def test_executar_desktop_erro_no_meio_interrompe_sem_continuar_digitando(ambiente, tmp_path, monkeypatch):
    """Se a tela falhar (ex.: FAILSAFE), o robo para: continuar digitando no escuro seria pior."""
    desktop, gui, janelas, csv_, pasta = preparar(ambiente, tmp_path)
    chamadas = []

    def lancar(pagamento):
        chamadas.append(pagamento["id_pagamento"])
        if pagamento["id_pagamento"] == "PAG-003":
            raise RuntimeError("tela travou")

    monkeypatch.setattr(desktop, "lancar_pagamento", lancar)
    with pytest.raises(RuntimeError, match="tela travou"):
        desktop.executar_desktop(csv_, str(pasta), titulo_janela="ERP")
    assert chamadas == ["PAG-001", "PAG-003"]  # o PAG-006 nao foi tentado
    assert ("screenshot", "depois.png") not in gui.eventos


# ---------- comando "desktop" no main.py ----------

@pytest.fixture
def main_modulo(ambiente, monkeypatch):
    """Importa o main.py com stubs dos modulos que nao fazem parte deste teste."""
    stubs = {
        "modules.catalogo": types.ModuleType("modules.catalogo"),
        "modules.logger": types.ModuleType("modules.logger"),
    }
    stubs["modules.logger"].configurar_logger = lambda pasta: None
    for nome, stub in stubs.items():
        monkeypatch.setitem(sys.modules, nome, stub)
    sys.modules.pop("main", None)
    modulo = importlib.import_module("main")
    yield modulo
    sys.modules.pop("main", None)


def configurar_main(main, desktop, monkeypatch, tmp_path, linhas, janela_aberta):
    escrever_csv(tmp_path / "lote_resultado.csv", linhas)
    monkeypatch.setattr(main.settings, "SAIDA_DIR", str(tmp_path))
    monkeypatch.setattr(main.settings, "PASTA_EVIDENCIAS", str(tmp_path / "evidencias"))
    monkeypatch.setattr(main.settings, "JANELA_ERP", "ERP Legado")
    sys.modules["pygetwindow"].encontradas = [JanelaFalsa()] if janela_aberta else []


def test_comando_desktop_esta_registrado(main_modulo):
    assert main_modulo.COMANDOS["desktop"] is main_modulo.executar_desktop


def test_comando_desktop_sucesso_imprime_quantidade(ambiente, main_modulo, monkeypatch, tmp_path, capsys):
    desktop, _, _ = ambiente
    configurar_main(main_modulo, desktop, monkeypatch, tmp_path, LINHAS, janela_aberta=True)
    main_modulo.executar_desktop()
    assert "3 registros lançados" in capsys.readouterr().out


def test_comando_desktop_janela_fechada_termina_com_codigo_1(ambiente, main_modulo, monkeypatch, tmp_path, capsys):
    desktop, gui, _ = ambiente
    configurar_main(main_modulo, desktop, monkeypatch, tmp_path, LINHAS, janela_aberta=False)
    monkeypatch.setattr(sys, "argv", ["main.py", "desktop"])
    with pytest.raises(SystemExit) as saida:
        main_modulo.main()
    assert saida.value.code == 1
    assert "0 registros lançados" in capsys.readouterr().out
    assert gui.eventos == []


def test_comando_desktop_sem_aprovados_nao_e_erro(ambiente, main_modulo, monkeypatch, tmp_path, capsys):
    desktop, _, _ = ambiente
    configurar_main(main_modulo, desktop, monkeypatch, tmp_path, [LINHAS[1]], janela_aberta=False)
    monkeypatch.setattr(sys, "argv", ["main.py", "desktop"])
    main_modulo.main()  # nao levanta SystemExit
    assert "0 registros lançados" in capsys.readouterr().out