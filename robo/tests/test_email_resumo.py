import email
import logging
import socketserver
import threading
from email import policy
from pathlib import Path

import pandas as pd
import pytest

from modules import email_resumo
from modules.email_resumo import (
    coletar_resumo,
    contar_status,
    executar_email,
    mascarar_email,
    montar_mensagem,
)


# ---------- servidor SMTP falso (mesmo comportamento do servidor.py: sem TLS, sem login obrigatorio) ----------

class _SMTP(socketserver.StreamRequestHandler):
    recebidos: list = []
    comandos: list = []

    def _r(self, linha):
        self.wfile.write((linha + "\r\n").encode())

    def handle(self):
        self._r("220 smtp.teste ESMTP")
        while True:
            bruto = self.rfile.readline()
            if not bruto:
                return
            cmd = bruto.decode("utf-8", "replace").strip()
            up = cmd.upper()
            _SMTP.comandos.append(up.split()[0] if up else "")
            if up.startswith("EHLO"):
                self.wfile.write(b"250-smtp.teste\r\n250-AUTH PLAIN LOGIN\r\n250 8BITMIME\r\n")
            elif up.startswith("AUTH"):
                self._r("235 2.7.0 Autenticado")
            elif up.startswith("MAIL FROM:") or up.startswith("RCPT TO:") or up in ("RSET", "NOOP"):
                self._r("250 OK")
            elif up == "DATA":
                self._r("354 Termine com <CRLF>.<CRLF>")
                linhas = []
                while True:
                    ln = self.rfile.readline()
                    if not ln or ln in (b".\r\n", b".\n"):
                        break
                    linhas.append(ln[1:] if ln.startswith(b"..") else ln)
                _SMTP.recebidos.append(b"".join(linhas))
                self._r("250 OK: mensagem recebida")
            elif up == "STARTTLS":
                self._r("454 TLS nao disponivel no servidor de testes")
            elif up == "QUIT":
                self._r("221 Ate logo")
                return
            else:
                self._r("502 Comando nao implementado")


