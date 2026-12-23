#!/usr/bin/env python3
"""Verificação dos endereços (scripts/verificar_links.py), com um servidor local. Sem internet."""
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
sys.path.insert(0, str(RAIZ / "scripts"))
import verificar_links as vl  # noqa: E402

PAGINAS = {
    "/zip": (200, b"PK\x03\x04resto"), "/json": (200, b'\xef\xbb\xbf{"a": 1}'), "/lista": (200, b"[1]"),
    "/html": (200, b"<html>Pagina nao encontrada</html>"), "/arcgis": (200, b'{"error":{"code":500}}'),
    "/ckan": (200, b'{"help": "x", "success": false}'), "/robo": (200, b"<html>Just a moment...</html>"),
    "/403": (403, b""), "/404": (404, b""), "/500": (500, b""), "/503": (503, b"<title>Just a moment...</title>"),
}


class S(BaseHTTPRequestHandler):
    def do_GET(self):
        cod, corpo = PAGINAS[self.path]
        self.send_response(cod); self.send_header("Content-Length", str(len(corpo))); self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), S)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
for caminho, espera, estado in (
        ("/zip", "zip", "ok"), ("/json", "json", "ok"), ("/lista", "json", "ok"), ("/html", None, "ok"), ("/html", "Pagina", "ok"),
        ("/html", "zip", "quebrado"), ("/arcgis", "json", "quebrado"), ("/ckan", "json", "quebrado"), ("/robo", "zip", "recusou"),
        ("/403", "zip", "recusou"), ("/404", "zip", "quebrado"), ("/500", "zip", "fora"), ("/503", "zip", "recusou")):
    r = vl.sondar(base + caminho, espera, timeout=5)
    assert r[0] == estado, (caminho, espera, r)
srv.shutdown(); srv.server_close()
assert vl.sondar(base + "/zip", "zip", timeout=5)[0] == "fora"      # ninguém atende na porta

# todo endereço do catálogo sabe o que esperar, e toda fonte usada nos pacotes entra no teste
itens = list(vl.itens_fontes()) + list(vl.itens_ferramentas())
assert all(i["espera"] and i["url"].startswith("http") for i in itens), itens
usadas = {f for f in vl.pacotes_por_fonte() if not vl.fontes.FONTES[f].get("local")}
assert usadas <= {i["id"] for i in itens}, usadas


# avisos: quebrado já; fora e recusou só na segunda semana, e nunca para as fontes que não atendem o GitHub
def semana(**estados):
    return {"data": "2026-01-01", "itens": {k: {"estado": v, "motivo": "m", "nome": k, "paises": [], "url": "http://x/", "onde": "o"}
                                            for k, v in estados.items()}}


antes = semana(a="ok", b="fora", c="recusou", d="ok", e="fora")
agora = semana(a="fora", b="fora", c="fora", d="quebrado", e="ok", f="fora")
ids = lambda x: [i["id"] for i in x]  # noqa: E731
assert ids(vl.avisos(agora, antes)) == ["b", "c", "d"] and ids(vl.avisos(agora)) == ["d"]
vl.fontes.FONTES["b"] = {"so_local": True}
assert ids(vl.avisos(agora, antes)) == ["c", "d"]
del vl.fontes.FONTES["b"]

# a comparação lê os logs como o GitHub os entrega (data e hora no começo de cada linha)
with tempfile.TemporaryDirectory() as t:
    for n, s in (("agora", agora), ("antes", antes)):
        Path(t, n).write_text("2026-01-01T00:00:00Z linha\n2026-01-01T00:00:01Z RESULTADO: " + json.dumps(s) + "\n2026-01-01T00:00:02Z fim\n")
    p = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts" / "verificar_links.py"), "comparar", f"{t}/agora", f"{t}/antes"],
                       capture_output=True, text=True)
    assert p.returncode == 0 and "avisos: 3" in p.stdout and "sem aviso por enquanto: a (fora, m); f (fora, m)" in p.stdout, p.stdout + p.stderr
print("teste_links ok")
