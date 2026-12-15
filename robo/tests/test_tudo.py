import importlib
import logging
import sys
import types
from pathlib import Path

import pytest

ORDEM = ["lote", "catalogo", "faturas", "erp", "portal", "email"]


@pytest.fixture
def main_modulo(monkeypatch):
    """Importa o main.py com stubs dos modulos que nao fazem parte destes testes."""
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


def registrar_etapas(main, monkeypatch, falhar=()):
    """Troca cada comando por um que so anota que foi chamado (e falha se pedido)."""
    chamadas = []
    for nome in list(main.COMANDOS):
        if nome == "tudo":
            continue

        def comando(nome=nome):
            chamadas.append(nome)
            if nome in falhar:
                raise RuntimeError(f"{nome} quebrou")

        monkeypatch.setitem(main.COMANDOS, nome, comando)
    return chamadas


# ---------- executar_tudo ----------

def test_tudo_esta_registrado_e_nao_se_chama_a_si_mesmo(main_modulo):
    assert main_modulo.COMANDOS["tudo"] is main_modulo.executar_tudo
    assert main_modulo.ETAPAS_TUDO == ORDEM
    assert "tudo" not in main_modulo.ETAPAS_TUDO
    assert "desktop" not in main_modulo.ETAPAS_TUDO


def test_tudo_roda_as_seis_etapas_na_ordem_e_sem_desktop(main_modulo, monkeypatch, capsys):
    chamadas = registrar_etapas(main_modulo, monkeypatch)
    main_modulo.executar_tudo()  # nao levanta SystemExit
    assert chamadas == ORDEM
    assert "Todas as etapas concluídas" in capsys.readouterr().out


def test_etapa_que_falha_nao_impede_as_seguintes(main_modulo, monkeypatch, capsys, caplog):
    chamadas = registrar_etapas(main_modulo, monkeypatch, falhar=("catalogo",))
    with caplog.at_level(logging.ERROR), pytest.raises(SystemExit) as saida:
        main_modulo.executar_tudo()
    assert saida.value.code == 1
    assert chamadas == ORDEM  # as 6 rodaram, mesmo com o catalogo quebrado
    assert "Falha na etapa catalogo" in caplog.text
    assert "RuntimeError" in caplog.text  # o traceback foi para o log, nao para a tela
    saida_tela = capsys.readouterr().out
    assert "Etapas com falha: catalogo" in saida_tela
    assert "Todas as etapas concluídas" not in saida_tela


def test_varias_falhas_aparecem_juntas_no_resumo(main_modulo, monkeypatch, capsys):
    registrar_etapas(main_modulo, monkeypatch, falhar=("lote", "email"))
    with pytest.raises(SystemExit) as saida:
        main_modulo.executar_tudo()
    assert saida.value.code == 1
    assert "Etapas com falha: lote, email" in capsys.readouterr().out


def test_faturas_falhou_entao_o_erp_e_pulado_mas_o_resto_roda(main_modulo, monkeypatch, capsys, caplog):
    chamadas = registrar_etapas(main_modulo, monkeypatch, falhar=("faturas",))
    with caplog.at_level(logging.WARNING), pytest.raises(SystemExit) as saida:
        main_modulo.executar_tudo()
    assert saida.value.code == 1
    assert chamadas == ["lote", "catalogo", "faturas", "portal", "email"]  # sem o erp
    tela = capsys.readouterr().out
    assert "Etapas com falha: faturas" in tela
    assert "Etapas ignoradas: erp" in tela
    assert "Etapa erp ignorada" in caplog.text


def test_erp_falhou_nao_pula_o_portal(main_modulo, monkeypatch, capsys):
    chamadas = registrar_etapas(main_modulo, monkeypatch, falhar=("erp",))
    with pytest.raises(SystemExit):
        main_modulo.executar_tudo()
    assert chamadas == ORDEM
    assert "Etapas ignoradas" not in capsys.readouterr().out


# ---------- main() e --limpar-estado ----------

@pytest.fixture
def estado_em_disco(main_modulo, monkeypatch, tmp_path):
    caminho = tmp_path / "estado" / "estado.json"
    caminho.parent.mkdir()
    caminho.write_text('{"erp": {"NF-2026-0001": {"status": "LANCADO"}}}', encoding="utf-8")
    monkeypatch.setattr(main_modulo.settings, "ESTADO_ARQUIVO", str(caminho))
    return caminho


