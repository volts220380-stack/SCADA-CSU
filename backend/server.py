"""Локальный сервер конфигуратора: раздаёт репозиторий как статику и принимает выгрузку схемы.

Запуск из корня репозитория:
    python backend/server.py [порт]        (по умолчанию 8765)

Интерфейс: http://localhost:8765/frontend/index.html
POST /api/export?format=dwg|dxf[&scale=0.2] — тело: JSON проекта, ответ: файл схемы.
POST /api/switching/list — список бланков переключений; POST /api/switching?ids=a,b — они же в Word.
Нужны ezdxf и python-docx (для бланков); DWG делается через AutoCAD (accoreconsole.exe).
"""
import json
import os
import sys
import tempfile
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "generators", "dwg"))
sys.path.insert(0, os.path.join(HERE, "generators", "docx"))

import structure  # noqa: E402


def _safe(project, default):
    """Имя файла из названия проекта."""
    name = (project.get("name") or default).strip() or default
    return "".join(ch if ch not in '\\/:*?"<>|' else "_" for ch in name)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=REPO, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, data, name, info):
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("X-Package-Info", urllib.parse.quote(json.dumps(info, ensure_ascii=False)))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _switching(self, url):
        """Бланки переключений: список по схеме проекта или документ Word с выбранными (?ids=a,b)."""
        try:
            import switching  # нужен пакет python-docx; без него остальной сервер работает

            n = int(self.headers.get("Content-Length", "0"))
            project = json.loads(self.rfile.read(n).decode("utf-8"))
            if url.path == "/api/switching/list":
                ops, warnings = switching.operations(project)
                return self._json(200, {"operations": [{"id": o["id"], "title": o["title"], "steps": len(o["rows"])} for o in ops],
                                        "warnings": warnings})
            ids = urllib.parse.parse_qs(url.query).get("ids", [""])[0]
            data, info = switching.build(project, [i for i in ids.split(",") if i])
        except (ValueError, json.JSONDecodeError) as e:
            return self._json(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001 - сообщение уходит пользователю
            return self._json(500, {"error": str(e)})
        return self._file(data, _safe(project, "scheme") + " - бланки переключений.docx", info)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        if url.path in ("/api/switching/list", "/api/switching"):
            return self._switching(url)
        if url.path != "/api/export":
            return self._json(404, {"error": "Нет такого адреса"})
        q = urllib.parse.parse_qs(url.query)
        fmt = (q.get("format", ["dwg"])[0]).lower()
        try:
            scale = float(q["scale"][0]) if "scale" in q else None
            if fmt not in ("dwg", "dxf"):
                raise ValueError("format должен быть dwg или dxf")
            n = int(self.headers.get("Content-Length", "0"))
            project = json.loads(self.rfile.read(n).decode("utf-8"))
            if not project.get("series") or not project.get("cells"):
                raise ValueError("В проекте нет серии или ячеек: выберите серию и соберите схему")
        except (ValueError, json.JSONDecodeError) as e:
            return self._json(400, {"error": str(e)})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "scheme." + fmt)
                info = structure.export(project, out, scale)
                data = open(out, "rb").read()
        except Exception as e:  # noqa: BLE001 - сообщение уходит пользователю
            return self._json(500, {"error": str(e)})
        return self._file(data, _safe(project, "scheme") + "." + fmt, info)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print("http://localhost:%d/frontend/index.html" % port)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
