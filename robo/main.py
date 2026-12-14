import logging
import sys

from config import settings
from modules import catalogo, cotacao, faturas, lote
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


COMANDOS = {
    "config": mostrar_config,
    "lote": executar_lote,
    "catalogo": executar_catalogo,
    "faturas": executar_faturas,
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
