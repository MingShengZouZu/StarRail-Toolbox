#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载器 Range 断点续传、失败切源与 SHA256 校验测试。"""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from core.downloader import compute_sha256, download_with_resume


def _start_mock_server(payload: bytes):
    class MockHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path == "/fail":
                self.send_response(502)
                self.end_headers()
                return
            if self.path == "/corrupt":
                bad = b"corrupted-data"
                self.send_response(200)
                self.send_header("Content-Length", str(len(bad)))
                self.end_headers()
                self.wfile.write(bad)
                return

            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                start = int(rng.split("=", 1)[1].split("-", 1)[0])
                chunk = payload[start:]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
                return

            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def test_resume_failover_and_sha256(tmp_path):
    payload = b"StarRail-Toolbox-Payload-" * 2048
    expected_sha = hashlib.sha256(payload).hexdigest()
    srv, port = _start_mock_server(payload)
    try:
        dest = tmp_path / "mod.zip"
        part = tmp_path / "mod.zip.part"
        # 预先写入一半数据，验证 Range 断点续传
        part.write_bytes(payload[: len(payload) // 2])

        cands = [
            {"id": "bad1", "name": "故障源", "url": f"http://127.0.0.1:{port}/fail"},
            {"id": "good", "name": "正常源", "url": f"http://127.0.0.1:{port}/ok"},
        ]
        res = download_with_resume(
            candidates=cands,
            dest_path=str(dest),
            expected_size=len(payload),
            expected_sha256=expected_sha,
        )
        assert dest.is_file()
        assert not part.exists()
        assert res["mirror"] == "正常源"
        assert compute_sha256(str(dest)) == expected_sha

        # 验证 SHA256 损坏源自动切源恢复
        dest2 = tmp_path / "mod2.zip"
        cands2 = [
            {"id": "corrupt", "name": "损坏源", "url": f"http://127.0.0.1:{port}/corrupt"},
            {"id": "good", "name": "正常源", "url": f"http://127.0.0.1:{port}/ok"},
        ]
        res2 = download_with_resume(
            candidates=cands2,
            dest_path=str(dest2),
            expected_sha256=expected_sha,
        )
        assert res2["mirror"] == "正常源"
        assert compute_sha256(str(dest2)) == expected_sha
    finally:
        srv.shutdown()
        srv.server_close()
