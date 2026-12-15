import os

from dotenv import load_dotenv

load_dotenv()

BOT_NAME = str(os.getenv("BOT_NAME", "ContaFacilBot"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
TIMEOUT_SEGUNDOS = float(os.getenv("TIMEOUT_SEGUNDOS", "10"))
MODO_PRODUCAO = os.getenv("MODO_PRODUCAO", "false").lower() in ("true", "1", "sim")
LIMITE_ALCADA = float(os.getenv("LIMITE_ALCADA", "10000.00"))
LIMITE_MARKETING = float(os.getenv("LIMITE_MARKETING", "5000.00"))

# Credenciais: sem valor padrao. Os valores reais ficam no .env (fora do Git).
RA = str(os.getenv("RA", ""))
PORTAL_URL = str(os.getenv("PORTAL_URL", "http://localhost:8000"))
PORTAL_USUARIO = str(os.getenv("PORTAL_USUARIO", ""))
PORTAL_SENHA = str(os.getenv("PORTAL_SENHA", ""))
ERP_TOKEN = str(os.getenv("ERP_TOKEN", ""))
ERP_URL = str(os.getenv("ERP_URL", "http://localhost:8000/api/erp/lancamentos"))
SMTP_HOST = str(os.getenv("SMTP_HOST", "localhost"))
SMTP_PORTA = int(os.getenv("SMTP_PORTA", "1025"))
SMTP_TLS = os.getenv("SMTP_TLS", "false").lower() in ("true", "1", "sim")
SMTP_USUARIO = str(os.getenv("SMTP_USUARIO", ""))
SMTP_SENHA = str(os.getenv("SMTP_SENHA", ""))
EMAIL_REMETENTE = str(os.getenv("EMAIL_REMETENTE", "robo@contafacil.local"))
EMAIL_DESTINATARIO = str(os.getenv("EMAIL_DESTINATARIO", "gestor@contafacil.local"))
PASTA_LOTES = str(os.getenv("PASTA_LOTES", "../dados/lotes"))
PASTA_FATURAS = str(os.getenv("PASTA_FATURAS", "../dados/faturas"))
ESTADO_ARQUIVO = str(os.getenv("ESTADO_ARQUIVO") or "estado/estado.json")
ARQUIVO_FORNECEDORES = str(os.getenv("ARQUIVO_FORNECEDORES", "../dados/fornecedores.xlsx"))
SAIDA_DIR = str(os.getenv("SAIDA_DIR", "saida"))
CATALOGO_URL = str(os.getenv("CATALOGO_URL", "http://localhost:8000/catalogo/"))
USER_AGENT = str(os.getenv("USER_AGENT", "ContaFacilBot/1.0"))
ROBOTS_URL = str(os.getenv("ROBOTS_URL", "http://localhost:8000/robots.txt"))
JANELA_ERP = str(os.getenv("JANELA_ERP") or "ERP Legado - Contas a Pagar")
PASTA_EVIDENCIAS = str(os.getenv("PASTA_EVIDENCIAS") or "saida/evidencias")