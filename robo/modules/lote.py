from datetime import datetime


def normalizar_valor(texto: str) -> float | None:
    texto = texto.strip()
    texto = texto.replace("R$", "").strip()

    if texto == "":
        return None

    if "," in texto:
        texto = texto.replace(".", "")
        texto = texto.replace(",", ".")

    try:
        return float(texto)
    except ValueError:
        return None


def normalizar_data(texto: str) -> str | None:
    texto = texto.strip()

    try:
        data = datetime.strptime(texto, "%d/%m/%Y")
    except ValueError:
        try:
            data = datetime.strptime(texto, "%Y-%m-%d")
        except ValueError:
            return None

    return data.strftime("%d/%m/%Y")


def _calcula_digito(base: str, pesos: list[int]) -> int:
    soma = sum(int(d) * p for d, p in zip(base, pesos))
    resto = soma % 11
    if resto < 2:
        return 0
    return 11 - resto


def validar_cnpj(texto: str) -> bool:
    digitos = "".join(c for c in texto if c.isdigit())

    if len(digitos) != 14:
        return False

    if digitos == digitos[0] * 14:
        return False

    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]

    base = digitos[:12]
    dv1 = _calcula_digito(base, pesos1)
    dv2 = _calcula_digito(base + str(dv1), pesos2)

    return digitos[12:] == f"{dv1}{dv2}"