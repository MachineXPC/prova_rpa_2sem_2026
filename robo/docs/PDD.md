# PDD – Contas a Pagar ContaFacil BPO

## 1. Matriz de viabilidade

| Etapa | Regras claras | Dados estruturados | Volume | Repetição | Estabilidade | Decisão | Justificativa |
|---|---|---|---|---|---|---|---|
| Lote de pagamentos (CSV) | Alta | Alta | Alta | Alta | Alta | Automatizar com revisão humana | Regras objetivas (alçada, CNPJ válido, limite de marketing) sobre CSV estruturado; pagamento acima da alçada, com CNPJ inválido ou com valor inválido sai do fluxo e vai para uma pessoa. |
| Faturas em PDF | Alta | Baixa | Média | Alta | Média | Automatizar com revisão humana | Os 3 layouts de PDF exigem extração por regex; arquivo ilegível, campo ausente e anomalia vão para revisão de uma pessoa. |
| Cotação de preços | Alta | Alta | Baixa | Alta | Alta | Automatizar | Consulta simples a uma API em JSON (USD e EUR em paralelo), sem decisão de negócio envolvida. |
| Lançamento no ERP por API | Alta | Alta | Média | Alta | Média | Automatizar | A API tem regras claras e o robô trata a instabilidade (503) com nova tentativa e evita duplicidade pelo estado. |
| Aprovação no portal web | Alta | Média | Média | Alta | Média | Automatizar com revisão humana | Faturas acima da alçada ficam aguardando uma pessoa; as demais dependem da tela, que tem iframe, confirmação e nova aba. |
| Lançamento no ERP desktop | Alta | Baixa | Média | Alta | Baixa | Automatizar com revisão humana | Aplicação desktop acessada só pela tela, então o robô por interface é o caminho; como depende de cliques e layout, uma pessoa confere os lançamentos. |
| Catálogo de produtos | Alta | Média | Média | Média | Média | Automatizar | Raspagem de HTML respeitando o robots.txt, com User-Agent identificado; o catálogo muda com menos frequência. |
| E-mail de resumo | Alta | Alta | Baixa | Alta | Alta | Automatizar | Monta o resumo a partir dos arquivos de saída e envia um único e-mail por execução, sem decisão humana. |

## 2. AS-IS e TO-BE

### AS-IS (processo manual)

1. Abre cada CSV do lote de pagamentos e confere, linha a linha, fornecedor, CNPJ, valor e data. Risco: valores e datas chegam em formatos diferentes, um CNPJ inválido ou um erro de digitação passa sem ser visto e, com muitas linhas, a conferência demora.
2. Compara cada pagamento com o limite de alçada e o limite de marketing e separa os que precisam de aprovação. Risco: esquecer a regra ou aplicá-la de um jeito diferente a cada dia.
3. Abre os PDFs das faturas, um por um, e anota número, documento, emissão, vencimento, valor e e-mail. Risco: os PDFs têm três layouts, um arquivo ilegível pode ficar sem registro e a leitura manual é lenta.
4. Confere cada fatura na planilha de fornecedores para ver se o fornecedor está cadastrado. Risco: esquecer de conferir ou deixar passar um fornecedor sem cadastro.
5. Procura anomalias: número de fatura repetido, vencimento antes da emissão e valor acima da alçada. Risco: uma duplicidade entre arquivos diferentes é difícil de enxergar a olho.
6. Consulta a cotação do dólar e do euro e converte as faturas em moeda estrangeira para reais. Risco: cada pessoa consulta num horário e a cotação muda, além do erro de conta.
7. Digita cada fatura válida no ERP: número, documento, vencimento e valor em reais. Risco: é a etapa mais demorada, com erro de digitação, fatura lançada duas vezes e, se o ERP cair no meio, ninguém sabe onde parou.
8. Entra no portal web, faz login e percorre as páginas de faturas pendentes. Risco: pular uma página ou uma fatura.
9. Abre cada fatura, escolhe o centro de custo pela categoria, escreve a observação, confirma e anota o protocolo. Risco: centro de custo errado, aprovação acima da alçada, aprovação repetida e protocolo perdido.
10. Abre o ERP desktop e digita, tela por tela, cada pagamento aprovado do lote, na ordem da lista. Risco: é uma digitação repetitiva em várias telas, com erro de digitação, pagamento pulado ou fora de ordem e lançamento de um pagamento que não estava aprovado.
11. Abre o site do catálogo e copia os produtos para uma planilha. Risco: cópia errada, trabalho lento e consulta ao site sem respeitar as regras dele (robots.txt).
12. Escreve o e-mail de resumo com as contagens de cada etapa, anexa o Excel e envia. Risco: contagem errada, anexo esquecido ou e-mail completo de fornecedor exposto (LGPD).

