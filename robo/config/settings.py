import os
from dotenv import load_dotenv

load_dotenv()

BOT_NAME = str(os.getenv("BOT_NAME", "ContaFacilBot",))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
TIMEOUT_SEGUNDOS = float(os.getenv("TIMEOUT_SEGUNDOS", "10"))
MODO_PRODUCAO = os.getenv("MODO_PRODUCAO", "false").lower() in ("true", "1", "sim")
LIMITE_ALCADA = float(os.getenv("LIMITE_ALCADA", "10000.00"))
LIMITE_MARKETING = float(os.getenv("LIMITE_MARKETING", "5000.00"))

RA = str(os.getenv("RA", "6326017"))
PORTAL_URL = str(os.getenv("PORTAL_URL", "http://localhost:8000"))
PORTAL_USUARIO = str(os.getenv("PORTAL_USUARIO", "robo.contas"))
PORTAL_SENHA = str(os.getenv("PORTAL_SENHA", "Rpa@2026"))
ERP_TOKEN = str(os.getenv("ERP_TOKEN", "tk-contafacil-2026"))
SMTP_HOST = str(os.getenv("SMTP_HOST", "localhost"))
SMTP_PORTA = int(os.getenv("SMTP_PORTA", "1025"))
SMTP_TLS = os.getenv("SMTP_TLS", "false").lower() in ("true", "1", "sim")
EMAIL_REMETENTE = str(os.getenv("EMAIL_REMETENTE", "robo@contafacil.local"))
EMAIL_DESTINATARIO = str(os.getenv("EMAIL_DESTINATARIO", "gestor@contafacil.local"))
PASTA_LOTES = str(os.getenv("PASTA_LOTES", "../dados/lotes"))
ARQUIVO_FORNECEDORES = str(os.getenv("ARQUIVO_FORNECEDORES", "../dados/fornecedores.xlsx"))
SAIDA_DIR = str(os.getenv("SAIDA_DIR", "saida"))
CATALOGO_URL = str(os.getenv("CATALOGO_URL", "http://localhost:8000/catalogo/"))
USER_AGENT = str(os.getenv("USER_AGENT", "ContaFacilBot/1.0"))
ROBOTS_URL = str(os.getenv("ROBOTS_URL", "http://localhost:8000/robots.txt"))