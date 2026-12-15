"""Replica do portal de fornecedores para testar o portal.py com um navegador de verdade.

Imita a estrutura inspecionada no portal real: ids, classes, tabela carregada por
JavaScript (com atraso), paginacao de 7 em 7, iframe da observacao, confirm() ao
aprovar e comprovante em uma nova aba. Os dados abaixo sao inventados para os testes.
"""
import hashlib
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

USUARIO, SENHA = "robo.teste", "senha-de-teste"
LIMITE = 10000.00
POR_PAGINA = 7

FATURAS = [
    ("FT-5001", "Alfa Tecnologia Ltda", "11.222.333/0001-81", "Tecnologia", 3200.00, "02/12/2026"),
    ("FT-5002", "Brilho Servicos de Limpeza ME", "22.333.444/0001-81", "Limpeza", 980.90, "03/12/2026"),
    ("FT-5003", "Caminho Certo Logistica SA", "33.444.555/0001-81", "Logistica", 15800.00, "04/12/2026"),
    ("FT-5004", "Delta Papelaria e Escritorio Ltda", "44.555.666/0001-81", "Escritorio", 412.35, "05/12/2026"),
    ("FT-5005", "Eco Marketing Digital Ltda", "55.666.777/0001-81", "Marketing", 8750.00, "06/12/2026"),
    ("FT-5006", "Fibra Redes Ltda", "66.777.888/0001-81", "Tecnologia", 10000.00, "07/12/2026"),
    ("FT-5007", "Giro Transportes Ltda", "77.888.999/0001-81", "Logistica", 2210.10, "08/12/2026"),
    ("FT-5008", "Horizonte Midia Ltda", "88.999.000/0001-98", "Marketing", 25000.00, "09/12/2026"),
    ("FT-5009", "Alfa Tecnologia Ltda", "11.222.333/0001-81", "Tecnologia", 870.00, "10/12/2026"),
    ("FT-5010", "Brilho Servicos de Limpeza ME", "22.333.444/0001-81", "Limpeza", 1430.00, "11/12/2026"),
    ("FT-5011", "Caminho Certo Logistica SA", "33.444.555/0001-81", "Logistica", 5599.90, "12/12/2026"),
    ("FT-5012", "Eco Marketing Digital Ltda", "55.666.777/0001-81", "Marketing", 10000.01, "13/12/2026"),
    ("FT-5013", "Giro Transportes Ltda", "77.888.999/0001-81", "Logistica", 333.33, "14/12/2026"),
]
CENTROS = {"Tecnologia": "CC-100", "Limpeza": "CC-200", "Logistica": "CC-300",
           "Escritorio": "CC-400", "Marketing": "CC-500"}

CABECALHO = ('<!doctype html><html><head><meta charset="utf-8"><title>{titulo}</title></head><body>'
             '<h1>ContaFacil BPO - Portal de Fornecedores</h1>')