### TO-BE (processo automatizado)

1. `lote`: lê os CSVs de `dados/lotes/` e o cadastro `dados/fornecedores.xlsx`, normaliza valor, data e CNPJ, valida o CNPJ e aplica a alçada e o limite de marketing. Grava o status de cada pagamento em `saida/lote_resultado.csv`. **Chama uma pessoa:** `AUDITORIA` (análise humana), `REJEITADO_CADASTRO` (CNPJ inválido) e `ERRO_CRITICO` (o lote é interrompido e as linhas seguintes ficam `NAO_PROCESSADO`).
2. Cotação: busca o dólar e o euro em paralelo na API de cotação e guarda os valores na memória para o passo seguinte. Não grava arquivo.
3. `faturas`: lê os PDFs de `dados/faturas/` e o cadastro `dados/fornecedores.xlsx`, extrai os campos, converte para reais pela cotação e procura anomalias. Grava `saida/relatorio_faturas.xlsx`, com as abas `faturas`, `pendencias`, `resumo_fornecedor` e `anomalias`. **Chama uma pessoa:** arquivo ilegível, campo ausente, fornecedor não cadastrado e anomalias ficam nas abas `pendencias` e `anomalias` para revisão.
4. `erp`: lê as faturas de `saida/relatorio_faturas.xlsx` e lança uma a uma na API do ERP, com fila, três workers e nova tentativa quando o ERP responde 503. Grava `saida/lancamentos_erp.csv` e o progresso em `estado/estado.json`, e por isso uma segunda execução não lança de novo o que já foi lançado. **Chama uma pessoa:** as faturas com status `FALHA` ficam marcadas e o robô segue com as demais.
5. `portal`: faz login no portal, lê as faturas pendentes em todas as páginas e grava `saida/portal_pendencias.csv`. Aprova cada fatura com o centro de custo da categoria e grava `saida/portal_aprovacoes.csv` (número, centro de custo, status e protocolo), além do progresso em `estado/estado.json`. **Chama uma pessoa:** fatura acima da alçada fica `AGUARDANDO_HUMANO` e não é aprovada pelo robô; se uma fatura falhar, o erro vai para o log e o robô continua com a próxima.
6. `desktop`: lê `saida/lote_resultado.csv` e lança no ERP desktop, pela tela e na ordem do arquivo, só os pagamentos com status `APROVADO`. Tira uma captura de tela antes do primeiro lançamento e outra depois do último, e as grava como `antes.png` e `depois.png` em `saida/evidencias/`. Se a janela do ERP não estiver aberta, o robô não digita nada e termina com erro. **Chama uma pessoa:** confere os lançamentos feitos pela tela, porque esse caminho é o menos estável.
7. `catalogo`: acessa o site do catálogo identificando o robô pelo User-Agent e respeitando o `robots.txt`. Grava os produtos em `saida/catalogo.csv`.
8. `email`: lê `saida/lote_resultado.csv`, `saida/lancamentos_erp.csv`, `saida/portal_aprovacoes.csv`, `saida/catalogo.csv` e `saida/relatorio_faturas.xlsx`, monta o resumo com as contagens e envia por e-mail com o Excel anexado. Não grava a senha nem o e-mail completo no log. **Chama uma pessoa:** se o envio falhar, o robô termina com erro e o motivo fica no log.


## 3. Regras de negócio e exceções

### O que o robô decide sozinho

O robô aplica as regras abaixo, nesta ordem, a cada pagamento do lote. A primeira regra que bater define o status.