def rodar_main(main, monkeypatch, *argumentos):
    monkeypatch.setattr(sys, "argv", ["main.py", *argumentos])
    main.main()


@pytest.mark.parametrize("argumentos", [("tudo", "--limpar-estado"), ("--limpar-estado", "tudo")])
def test_limpar_estado_apaga_o_arquivo_antes_da_primeira_etapa(
        main_modulo, monkeypatch, estado_em_disco, argumentos):
    existia_na_primeira_etapa = []
    chamadas = registrar_etapas(main_modulo, monkeypatch)

    def lote_que_espia():
        existia_na_primeira_etapa.append(estado_em_disco.exists())
        chamadas.append("lote")

    monkeypatch.setitem(main_modulo.COMANDOS, "lote", lote_que_espia)
    rodar_main(main_modulo, monkeypatch, *argumentos)
    assert existia_na_primeira_etapa == [False]
    assert not estado_em_disco.exists()
    assert chamadas[0] == "lote" and len(chamadas) == 6


def test_tudo_sem_a_opcao_mantem_o_estado(main_modulo, monkeypatch, estado_em_disco):
    registrar_etapas(main_modulo, monkeypatch)
    rodar_main(main_modulo, monkeypatch, "tudo")
    assert estado_em_disco.exists()


def test_limpar_estado_sem_arquivo_nao_e_erro(main_modulo, monkeypatch, estado_em_disco):
    estado_em_disco.unlink()
    chamadas = registrar_etapas(main_modulo, monkeypatch)
    rodar_main(main_modulo, monkeypatch, "tudo", "--limpar-estado")
    assert len(chamadas) == 6


def test_limpar_estado_em_outro_comando_e_recusado_e_nao_apaga_nada(
        main_modulo, monkeypatch, estado_em_disco, capsys):
    chamadas = registrar_etapas(main_modulo, monkeypatch)
    with pytest.raises(SystemExit) as saida:
        rodar_main(main_modulo, monkeypatch, "erp", "--limpar-estado")
    assert saida.value.code == 1
    assert chamadas == []
    assert estado_em_disco.exists()
    assert "so vale para o tudo" in capsys.readouterr().out


def test_limpar_estado_sozinho_nao_abre_o_menu(main_modulo, monkeypatch, estado_em_disco):
    monkeypatch.setattr(main_modulo, "menu", lambda: pytest.fail("nao deveria abrir o menu"))
    with pytest.raises(SystemExit) as saida:
        rodar_main(main_modulo, monkeypatch, "--limpar-estado")
    assert saida.value.code == 1
    assert estado_em_disco.exists()


def test_main_tudo_com_falha_sai_com_codigo_1(main_modulo, monkeypatch):
    registrar_etapas(main_modulo, monkeypatch, falhar=("portal",))
    with pytest.raises(SystemExit) as saida:
        rodar_main(main_modulo, monkeypatch, "tudo")
    assert saida.value.code == 1


def test_main_tudo_com_sucesso_termina_sem_sair_com_erro(main_modulo, monkeypatch):
    registrar_etapas(main_modulo, monkeypatch)
    rodar_main(main_modulo, monkeypatch, "tudo")  # volta normalmente: codigo de saida 0


def test_erro_ao_apagar_o_estado_vira_codigo_1_sem_traceback_na_tela(
        main_modulo, monkeypatch, estado_em_disco, capsys, caplog):
    chamadas = registrar_etapas(main_modulo, monkeypatch)

    def limpar_quebrado(caminho):
        raise PermissionError("arquivo em uso")

    monkeypatch.setattr(main_modulo.estado, "limpar", limpar_quebrado)
    with caplog.at_level(logging.ERROR), pytest.raises(SystemExit) as saida:
        rodar_main(main_modulo, monkeypatch, "tudo", "--limpar-estado")
    assert saida.value.code == 1
    assert chamadas == []  # nao executou nada com o estado antigo ainda no lugar
    assert "Traceback" not in capsys.readouterr().out
    assert "arquivo em uso" in caplog.text