class _Servidor(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


@pytest.fixture
def smtp():
    _SMTP.recebidos = []
    _SMTP.comandos = []
    srv = _Servidor(("127.0.0.1", 0), _SMTP)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.porta = srv.server_address[1]
    yield srv
    srv.shutdown()
    srv.server_close()


def _saida(tmp_path, com_excel=True):
    saida = tmp_path / "saida"
    saida.mkdir(exist_ok=True)
    (saida / "lote_resultado.csv").write_text(
        "lote,id_pagamento,cnpj,valor,vencimento,status\n"
        "l1,1,x,1,01/01/2026,APROVADO\n"
        "l1,2,x,1,01/01/2026,APROVADO\n"
        "l1,3,x,1,01/01/2026,AUDITORIA\n",
        encoding="utf-8",
    )
    (saida / "lancamentos_erp.csv").write_text(
        "numero,status,id_erp,tentativas\n"
        "NF-1,LANCADO,ERP-1,1\nNF-2,LANCADO,ERP-2,3\nNF-3,JA_LANCADO,,1\nNF-4,FALHA,,3\n",
        encoding="utf-8",
    )
    (saida / "catalogo.csv").write_text("nome,preco\na,1\nb,2\n", encoding="utf-8")
    if com_excel:
        with pd.ExcelWriter(saida / "relatorio_faturas.xlsx", engine="openpyxl") as w:
            pd.DataFrame({"arquivo": ["x"]}).to_excel(w, sheet_name="faturas", index=False)
            pd.DataFrame({"arquivo": ["a", "b"], "motivo": ["m", "m"]}).to_excel(
                w, sheet_name="pendencias", index=False)
            pd.DataFrame({"arquivo": ["c"], "tipo": ["t"], "detalhe": ["d"]}).to_excel(
                w, sheet_name="anomalias", index=False)
    return saida


# ---------- mascara (LGPD) ----------

@pytest.mark.parametrize("entrada,esperado", [
    ("gestor@contafacil.local", "g***@contafacil.local"),
    ("a@b.com", "a***@b.com"),
    ("sem-arroba", "***"),
    ("", "***"),
    ("@dominio.com", "***"),
])
def test_mascarar_email(entrada, esperado):
    assert mascarar_email(entrada) == esperado


# ---------- contagem ----------

def test_contar_status(tmp_path):
    saida = _saida(tmp_path)
    assert contar_status(saida / "lote_resultado.csv") == {"APROVADO": 2, "AUDITORIA": 1}


def test_arquivo_ausente_conta_zero_e_avisa(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        assert contar_status(tmp_path / "nao_existe.csv") == {}
    assert "nao encontrado" in caplog.text


def test_coletar_resumo(tmp_path):
    saida = _saida(tmp_path)
    r = coletar_resumo(str(saida))
    assert r["pagamentos"] == {"APROVADO": 2, "AUDITORIA": 1}
    assert r["lancamentos"]["LANCADO"] == 2
    assert r["pendencias"] == 2
    assert r["anomalias"] == 1
    assert r["aprovacoes"] == 0  # portal_aprovacoes.csv ainda nao existe
    assert r["produtos"] == 2


def test_coletar_resumo_sem_nenhum_arquivo(tmp_path):
    r = coletar_resumo(str(tmp_path))
    assert r["pagamentos"] == {} and r["pendencias"] == 0 and r["produtos"] == 0


# ---------- mensagem ----------

def test_mensagem_cabecalhos_corpo_e_anexo(tmp_path):
    saida = _saida(tmp_path)
    msg = montar_mensagem(coletar_resumo(str(saida)), "robo@x.local", "gestor@x.local",
                          str(saida / "relatorio_faturas.xlsx"))
    assert msg["Subject"].startswith("[RPA ContaFacil] Resumo da execucao")
    assert msg["From"] == "robo@x.local" and msg["To"] == "gestor@x.local"
    corpo = msg.get_body(preferencelist=("plain",)).get_content()
    assert "APROVADO: 2" in corpo and "AUDITORIA: 1" in corpo and "Total: 3" in corpo
    assert "Lancadas no ERP: 2" in corpo and "Pendencias: 2" in corpo and "Anomalias: 1" in corpo
    anexos = list(msg.iter_attachments())
    assert len(anexos) == 1
    assert anexos[0].get_filename() == "relatorio_faturas.xlsx"
    assert anexos[0].get_content() == (saida / "relatorio_faturas.xlsx").read_bytes()


def test_mensagem_sem_excel_segue_sem_anexo(tmp_path, caplog):
    saida = _saida(tmp_path, com_excel=False)
    with caplog.at_level(logging.WARNING):
        msg = montar_mensagem(coletar_resumo(str(saida)), "r@x", "d@x",
                              str(saida / "relatorio_faturas.xlsx"))
    assert list(msg.iter_attachments()) == []
    assert "sem anexo" in caplog.text


# ---------- envio ----------

def _executar(tmp_path, smtp, **extra):
    saida = _saida(tmp_path)
    args = dict(saida_dir=str(saida), host="127.0.0.1", porta=smtp.porta, usar_tls=False,
                usuario="", senha="", remetente="robo@contafacil.local",
                destinatario="gestor@contafacil.local", timeout=5.0)
    args.update(extra)
    return executar_email(**args)


def test_envio_chega_no_servidor(tmp_path, smtp):
    assert _executar(tmp_path, smtp) is True
    assert len(_SMTP.recebidos) == 1
    recebido = email.message_from_bytes(_SMTP.recebidos[0], policy=policy.default)
    assert recebido["Subject"].startswith("[RPA ContaFacil] Resumo da execucao")
    assert [a.get_filename() for a in recebido.iter_attachments()] == ["relatorio_faturas.xlsx"]
    assert "STARTTLS" not in _SMTP.comandos and "AUTH" not in _SMTP.comandos


def test_login_so_com_usuario(tmp_path, smtp):
    assert _executar(tmp_path, smtp, usuario="robo", senha="segredo") is True
    assert "AUTH" in _SMTP.comandos


def test_starttls_so_quando_ligado(tmp_path, smtp, caplog):
    # O servidor de testes nao oferece STARTTLS: com SMTP_TLS ligado o envio falha
    # (o smtplib nem tenta), e o robo nao cai, so devolve False e registra o erro.
    with caplog.at_level(logging.ERROR):
        assert _executar(tmp_path, smtp, usar_tls=True) is False
    assert "SMTPNotSupportedError" in caplog.text
    assert _SMTP.recebidos == []


def test_servidor_fora_do_ar_nao_derruba(tmp_path, smtp):
    porta = smtp.porta
    smtp.shutdown()
    smtp.server_close()
    assert _executar(tmp_path, smtp, porta=porta) is False


def test_log_nao_expoe_senha_nem_email_completo(tmp_path, smtp, caplog):
    with caplog.at_level(logging.DEBUG):
        _executar(tmp_path, smtp, usuario="robo", senha="SenhaSuperSecreta")
        smtp.shutdown()
        smtp.server_close()
        _executar(tmp_path, smtp, usuario="robo", senha="SenhaSuperSecreta")  # caminho de erro
    assert "SenhaSuperSecreta" not in caplog.text
    assert "gestor@contafacil.local" not in caplog.text
    assert "g***@contafacil.local" in caplog.text