| Regra | Condição | Resultado |
|---|---|---|
| 1. Valor inválido | O valor não pôde ser lido como número ou é menor ou igual a zero. | `ERRO_CRITICO`, e o lote é interrompido |
| 2. CNPJ inválido | O CNPJ não passa na validação. | `REJEITADO_CADASTRO`, e o robô segue para a próxima linha |
| 3. Acima da alçada | O valor é maior que `LIMITE_ALCADA`. | `AUDITORIA` |
| 4. Marketing acima do limite | A categoria do fornecedor é Marketing (obtida em `dados/fornecedores.xlsx` pelo CNPJ) e o valor é maior que `LIMITE_MARKETING`. Um CNPJ válido que não está no cadastro não passa por esta regra. | `AUDITORIA` |
| 5. Demais casos | Nenhuma das regras anteriores bateu. | `APROVADO` |

### O que o robô devolve para uma pessoa

| Situação | Status | Quem trata | O que a pessoa faz |
|---|---|---|---|
| Pagamento acima de `LIMITE_ALCADA`, ou de Marketing acima de `LIMITE_MARKETING` | `AUDITORIA` | Auditoria | Analisa o pagamento e decide se libera ou recusa; enquanto isso o robô não o lança. |
| CNPJ do pagamento inválido | `REJEITADO_CADASTRO` | Cadastro de fornecedores | Confere o CNPJ com o fornecedor, corrige o dado no cadastro ou no arquivo e inclui o pagamento num novo lote. |
| Valor inválido ou menor ou igual a zero; as linhas seguintes do mesmo lote não são avaliadas | `ERRO_CRITICO` na linha e `NAO_PROCESSADO` nas seguintes | Contas a pagar (quem gera o lote) | Corrige o valor na origem do arquivo e reenvia o lote, para que as linhas `NAO_PROCESSADO` sejam avaliadas. |
| Fatura acima da alçada no portal | `AGUARDANDO_HUMANO` | Gestor financeiro | Aprova ou recusa a fatura direto no portal; o robô não aprova esse valor sozinho. |
| Falha ao lançar no ERP ou ao aprovar no portal | `FALHA` | Suporte de TI (quem opera o robô) | Lê o log em `saida/logs/`, corrige a causa e roda de novo; o estado em `estado/estado.json` evita repetir o que já foi feito. |
| Fatura em PDF que não pôde ser lida | `ARQUIVO_ILEGIVEL` | Contas a pagar | Pede ao fornecedor uma cópia legível da fatura e a coloca na pasta `dados/faturas/`. |
| Fatura sem um campo obrigatório | `CAMPO_AUSENTE:<campo>` | Contas a pagar | Abre o PDF, confere o campo que falta e pede ao fornecedor a correção ou digita o dado. |
| Fornecedor da fatura sem cadastro | `FORNECEDOR_NAO_CADASTRADO` | Cadastro de fornecedores | Confirma que o fornecedor é legítimo e o inclui em `dados/fornecedores.xlsx`. |
| Número de fatura repetido | `NUMERO_DUPLICADO` | Contas a pagar | Confere se a fatura foi enviada duas vezes e descarta a repetida. |
| Vencimento anterior à emissão | `VENCIMENTO_ANTES_EMISSAO` | Contas a pagar | Confere as datas com o fornecedor e corrige a fatura. |
| Valor da fatura acima da alçada | `VALOR_ACIMA_ALCADA` | Gestor financeiro | Decide se autoriza a fatura antes de ela ser aprovada. |

**Erro crítico.** Quando uma linha do lote tem valor inválido ou menor ou igual a zero, o robô registra `ERRO_CRITICO`, anota o erro no log e interrompe aquele lote com `break`. As linhas que vêm depois dela, no mesmo arquivo, entram no resultado como `NAO_PROCESSADO`, com CNPJ, valor e vencimento vazios. O robô para porque um valor inválido pode indicar um arquivo corrompido ou com colunas deslocadas, e então não dá para confiar nas linhas seguintes: pular só a linha ruim e continuar poderia aprovar pagamentos com dados trocados, um erro mais caro de desfazer do que um lote parado. O CNPJ inválido é diferente, porque afeta só aquele fornecedor; por isso o robô rejeita a linha e segue. O próximo lote da pasta continua sendo processado normalmente.

