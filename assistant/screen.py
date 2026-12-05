"""画面: 黒板をブラウザに映す小さなサーバー（この Mac の中からだけ見える）。

GET  /        画面
GET  /events  黒板が変わるたびに中身を送る（Server-Sent Events）
POST /point   ユーザーがカーソルで指したもの {"type", "label"}（label が空なら指すのをやめた）
POST /pin     項目のピン留めを切り替える {"id"}
POST /clear   地図を白紙に戻す
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("web") / "index.html"


def serve(board, port):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body=b"", ctype="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path != "/events":
                return self._send(404)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            v = -1
            try:
                while True:
                    state, nv = board.snapshot()
                    if nv != v:
                        v = nv
                        self.wfile.write(f"data: {json.dumps(state, ensure_ascii=False)}\n\n".encode())
                    else:
                        self.wfile.write(b": ping\n\n")  # つながっているか確かめる
                    self.wfile.flush()
                    board.wait(v)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            # ほかのサイトのページから勝手に送られないように、この画面からの送信だけ受ける
            origin = self.headers.get("Origin", "")
            host = self.headers.get("Host", "")
            if origin and origin != f"http://{host}":
                return self._send(403)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self._send(415)
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(min(n, 10000)) or b"{}")
            except json.JSONDecodeError:
                return self._send(400)
            if self.path == "/point":
                board.point(str(body.get("type", "項目")), body.get("label") or "")
            elif self.path == "/pin":
                board.toggle_pin(str(body.get("id", "")))
            elif self.path == "/clear":
                board.clear()
            else:
                return self._send(404)
            self._send(204)

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
