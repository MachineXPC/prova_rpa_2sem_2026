from pypdf import PdfReader

leitor = PdfReader("../dados/faturas/nf-2026-0105.pdf")
for pagina in leitor.pages:
    print(pagina.extract_text())