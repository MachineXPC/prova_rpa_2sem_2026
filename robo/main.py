import sys

from config import settings
from modules import lote
from modules.logger import configurar_logger


def mostrar_config() -> None:
    for nome, valor in vars(settings).items():
        if nome.isupper():
            if "SENHA" in nome or "TOKEN" in nome:
                print(f"{nome} = ****")
            else:
                print(f"{nome} = {valor!r} ({type(valor).__name__})")


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: python main.py <comando>")
        return

    configurar_logger(settings.SAIDA_DIR + "/logs")

    comando = sys.argv[1]

    if comando == "config":
        mostrar_config()
    elif comando == "lote":
        resultados = lote.executar_lote(
            settings.PASTA_LOTES,
            settings.ARQUIVO_FORNECEDORES,
            settings.SAIDA_DIR + "/lote_resultado.csv",
            settings.LIMITE_ALCADA,
            settings.LIMITE_MARKETING,
        )
        print(f"{len(resultados)} pagamentos processados")
    else:
        print("Comando desconhecido")


if __name__ == "__main__":
    main()