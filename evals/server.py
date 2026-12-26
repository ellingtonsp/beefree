"""Receives FreeBee ratings from the iPhone (/eval), and answers MCP clients (/mcp).

Listens on this Mac only. For /eval, Tailscale's HTTPS proxy says whose device each request came from, and anything
that isn't the owner's is refused. /mcp is read-only and needs a token from tokens.py, wherever the request comes
from. Logs times and results, never contents.
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import mcp_server
import store
import tokens

PORT = int(os.environ.get("FREEBEE_EVALS_PORT", "8462"))
OWNER = os.environ.get("FREEBEE_EVALS_OWNER", "").lower()
LIMIT = 5_000_000


class Handler(BaseHTTPRequestHandler):
    server_version = "freebee-evals"
    sys_version = ""

    def reply(self, status):
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        self.send_header("Content-Length", "0")
        # The body may be unread after a refusal.
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def allowed(self):
        logins = self.headers.get_all("Tailscale-User-Login") or []
        return bool(OWNER) and [l.lower() for l in logins] == [OWNER]

    def target(self):
        parts = self.path.split("/")
        return parts[2] if len(parts) == 3 and parts[1] == "eval" and store.UUID.match(parts[2]) else None

    def do_GET(self):
        if self.path == "/mcp":
            return self.reply(405)
        self.reply(204 if self.path == "/health" and self.allowed() else 404)

    def do_POST(self):
        if self.path != "/mcp":
            return self.reply(404)
        # MCP clients aren't web pages; a page in a browser always says where it's from.
        if self.headers.get("Origin"):
            return self.reply(403)
        kind, _, token = (self.headers.get("Authorization") or "").partition(" ")
        db = store.connect()
        try:
            scopes = tokens.scopes_for(db, token.strip()) if kind.lower() == "bearer" and token.strip() else None
        finally:
            db.close()
        if scopes is None:
            return self.reply(401)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 100_000:
                return self.reply(400)
            message = json.loads(self.rfile.read(length))
        except ValueError:
            return self.reply(400)
        if not isinstance(message, dict):
            return self.reply(400)
        answer = mcp_server.answer(message, scopes)
        if answer is None:
            return self.reply(202)
        body = json.dumps(answer, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        if not self.allowed():
            return self.reply(403)
        id = self.target()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if not id or length <= 0:
            return self.reply(400)
        if length > LIMIT:
            return self.reply(413)
        try:
            report = json.loads(self.rfile.read(length))
            if str(report.get("id", "")).upper() != id.upper():
                raise store.Bad("id mismatch")
            db = store.connect()
            try:
                store.save(db, id, report)
            finally:
                db.close()
        except (ValueError, AttributeError, TypeError):
            return self.reply(400)
        self.reply(204)

    def do_DELETE(self):
        if not self.allowed():
            return self.reply(403)
        id = self.target()
        if not id:
            return self.reply(400)
        db = store.connect()
        try:
            store.delete(db, id)
        finally:
            db.close()
        self.reply(204)

    def log_request(self, code="-", size="-"):
        print(time.strftime("%Y-%m-%d %H:%M:%S"), self.command, code, flush=True)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if not OWNER:
        sys.exit("Set FREEBEE_EVALS_OWNER to the Tailscale login that may send ratings.")
    store.connect().close()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "listening", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
