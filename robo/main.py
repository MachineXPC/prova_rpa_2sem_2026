import sys
from config import settings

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

    comando = sys.argv[1]

    if comando == "config":
        mostrar_config()
    else:
        print("Comando desconhecido")


if __name__ == "__main__":
    main()