import csv
import logging
import smtplib
from collections import Counter
from email.message import EmailMessage
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

ASSUNTO = "[RPA ContaFacil] Resumo da execucao"
NOME_EXCEL = "relatorio_faturas.xlsx"


# 3 - LGPD: nunca escrever e-mail completo nem senha no log
def mascarar_email(email: str) -> str:
    """gestor@contafacil.local -> g***@contafacil.local"""
    usuario, arroba, dominio = (email or "").partition("@")
    if not arroba or not usuario or not dominio:
        return "***"
    return f"{usuario[0]}***@{dominio}"


# 2.1 - Contar os dados do resumo
def _ler_csv(caminho: Path) -> list[dict]:
    try:
        with open(caminho, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        log.warning("Arquivo %s nao encontrado: contagem 0", caminho.name)
        return []


def contar_status(caminho: Path) -> Counter:
    return Counter(linha["status"] for linha in _ler_csv(caminho))


def contar_linhas_csv(caminho: Path) -> int:
    return len(_ler_csv(caminho))


def contar_linhas_aba(caminho: Path, aba: str) -> int:
    try:
        return len(pd.read_excel(caminho, sheet_name=aba))
    except (FileNotFoundError, ValueError):  # arquivo ou aba ausente
        log.warning("Aba %s de %s nao encontrada: contagem 0", aba, caminho.name)
        return 0


def coletar_resumo(saida_dir: str) -> dict:
    saida = Path(saida_dir)
    excel = saida / NOME_EXCEL
    return {
        "pagamentos": contar_status(saida / "lote_resultado.csv"),
        "lancamentos": contar_status(saida / "lancamentos_erp.csv"),
        "pendencias": contar_linhas_aba(excel, "pendencias"),
        "anomalias": contar_linhas_aba(excel, "anomalias"),
        "aprovacoes": contar_linhas_csv(saida / "portal_aprovacoes.csv"),
        "produtos": contar_linhas_csv(saida / "catalogo.csv"),
    }


# 2.2 - Montar a mensagem
def montar_texto(resumo: dict) -> str:
    linhas = ["Resumo da execucao do robo ContaFacil", "", "Pagamentos (lote) por status:"]
    if resumo["pagamentos"]:
        for status, qtd in sorted(resumo["pagamentos"].items()):
            linhas.append(f"  {status}: {qtd}")
    else:
        linhas.append("  nenhum pagamento processado")
    linhas.append(f"  Total: {sum(resumo['pagamentos'].values())}")

    lanc = resumo["lancamentos"]
    linhas += [
        "",
        "Faturas:",
        f"  Lancadas no ERP: {lanc.get('LANCADO', 0)}",
        f"  Ja lancadas: {lanc.get('JA_LANCADO', 0)}",
        f"  Falhas no ERP: {lanc.get('FALHA', 0)}",
        f"  Pendencias: {resumo['pendencias']}",
        f"  Anomalias: {resumo['anomalias']}",
        "",
        "Portal de fornecedores:",
        f"  Aprovacoes: {resumo['aprovacoes']}",
        "",
        "Catalogo:",
        f"  Produtos: {resumo['produtos']}",
        "",
        "O relatorio de faturas segue em anexo.",
    ]
    return "\n".join(linhas)


def montar_mensagem(resumo: dict, remetente: str, destinatario: str,
                    caminho_excel: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = remetente
    msg["To"] = destinatario
    msg["Subject"] = ASSUNTO
    msg.set_content(montar_texto(resumo))

    if caminho_excel:
        try:
            with open(caminho_excel, "rb") as f:
                conteudo = f.read()
        except FileNotFoundError:
            log.warning("Excel %s nao encontrado: e-mail segue sem anexo", Path(caminho_excel).name)
        else:
            msg.add_attachment(
                conteudo,
                maintype="application",
                subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename=NOME_EXCEL,
            )
    return msg


# 2.3 - Enviar
def enviar_email(msg: EmailMessage, host: str, porta: int, usar_tls: bool,
                 usuario: str, senha: str, timeout: float) -> None:
    with smtplib.SMTP(host, porta, timeout=timeout) as smtp:
        if usar_tls:
            smtp.starttls()
        if usuario:
            smtp.login(usuario, senha)
        smtp.send_message(msg)
    log.info("E-mail enviado para %s via %s:%s", mascarar_email(msg["To"]), host, porta)


def executar_email(saida_dir: str, host: str, porta: int, usar_tls: bool, usuario: str,
                   senha: str, remetente: str, destinatario: str, timeout: float) -> bool:
    resumo = coletar_resumo(saida_dir)
    msg = montar_mensagem(resumo, remetente, destinatario, str(Path(saida_dir) / NOME_EXCEL))
    try:
        enviar_email(msg, host, porta, usar_tls, usuario, senha, timeout)
    except (OSError, smtplib.SMTPException) as erro:
        # Sem traceback com dados: so o tipo do erro e o destinatario mascarado.
        log.error("Falha ao enviar e-mail para %s: %s", mascarar_email(destinatario),
                  type(erro).__name__)
        return False
    return True
