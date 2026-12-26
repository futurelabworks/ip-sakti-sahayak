import http.server
import importlib.util
import json
import threading
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "download_laws.py"
PDF = b"%PDF-1.7\n" + b"x" * 6000 + b"\n%%EOF\n"
PAGES = {"/good.pdf": PDF, "/blocked.pdf": b"<html>Access denied</html>" * 500, "/cut.pdf": PDF[:-8]}


class Site(http.server.BaseHTTPRequestHandler):
    hits = []

    def do_GET(self):
        self.hits.append(self.path)
        body = PAGES.get(self.path)
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *args):
        pass


@pytest.fixture
def tool(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("download_laws", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Site.hits.clear()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(module, "FOLDER", tmp_path / "laws")
    monkeypatch.setattr(module, "WAIT", 0)
    monkeypatch.setattr(module, "DOCUMENTS", [(f"{n}.pdf", n, f"{base}/{n}.pdf") for n in ("good", "blocked", "cut", "gone")])
    yield module
    server.shutdown()


def test_keeps_real_pdfs_and_lists_the_rest(tool, capsys):
    assert tool.main() == 1
    assert sorted(p.name for p in tool.FOLDER.iterdir()) == ["good.pdf", "manifest.json"]
    assert [m["file"] for m in json.loads((tool.FOLDER / "manifest.json").read_text())] == ["good.pdf"]
    output = capsys.readouterr().out
    assert "1 of 4 documents are ready" in output
    assert all(f"Save as: {n}.pdf" in output for n in ("blocked", "cut", "gone"))


def test_second_run_skips_valid_files_and_accepts_manual_ones(tool):
    tool.main()
    for name in ("blocked", "cut", "gone"):
        (tool.FOLDER / f"{name}.pdf").write_bytes(PDF)
    Site.hits.clear()
    assert tool.main() == 0 and Site.hits == []


def test_official_links_only():
    spec = importlib.util.spec_from_file_location("download_laws", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    official = (".gov.in/", "//indiacode.gov.in/", "//fssai.gov.in/", ".nic.in/", "www.wipo.int/", "www.cbd.int/")
    assert all(url.startswith("https://") and any(o in url for o in official) for _, _, url in module.DOCUMENTS)
    assert len({name for name, _, _ in module.DOCUMENTS}) == len(module.DOCUMENTS)
