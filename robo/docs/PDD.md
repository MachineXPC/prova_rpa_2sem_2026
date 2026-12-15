# PDD – Contas a Pagar ContaFacil BPO

## 1. Matriz de viabilidade

| Etapa | Regras claras | Dados estruturados | Volume | Repetição | Estabilidade | Decisão | Justificativa |
|---|---|---|---|---|---|---|---|
| Lote de pagamentos (CSV) | Alta | Alta | Alta | Alta | Alta | Automatizar | Regras objetivas (alçada, CNPJ válido, limite de marketing) sobre CSV estruturado, repetidas a cada lote. |
| Faturas em PDF | Alta | Baixa | Média | Alta | Média | Automatizar com revisão humana | Os 3 layouts de PDF exigem extração por regex; arquivo ilegível, campo ausente e anomalia vão para revisão de uma pessoa. |
| Cotação de preços | Alta | Alta | Baixa | Alta | Alta | Automatizar | Consulta simples a uma API em JSON (USD e EUR em paralelo), sem decisão de negócio envolvida. |
| Lançamento no ERP por API | Alta | Alta | Média | Alta | Média | Automatizar | A API tem regras claras e o robô trata a instabilidade (503) com nova tentativa e evita duplicidade pelo estado. |
| Aprovação no portal web | Alta | Média | Média | Alta | Média | Automatizar com revisão humana | Faturas acima da alçada ficam aguardando uma pessoa; as demais dependem da tela, que tem iframe, confirmação e nova aba. |
| Lançamento no ERP desktop | Alta | Baixa | Média | Alta | Baixa | Automatizar com revisão humana | Aplicação desktop acessada só pela tela, então o robô por interface é o caminho; como depende de cliques e layout, uma pessoa confere os lançamentos. |
| Catálogo de produtos | Alta | Média | Média | Média | Média | Automatizar | Raspagem de HTML respeitando o robots.txt, com User-Agent identificado; o catálogo muda com menos frequência. |
| E-mail de resumo | Alta | Alta | Baixa | Alta | Alta | Automatizar | Monta o resumo a partir dos arquivos de saída e envia um único e-mail por execução, sem decisão humana. |