PAGINAS = {
    "login.html": CABECALHO.format(titulo="Portal de Fornecedores - Login") + """
<h2>Acesso restrito</h2>
<form id="form-login">
  <label>Usuario <input id="usuario" name="usuario" type="text"></label>
  <label>Senha <input id="senha" name="senha" type="password"></label>
  <button id="entrar" type="submit">Entrar</button>
</form>
<div id="erro"></div>
<script>
document.getElementById('form-login').addEventListener('submit', async (e) => {
  e.preventDefault();
  const r = await fetch('/api/portal/login', {method: 'POST', body: JSON.stringify({
    usuario: document.getElementById('usuario').value, senha: document.getElementById('senha').value})});
  if (r.ok) { location.href = 'faturas.html'; }
  else { document.getElementById('erro').textContent = 'Usuario ou senha invalidos'; }
});
</script></body></html>""",

    "faturas.html": CABECALHO.format(titulo="Portal de Fornecedores - Faturas pendentes") + """
<div id="carregando">Carregando faturas...</div>
<div id="conteudo" hidden>
  <table id="tabela-faturas">
    <thead><tr><th>Numero</th><th>Fornecedor</th><th>CNPJ</th><th>Categoria</th>
    <th>Valor (R$)</th><th>Vencimento</th><th>Acao</th></tr></thead>
    <tbody></tbody>
  </table>
  <span id="info-pagina"></span>
  <button id="anterior" type="button">&laquo; Anterior</button>
  <button id="proxima" type="button">Proxima &raquo;</button>
</div>
<script>
const brl = (v) => v.toLocaleString('pt-BR', {minimumFractionDigits: 2, maximumFractionDigits: 2});
async function carregar(pagina) {
  const r = await fetch('/api/portal/faturas?pagina=' + pagina);
  if (r.status === 401) { location.href = 'login.html'; return; }
  const d = await r.json();
  const corpo = document.querySelector('#tabela-faturas tbody');
  corpo.innerHTML = '';
  for (const f of d.itens) {
    const tr = document.createElement('tr');
    tr.setAttribute('data-numero', f.numero);
    tr.innerHTML = `<td class="numero">${f.numero}</td><td class="fornecedor">${f.fornecedor}</td>
      <td class="cnpj">${f.cnpj}</td><td class="categoria">${f.categoria}</td>
      <td class="valor">${brl(f.valor)}</td><td class="vencimento">${f.vencimento}</td>
      <td><a class="aprovar" href="aprovar.html?numero=${f.numero}">Aprovar</a></td>`;
    corpo.appendChild(tr);
  }
  document.getElementById('info-pagina').textContent = `Pagina ${d.pagina} de ${d.total_paginas}`;
  document.getElementById('anterior').disabled = d.pagina <= 1;
  document.getElementById('proxima').disabled = d.pagina >= d.total_paginas;
  document.getElementById('proxima').onclick = () => carregar(d.pagina + 1);
  document.getElementById('anterior').onclick = () => carregar(d.pagina - 1);
  document.getElementById('carregando').hidden = true;
  document.getElementById('conteudo').hidden = false;
}
carregar(1);
</script></body></html>""",

    "aprovar.html": CABECALHO.format(titulo="Portal de Fornecedores - Aprovar fatura") + """
<a href="faturas.html">&laquo; Voltar para a lista</a>
<h2>Fatura <span id="numero"></span></h2>
<p>Fornecedor: <span id="fornecedor"></span> | Categoria: <span id="categoria"></span></p>
<p>Valor: R$ <span id="valor"></span> | Vencimento: <span id="vencimento"></span></p>
<label>Centro de custo
  <select id="centro-custo" name="centro-custo">
    <option value="">-- selecione --</option>
    <option value="CC-100">CC-100 - Tecnologia</option><option value="CC-200">CC-200 - Limpeza</option>
    <option value="CC-300">CC-300 - Logistica</option><option value="CC-400">CC-400 - Escritorio</option>
    <option value="CC-500">CC-500 - Marketing</option>
  </select></label>
<p>Observacao do aprovador</p>
<iframe id="frame-observacao" class="frame-observacao" title="Observacao" src="observacao.html"
        width="420" height="110"></iframe>
<button id="aprovar" type="button">Aprovar fatura</button>
<div id="resultado" role="status"></div>
<script>
const numero = new URLSearchParams(location.search).get('numero');
fetch('/api/portal/fatura?numero=' + numero).then(r => r.json()).then(f => {
  document.getElementById('numero').textContent = f.numero;
  document.getElementById('fornecedor').textContent = f.fornecedor;
  document.getElementById('categoria').textContent = f.categoria;
  document.getElementById('valor').textContent = f.valor.toLocaleString('pt-BR', {minimumFractionDigits: 2});
  document.getElementById('vencimento').textContent = f.vencimento;
});
document.getElementById('aprovar').addEventListener('click', async () => {
  if (!confirm('Confirma a aprovacao da fatura ' + numero + '?')) return;
  const obs = document.getElementById('frame-observacao').contentDocument.getElementById('observacao').value;
  const r = await fetch('/api/portal/aprovar', {method: 'POST', body: JSON.stringify({
    numero: numero, centro_custo: document.getElementById('centro-custo').value, observacao: obs})});
  const d = await r.json();
  if (r.ok) {
    document.getElementById('resultado').innerHTML = 'Fatura aprovada. ' +
      '<a id="link-comprovante" href="comprovante.html?protocolo=' + d.protocolo +
      '" target="_blank">Ver comprovante</a>';
  } else { document.getElementById('resultado').textContent = d.erro; }
});
</script></body></html>""",

    "observacao.html": """<!doctype html><html><head><meta charset="utf-8"><title>Observacao</title></head><body>
<textarea id="observacao" name="observacao" rows="4" style="width:400px"
          placeholder="Descreva a aprovacao..."></textarea></body></html>""",

    "comprovante.html": CABECALHO.format(titulo="Comprovante de aprovacao") + """
<h2>Comprovante de aprovacao</h2>
<div class="caixa" id="comprovante">Carregando...</div>
<script>
const p = new URLSearchParams(location.search).get('protocolo') || '';
fetch('/api/portal/comprovante?protocolo=' + p).then(async r => {
  const caixa = document.getElementById('comprovante');
  if (!r.ok) { caixa.textContent = 'Protocolo nao encontrado.'; return; }
  const d = await r.json();
  caixa.textContent = 'Protocolo: ' + d.protocolo + ' | Fatura ' + d.numero + ' | ' + d.centro_custo;
});
</script></body></html>""",
}