## 4. Sistemas, credenciais e entradas/saídas

| Etapa | Sistema | Como o robô acessa | Credenciais (só os nomes) | Entrada | Saída |
|---|---|---|---|---|---|
| `lote` | CSVs de pagamentos e cadastro de fornecedores | Arquivo local | nenhuma | `dados/lotes/` e `dados/fornecedores.xlsx` | `saida/lote_resultado.csv` |
| Cotação | API de cotação do portal (`PORTAL_URL`) | API HTTP | nenhuma | Moedas USD e EUR | Cotações em memória, sem arquivo |
| `faturas` | PDFs das faturas e cadastro de fornecedores | Arquivo local | nenhuma | `dados/faturas/`, `dados/fornecedores.xlsx` e as cotações | `saida/relatorio_faturas.xlsx` |
| `erp` | ERP, pela API de lançamentos (`ERP_URL`) | API HTTP | `ERP_TOKEN` | `saida/relatorio_faturas.xlsx` e `estado/estado.json` | `saida/lancamentos_erp.csv` e `estado/estado.json` |
| `portal` | Portal web de aprovação (`PORTAL_URL`) | Navegador (Selenium) | `PORTAL_USUARIO` e `PORTAL_SENHA`; o `RA` entra na observação da aprovação | Faturas pendentes do portal e `estado/estado.json` | `saida/portal_pendencias.csv`, `saida/portal_aprovacoes.csv` e `estado/estado.json` |
| `desktop` | ERP desktop (janela `JANELA_ERP`) | Tela (PyAutoGUI) | nenhuma | `saida/lote_resultado.csv`, só os pagamentos `APROVADO` | `saida/evidencias/antes.png` e `saida/evidencias/depois.png` |
| `catalogo` | Site do catálogo de produtos (`CATALOGO_URL`) | HTTP, com raspagem do HTML (`USER_AGENT` e `robots.txt`) | nenhuma | Páginas do catálogo | `saida/catalogo.csv` |
| `email` | Servidor SMTP (`SMTP_HOST`) | SMTP | `SMTP_USUARIO` e `SMTP_SENHA` | `saida/lote_resultado.csv`, `saida/lancamentos_erp.csv`, `saida/portal_aprovacoes.csv`, `saida/catalogo.csv` e `saida/relatorio_faturas.xlsx` | E-mail de resumo, com o Excel anexado, para `EMAIL_DESTINATARIO` |

As credenciais ficam no arquivo `.env`, que não é versionado; o repositório guarda só o `.env.example`, com os nomes das variáveis e nenhum valor.

## 5. Controles e riscos

**Limite de alçada.** Quem define o limite é a própria empresa, pelo gestor financeiro (ou pela diretoria), porque é uma decisão de risco do negócio: até que valor um pagamento pode seguir sem que uma pessoa o veja. Ele fica em configuração (`LIMITE_ALCADA`, lido do `.env` pelo `settings.py`, com padrão `10000.00`) e não escrito no código por três motivos. A empresa pode mudar o valor sem pedir uma alteração de código nem refazer os testes. O mesmo valor é usado pelo `lote`, pelo `faturas` e pelo `portal`, então existe uma única fonte e as etapas não ficam em desacordo. E a mudança aparece como alteração de configuração, e não escondida dentro de uma linha de lógica. O mesmo vale para `LIMITE_MARKETING`.

**Segregação de funções.** O mesmo robô lança a fatura no ERP (`erp`) e a aprova no portal (`portal`). O risco é que ninguém mais confira esse caminho: um erro de regra, uma fatura falsa colocada na pasta ou uma credencial roubada poderia fazer o robô registrar e aprovar um pagamento sozinho, e a segregação de funções existe justamente para impedir isso. A alçada reduz o risco, porque o que passa do limite fica `AGUARDANDO_HUMANO`, mas os valores abaixo dele são aprovados sem o olhar de uma segunda pessoa. Eu recomendaria à empresa usar credenciais separadas para lançar e para aprovar, cada uma com a permissão mínima (a do ERP só lança, a do portal só aprova); manter o limite de alçada definido e revisado pelo gestor financeiro; e fazer, por uma pessoa de fora do robô, uma revisão por amostragem das aprovações registradas em `saida/portal_aprovacoes.csv`, com o protocolo e o e-mail de resumo.

