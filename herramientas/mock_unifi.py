"""Controlador UniFi SIMULADO (solo para pruebas locales).

Imita el login de UniFi OS y el comando authorize-guest.
Uso:  python herramientas/mock_unifi.py      → http://localhost:8443  (usuario: portal / prueba123)
"""
import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USUARIO, CLAVE = "portal", "prueba123"
TOKEN, CSRF = "tok_" + secrets.token_hex(8), "csrf_" + secrets.token_hex(8)


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, estado, obj, extra=None):
        cuerpo = json.dumps(obj).encode()
        self.send_response(estado)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _cuerpo(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path == "/":
            return self._json(200, {}, {"X-CSRF-Token": CSRF})  # parece UniFi OS
        self._json(404, {"meta": {"rc": "error", "msg": "not found"}})

    def do_POST(self):
        if self.path == "/api/auth/login":
            b = self._cuerpo()
            if b.get("username") != USUARIO or b.get("password") != CLAVE:
                return self._json(401, {"error": "invalid credentials"})
            return self._json(200, {"username": USUARIO},
                              {"Set-Cookie": f"TOKEN={TOKEN}; Path=/; HttpOnly", "X-CSRF-Token": CSRF})
        m = re.fullmatch(r"/proxy/network/api/s/([^/]+)/cmd/stamgr", self.path)
        if m:
            ok = f"TOKEN={TOKEN}" in self.headers.get("Cookie", "") and self.headers.get("X-CSRF-Token") == CSRF
            if not ok:
                return self._json(401, {"meta": {"rc": "error", "msg": "api.err.LoginRequired"}})
            b = self._cuerpo()
            print(f"[mock-unifi] sitio={m.group(1)} {b}", flush=True)
            if b.get("cmd") != "authorize-guest" or not b.get("mac"):
                return self._json(400, {"meta": {"rc": "error", "msg": "api.err.InvalidPayload"}})
            return self._json(200, {"meta": {"rc": "ok"}, "data": [{"mac": b["mac"]}]})
        self._json(404, {"meta": {"rc": "error", "msg": "not found"}})


if __name__ == "__main__":
    print(f"[mock-unifi] escuchando en http://localhost:8443  (usuario: {USUARIO} / {CLAVE})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8443), Mock).serve_forever()
