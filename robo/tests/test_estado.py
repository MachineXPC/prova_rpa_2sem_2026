import json
import logging

from modules import estado


def test_carregar_arquivo_ausente_devolve_vazio(tmp_path):
    assert estado.carregar(str(tmp_path / "estado" / "estado.json")) == {}


def test_carregar_arquivo_corrompido_devolve_vazio_e_avisa(tmp_path, caplog):
    caminho = tmp_path / "estado.json"
    caminho.write_text('{"erp": {"NF-1": ', encoding="utf-8")  # JSON cortado no meio
    with caplog.at_level(logging.WARNING):
        assert estado.carregar(str(caminho)) == {}
    assert "corrompido" in caplog.text


def test_carregar_formato_inesperado_devolve_vazio(tmp_path):
    caminho = tmp_path / "estado.json"
    caminho.write_text("[1, 2, 3]", encoding="utf-8")
    assert estado.carregar(str(caminho)) == {}


def test_salvar_e_carregar_de_volta(tmp_path):
    caminho = str(tmp_path / "estado" / "estado.json")  # a pasta ainda nao existe
    dados = {"erp": {"NF-2026-0001": {"status": "LANCADO", "id_erp": "ERP-1"}}}
    estado.salvar(dados, caminho)
    assert estado.carregar(caminho) == dados


def test_salvar_nao_deixa_temporario_para_tras(tmp_path):
    caminho = tmp_path / "estado.json"
    estado.salvar({"erp": {}}, str(caminho))
    assert [p.name for p in tmp_path.iterdir()] == ["estado.json"]


def test_salvar_sobrescreve_sem_corromper(tmp_path):
    caminho = str(tmp_path / "estado.json")
    estado.salvar({"erp": {"a": {"status": "LANCADO", "id_erp": "1"}}}, caminho)
    estado.salvar({"erp": {"b": {"status": "LANCADO", "id_erp": "2"}}}, caminho)
    assert list(estado.carregar(caminho)["erp"]) == ["b"]
    json.loads((tmp_path / "estado.json").read_text(encoding="utf-8"))  # JSON valido


def test_limpar_apaga_e_aceita_arquivo_ausente(tmp_path):
    caminho = tmp_path / "estado.json"
    estado.salvar({"erp": {}}, str(caminho))
    estado.limpar(str(caminho))
    assert not caminho.exists()
    estado.limpar(str(caminho))  # de novo: nao pode dar erro


def test_marcar_concluido_e_consultar():
    e = {}
    assert estado.consultar(e, "erp", "NF-1") is None
    estado.marcar_concluido(e, "erp", "NF-1", {"status": "LANCADO", "id_erp": "ERP-1"})
    estado.marcar_concluido(e, "portal", "NF-1", {"protocolo": "PRT-1"})
    assert estado.consultar(e, "erp", "NF-1") == {"status": "LANCADO", "id_erp": "ERP-1"}
    assert estado.consultar(e, "portal", "NF-1") == {"protocolo": "PRT-1"}
    assert estado.consultar(e, "erp", "NF-2") is None