import logging
import sys

from config import settings
from modules import catalogo, cotacao, desktop, email_resumo, erp, faturas, lote, portal
from modules.logger import configurar_logger


def mostrar_config() -> None:
    for nome, valor in vars(settings).items():
        if nome.isupper():
            if "SENHA" in nome or "TOKEN" in nome:
                print(f"{nome} = ****")
            else:
                print(f"{nome} = {valor!r} ({type(valor).__name__})")


def executar_lote() -> None:
    resultados = lote.executar_lote(
        settings.PASTA_LOTES,
        settings.ARQUIVO_FORNECEDORES,
        settings.SAIDA_DIR + "/lote_resultado.csv",
        settings.LIMITE_ALCADA,
        settings.LIMITE_MARKETING,
    )
    print(f"{len(resultados)} pagamentos processados")


def executar_catalogo() -> None:
    produtos = catalogo.raspar_catalogo(
        settings.CATALOGO_URL,
        settings.USER_AGENT,
        settings.ROBOTS_URL,
    )
    catalogo.salvar_catalogo(produtos, settings.SAIDA_DIR + "/catalogo.csv")
    print(f"{len(produtos)} produtos salvos")


def executar_faturas() -> None:
    cotacoes = cotacao.buscar_cotacoes()
    resultado = faturas.analisar_faturas(
        settings.PASTA_FATURAS,
        settings.ARQUIVO_FORNECEDORES,
        settings.LIMITE_ALCADA,
        cotacoes,
    )
    faturas.gerar_relatorio(resultado, settings.SAIDA_DIR + "/relatorio_faturas.xlsx")
    print(
        f"{len(resultado['faturas'])} faturas lidas, "
        f"{len(resultado['pendencias'])} pendencias, "
        f"{len(resultado['anomalias'])} anomalias"
    )


def executar_erp() -> None:
    resultados = erp.executar_erp(
        settings.SAIDA_DIR + "/relatorio_faturas.xlsx",
        settings.SAIDA_DIR + "/lancamentos_erp.csv",
        settings.ERP_URL,
        settings.ERP_TOKEN,
        settings.TIMEOUT_SEGUNDOS,
        settings.MAX_RETRIES,
        settings.ESTADO_ARQUIVO,
    )
    lancados = sum(1 for r in resultados if r["status"] == "LANCADO")
    ja_lancados = sum(1 for r in resultados if r["status"] == "JA_LANCADO")
    falhas = sum(1 for r in resultados if r["status"] == "FALHA")
    print(f"{lancados} lancados, {ja_lancados} ja lancados, {falhas} falharam")


def executar_email() -> None:
    enviado = email_resumo.executar_email(
        settings.SAIDA_DIR,
        settings.SMTP_HOST,
        settings.SMTP_PORTA,
        settings.SMTP_TLS,
        settings.SMTP_USUARIO,
        settings.SMTP_SENHA,
        settings.EMAIL_REMETENTE,
        settings.EMAIL_DESTINATARIO,
        settings.TIMEOUT_SEGUNDOS,
    )
    if enviado:
        print(f"E-mail enviado para {email_resumo.mascarar_email(settings.EMAIL_DESTINATARIO)}")
    else:
        print("E-mail nao enviado (veja o log)")
        # O main() captura a excecao, registra no log e sai com codigo 1.
        raise RuntimeError("Falha ao enviar o e-mail de resumo")


def executar_portal() -> None:
    resultados = portal.executar_portal(
        settings.PORTAL_URL,
        settings.PORTAL_USUARIO,
        settings.PORTAL_SENHA,
        settings.RA,
        settings.LIMITE_ALCADA,
        settings.SAIDA_DIR,
        settings.ESTADO_ARQUIVO,
        settings.TIMEOUT_SEGUNDOS,
    )
    aprovadas = sum(1 for r in resultados if r["status"] == "APROVADA")
    aguardando = sum(1 for r in resultados if r["status"] == "AGUARDANDO_HUMANO")
    falhas = sum(1 for r in resultados if r["status"] == "FALHA")
    print(f"{aprovadas} aprovadas, {aguardando} aguardando humano, {falhas} falharam")


def executar_desktop() -> None:
    caminho_csv = settings.SAIDA_DIR + "/lote_resultado.csv"
    aprovados = desktop.ler_aprovados(caminho_csv)
    lancados = desktop.executar_desktop(caminho_csv, settings.PASTA_EVIDENCIAS)
    print(f"{lancados} registros lançados")
    # 0 com pagamentos aprovados significa que a janela do ERP nao estava aberta.
    # 0 sem nenhum aprovado e normal: nao havia o que lancar.
    if lancados == 0 and aprovados:
        print("Nenhum registro lancado: abra a janela do ERP e rode de novo (veja o log)")
        sys.exit(1)


COMANDOS = {
    "config": mostrar_config,
    "lote": executar_lote,
    "catalogo": executar_catalogo,
    "faturas": executar_faturas,
    "erp": executar_erp,
    "email": executar_email,
    "portal": executar_portal,
    "desktop": executar_desktop,
}


def menu() -> None:
    while True:
        print("0 - Sair")
        for numero, nome in enumerate(COMANDOS, start=1):
            print(f"{numero} - {nome}")
        escolha = input("Opcao: ").strip()
        nomes = list(COMANDOS)
        if escolha == "0":
            return
        elif escolha.isdigit() and 1 <= int(escolha) <= len(nomes):
            COMANDOS[nomes[int(escolha) - 1]]()
        else:
            print("Opcao invalida")


def main() -> None:
    configurar_logger(settings.SAIDA_DIR + "/logs")

    if len(sys.argv) < 2:
        menu()
        return

    comando = sys.argv[1]

    if comando in COMANDOS:
        try:
            COMANDOS[comando]()
        except Exception:
            logging.exception("Falha ao executar %s", comando)
            sys.exit(1)
    else:
        print(f"Comando desconhecido: {comando}")
        sys.exit(1)


if __name__ == "__main__":
    main()