**Duplicidade entre execuções.** Depois que uma fatura é lançada com sucesso (`LANCADO`) ou que o ERP responde que ela já existia (`JA_LANCADO`), o robô grava o número, o status e o `id_erp` na seção `erp` de `estado/estado.json`; as aprovações do portal ficam na seção `portal`, com o centro de custo e o protocolo. Em uma nova execução, antes de chamar a API, o robô consulta o estado: se o número já está lá, ele pula o lançamento sem fazer nenhuma chamada, devolve `JA_LANCADO` com zero tentativas e mantém o mesmo `id_erp`. Só os itens concluídos entram no estado, então uma falha não impede uma nova tentativa. Como segunda barreira, o próprio ERP responde 409 quando recebe um número repetido, e o robô trata isso como `JA_LANCADO`.

**Interrupção no meio.** O estado é gravado a cada item concluído, e não só no final, e a gravação é atômica: o robô escreve num arquivo temporário e o troca pelo `estado.json` com `os.replace`, então uma queda durante a gravação não deixa o arquivo pela metade. Se o robô cair, ou for interrompido com Ctrl+C, e for reiniciado, ele retoma de onde parou: o que já foi lançado ou aprovado é pulado e o restante continua. Se o `estado.json` sumir ou estiver corrompido, o robô o trata como vazio e recomeça do zero, e nesse caso o 409 do ERP evita lançamentos repetidos. Resta uma janela pequena, que é um limite do desenho: se o robô cair depois que o portal aceitou uma aprovação e antes de ela ser gravada no estado, essa fatura será aprovada de novo na próxima execução, e o portal registra a repetição como `duplicada`. Por isso, depois de uma queda, o log e o e-mail de resumo devem ser conferidos.

**Estado e sistema divergem.** O robô confia no estado, e não no ERP: antes de montar a fila, o `erp` consulta o `estado.json`, e quem já consta como lançado nem entra na fila, sem nenhuma chamada ao ERP. Se o estado diz que a fatura foi lançada mas o ERP não tem o registro (por exemplo, depois da restauração de um backup antigo do ERP), o robô pula a fatura, devolve `JA_LANCADO` com zero tentativas e o `id_erp` guardado, e a divergência passa despercebida. Esse é o caso mais perigoso, porque o relatório mostra a fatura como lançada e ela nunca chega ao ERP, o que pode atrasar um pagamento sem que ninguém perceba. No caso inverso, o ERP tem o registro e o estado não (o robô caiu antes de gravar, ou o `estado.json` sumiu ou foi corrompido e o robô o tratou como vazio): o robô tenta lançar, o ERP responde 409, o robô trata isso como `JA_LANCADO` e grava a fatura no estado. A divergência se corrige sozinha, o custo é uma chamada a mais e o risco no ERP é baixo. No portal não existe essa segunda barreira: se o estado não registrou uma aprovação que o portal já aceitou, o robô aprova de novo, e o servidor do portal apenas marca a repetição como `duplicada`. Recomendo à empresa três cuidados. Primeiro, quando houver motivo para desconfiar que o ERP perdeu dados, reconciliar o estado com o ERP antes de rodar, comparando os números do `estado.json` com os registros do ERP e removendo do estado o que o ERP não tem; o robô hoje não faz essa conferência. Segundo, no ERP, limpar o estado (`--limpar-estado`) é uma saída segura, porque o 409 impede que o robô duplique o que já existe e o que falta é lançado; no portal isso não vale, porque limpar o estado repetiria as aprovações. Terceiro, fazer a conferência por amostragem, por uma pessoa, para ver se faturas marcadas como `JA_LANCADO` com zero tentativas existem de fato no ERP, e olhar no e-mail de resumo a quantidade de `JA_LANCADO`: um número maior que o esperado é sinal de divergência.