class PortalFalso(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, atraso: float = 0.3):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.atraso = atraso
        self.sessoes: set[str] = set()
        self.protocolos: dict[str, dict] = {}
        self.aprovacoes: list[dict] = []  # tudo que o servidor aceitou, em ordem
        self.falhar: set[str] = set()  # numeros que o servidor recusa (simula erro)
        self.trava = threading.Lock()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"

    def iniciar(self) -> "PortalFalso":
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def parar(self) -> None:
        self.shutdown()
        self.server_close()


def _fatura_dict(f) -> dict:
    return {"numero": f[0], "fornecedor": f[1], "cnpj": f[2], "categoria": f[3],
            "valor": f[4], "vencimento": f[5]}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _enviar(self, status, corpo: bytes, tipo: str, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, status, dado, extra=None):
        self._enviar(status, json.dumps(dado).encode(), "application/json; charset=utf-8", extra)

    def _logado(self) -> bool:
        cookie = self.headers.get("Cookie", "")
        return any(c.strip() == f"sessao={s}" for s in self.server.sessoes for c in cookie.split(";"))

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path.startswith("/portal/"):
            pagina = PAGINAS.get(url.path.rsplit("/", 1)[-1])
            if pagina is None:
                return self._enviar(404, b"nao encontrada", "text/plain")
            return self._enviar(200, pagina.encode(), "text/html; charset=utf-8")
        if url.path == "/api/portal/faturas":
            if not self._logado():
                return self._json(401, {"erro": "sessao invalida"})
            time.sleep(self.server.atraso)  # simula o carregamento lento
            total = (len(FATURAS) + POR_PAGINA - 1) // POR_PAGINA
            pagina = max(1, min(total, int(q.get("pagina", "1"))))
            ini = (pagina - 1) * POR_PAGINA
            itens = [_fatura_dict(f) for f in FATURAS[ini:ini + POR_PAGINA]]
            return self._json(200, {"pagina": pagina, "total_paginas": total, "itens": itens})
        if url.path == "/api/portal/fatura":
            if not self._logado():
                return self._json(401, {"erro": "sessao invalida"})
            for f in FATURAS:
                if f[0] == q.get("numero"):
                    return self._json(200, _fatura_dict(f))
            return self._json(404, {"erro": "fatura nao encontrada"})
        if url.path == "/api/portal/comprovante":
            p = self.server.protocolos.get(q.get("protocolo", ""))
            return self._json(200, p) if p else self._json(404, {"erro": "protocolo nao encontrado"})
        return self._json(404, {"erro": "rota nao encontrada"})

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/portal/login":
            if corpo.get("usuario") == USUARIO and corpo.get("senha") == SENHA:
                token = secrets.token_hex(8)
                self.server.sessoes.add(token)
                return self._json(200, {"ok": True}, {"Set-Cookie": f"sessao={token}; Path=/"})
            return self._json(401, {"erro": "usuario ou senha invalidos"})
        if self.path == "/api/portal/aprovar":
            if not self._logado():
                return self._json(401, {"erro": "sessao invalida"})
            numero, cc = str(corpo.get("numero", "")), str(corpo.get("centro_custo", ""))
            obs = str(corpo.get("observacao", "")).strip()
            fatura = next((f for f in FATURAS if f[0] == numero), None)
            if fatura is None:
                return self._json(404, {"erro": "fatura nao encontrada"})
            if numero in self.server.falhar:
                return self._json(422, {"erro": "erro simulado pelo teste"})
            if cc not in CENTROS.values():
                return self._json(422, {"erro": "centro de custo invalido"})
            if not obs:
                return self._json(422, {"erro": "observacao obrigatoria"})
            if fatura[4] > LIMITE:
                return self._json(422, {"erro": "valor acima do limite de alcada do robo"})
            prot = "PRT-" + hashlib.sha1(f"{numero}|{cc}".encode()).hexdigest()[:8].upper()
            with self.server.trava:
                self.server.protocolos[prot] = {"protocolo": prot, "numero": numero, "centro_custo": cc}
                self.server.aprovacoes.append({"numero": numero, "centro_custo": cc,
                                               "observacao": obs, "protocolo": prot})
            return self._json(200, {"protocolo": prot})
        return self._json(404, {"erro": "rota nao encontrada"})