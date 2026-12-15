# ContaFacil RPA – robô de contas a pagar

Robô em Python para o contas a pagar da ContaFacil BPO. Desenho do processo, regras e riscos: [`docs/PDD.md`](docs/PDD.md).

## 1. Arquitetura

O `main.py` traduz o comando em uma função de `COMANDOS`. Cada comando usa um módulo de `modules/`. As configurações vêm de `config/settings.py`, que lê o `.env`.

```
python main.py <comando>
        |
     main.py ----------------- config/settings.py  (lê o .env)
        |                      modules/logger.py   (log em saida/logs/)
        |
        |-- config    -> mostra as configurações (senha e token mascarados)
        |-- lote      -> modules/lote.py
        |-- catalogo  -> modules/catalogo.py
        |-- faturas   -> modules/cotacao.py   (USD e EUR em paralelo)
        |                modules/faturas.py   (PDFs e Excel)
        |-- erp       -> modules/erp.py       (fila com workers; usa estado.py)
        |-- portal    -> modules/portal.py    (Selenium; usa estado.py)
        |-- email     -> modules/email_resumo.py
        |-- desktop   -> modules/desktop.py   (PyAutoGUI; fora do tudo)
        '-- tudo      -> lote -> catalogo -> faturas -> erp -> portal -> email
```

Entradas e saídas. A pasta `dados/` fica ao lado de `robo/` (`../dados`); `saida/` fica dentro de `robo/`.

```
dados/lotes/*.csv + dados/fornecedores.xlsx --lote-----> saida/lote_resultado.csv
site do catálogo ---------------------------catalogo--> saida/catalogo.csv
dados/faturas/*.pdf + API de cotação -------faturas---> saida/relatorio_faturas.xlsx
saida/relatorio_faturas.xlsx ---------------erp--------> saida/lancamentos_erp.csv (+ estado/estado.json)
portal web ---------------------------------portal------> saida/portal_pendencias.csv, saida/portal_aprovacoes.csv (+ estado)
saida/lote_resultado.csv (só APROVADO) -----desktop-----> saida/evidencias/antes.png, depois.png
arquivos de saida/ -------------------------email-------> e-mail de resumo com o Excel anexado
```

No `tudo`, a falha de uma etapa não derruba as seguintes, exceto o `erp`, que é pulado se o `faturas` falhar. O `desktop` fica fora do `tudo`.

## 2. Instalação

Requisitos: Python 3.10+ (testado com 3.13), Chrome (`portal`) e Windows (`desktop`). O `desktop` não foi testado em macOS nem em Linux; no Linux o `pygetwindow` nem importa.

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Se o PowerShell bloquear o `Activate.ps1`: `Set-ExecutionPolicy -Scope Process RemoteSigned`.

## 3. Configuração do `.env`

```
copy .env.example .env
```

O `.env` não é versionado. O repositório só tem o `.env.example`, com nomes e sem valores.

| Variável | Valor | Uso |
|---|---|---|
| `ERP_TOKEN` | obrigatório | Token do ERP (`erp`) |
| `PORTAL_USUARIO`, `PORTAL_SENHA` | obrigatório | Login do portal (`portal`) |
| `RA` | obrigatório | Observação de cada aprovação (`portal`) |
| `SMTP_USUARIO`, `SMTP_SENHA` | só se o SMTP exigir login | Envio do resumo (`email`) |

As demais têm valor padrão em `config/settings.py`: `BOT_NAME`, `MODO_PRODUCAO`, `PASTA_LOTES`, `PASTA_FATURAS`, `ARQUIVO_FORNECEDORES`, `SAIDA_DIR`, `CATALOGO_URL`, `USER_AGENT`, `ROBOTS_URL`, `ERP_URL`, `PORTAL_URL`, `LIMITE_ALCADA`, `LIMITE_MARKETING`, `MAX_RETRIES`, `TIMEOUT_SEGUNDOS`, `SMTP_HOST`, `SMTP_PORTA`, `SMTP_TLS`, `EMAIL_REMETENTE`, `EMAIL_DESTINATARIO`, `ESTADO_ARQUIVO`, `JANELA_ERP`, `PASTA_EVIDENCIAS`. Os nomes e os valores em uso aparecem em `python main.py config` (senha e token mascarados); os nomes sem valor estão no `.env.example`.

## 4. Como executar

São duas pastas de trabalho diferentes:

- **Raiz do repositório** (a pasta que contém `robo/`, `dados/` e `sistema/`): sobe o sistema de teste (ERP, portal, cotação e SMTP), em um terminal separado.

  ```
  python sistema/servidor.py
  python sistema/servidor.py --reset    # zera os registros do servidor
  ```

