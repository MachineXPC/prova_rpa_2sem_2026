import os
from dotenv import load_dotenv

load_dotenv()

BOT_NAME = str(os.getenv("BOT_NAME", "ContaFacilBot",))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
TIMEOUT_SEGUNDOS = float(os.getenv("TIMEOUT_SEGUNDOS", "10"))
MODO_PRODUCAO = os.getenv("MODO_PRODUCAO", "false").lower() in ("true", "1", "sim")
LIMITE_ALCADA = float(os.getenv("LIMITE_ALCADA", "10000.00"))
LIMITE_MARKETING = float(os.getenv("LIMITE_MARKETING", "5000.00"))