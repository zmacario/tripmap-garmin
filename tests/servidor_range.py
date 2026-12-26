#!/usr/bin/env python3
"""Tiny local server with Range support, for the resumed-download test. Prints the port; logs ranges in 'pedidos'."""
import http.server, pathlib, socketserver, sys

PASTA = pathlib.Path(sys.argv[1])


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        arq = PASTA / self.path.strip("/")
        if not arq.is_file():
            return self.send_error(404)
        dados, faixa = arq.read_bytes(), self.headers.get("Range")
        with open(PASTA / "pedidos", "a") as f:
            f.write(f"{faixa}\n")
        ini = int(faixa.split("=")[1].split("-")[0]) if faixa else 0
        if ini >= len(dados):
            return self.send_error(416)
        self.send_response(206 if faixa else 200)
        if faixa:
            self.send_header("Content-Range", f"bytes {ini}-{len(dados) - 1}/{len(dados)}")
        self.send_header("Content-Length", str(len(dados) - ini))
        self.end_headers()
        self.wfile.write(dados[ini:])

    def log_message(self, *a):
        pass


# TCPServer, not HTTPServer: HTTPServer looks up the name of 127.0.0.1, which can take over 30 s on macOS
s = socketserver.TCPServer(("127.0.0.1", 0), H)
print(s.server_address[1], flush=True)
s.serve_forever()