- **Pasta `robo/`**: roda o robô, com `python main.py <comando>`. Sem argumento, abre um menu.

| Comando | O que faz | O que gera |
|---|---|---|
| `config` | Mostra as configurações | – |
| `lote` | Valida os pagamentos dos CSVs | `saida/lote_resultado.csv` |
| `catalogo` | Raspa o catálogo, respeitando o `robots.txt` | `saida/catalogo.csv` |
| `faturas` | Lê os PDFs, converte moedas, aponta pendências e anomalias | `saida/relatorio_faturas.xlsx` |
| `erp` | Lança as faturas por API, com fila, workers e novas tentativas | `saida/lancamentos_erp.csv`, `estado/estado.json` |
| `portal` | Aprova as faturas no portal, pelo navegador | `saida/portal_pendencias.csv`, `saida/portal_aprovacoes.csv`, `estado/estado.json` |
| `email` | Envia o resumo com o Excel anexado | – |
| `desktop` | Lança no ERP desktop os pagamentos `APROVADO` | `saida/evidencias/antes.png`, `depois.png` |
| `tudo` | Roda `lote`, `catalogo`, `faturas`, `erp`, `portal`, `email` | O de cada etapa |
| `tudo --limpar-estado` | Apaga o estado e roda o `tudo` | O de cada etapa |

Logs em `saida/logs/`. Código de saída `0` em sucesso, diferente de `0` em falha. Testes: `python -m pytest tests -q`.

`--limpar-estado` apaga o estado do `erp` e do `portal`. Use com `python sistema/servidor.py --reset` (rodado na raiz do repositório): sem o reset, o portal aprova as faturas de novo.

## 5. Decisões e limitações

### Decisões

1. **O `tudo` pula o `erp` se o `faturas` falhar.**
   - Alternativa descartada: rodar o `erp` mesmo assim.
   - Motivo: o `erp` lê o Excel sem checar a data e lançaria dados de uma execução antiga.

2. **O estado é gravado a cada item, e não no fim da etapa.**
   - Alternativa descartada: gravar uma vez, no fim.
   - Motivo: uma queda no meio perderia o progresso, e o portal repetiria aprovações. A gravação é atômica (arquivo temporário e `os.replace`).

3. **O lote para no `ERRO_CRITICO` e marca o resto como `NAO_PROCESSADO`.**
   - Alternativa descartada: pular só a linha inválida.
   - Motivo: valor inválido pode indicar arquivo corrompido, e as linhas seguintes deixam de ser confiáveis. A regra vem do enunciado. O CNPJ inválido só rejeita a linha.

4. **O `--limpar-estado` só vale para o `tudo`.**
   - Alternativa descartada: aceitar em qualquer comando.
   - Motivo: apagar o estado repete aprovações no portal, e em um comando isolado o erro seria fácil. Nos outros comandos o robô recusa, com código de saída 1.

5. **O estado guarda só o que deu certo.**
   - Alternativa descartada: gravar também as falhas.
   - Motivo: a falha precisa ser refeita na próxima execução.

### Limitações

1. **Cotação fora do ar: as faturas em USD e EUR somem do fluxo sem aviso.** Ficam sem `valor_brl` e fora de `pendencias`, o `erp` as pula sem registrar e o `faturas` termina com código 0.
   - Correção: gerar a pendência `COTACAO_INDISPONIVEL`, avisar no `erp` ao pular e repetir a consulta antes de desistir.

2. **Estado diz "lançado", mas o ERP foi resetado.** O robô confia no estado e não consulta o ERP: a fatura sai como `JA_LANCADO`, com 0 tentativas, e nunca chegou ao ERP.
   - Correção: comparar o estado com o ERP antes de rodar. No ERP, `tudo --limpar-estado` é seguro, porque o 409 impede duplicar.

3. **Queda entre a aprovação no portal e a gravação do estado.** A fatura é aprovada de novo, e o servidor registra `duplicada`.
   - Correção: gravar uma marca "em andamento" antes de aprovar e conferir no portal ao retomar.

4. **O `desktop` só roda com o ERP aberto na tela e não confirma o que lançou.** Risco ainda não observado: o teclado ABNT2 pode errar caracteres como `/`. Nos 7 lançamentos de teste, todos saíram certos.
   - Correção: pedir API ou importação em lote ao ERP; ou usar `pywinauto` com área de transferência e ler a tela para confirmar.