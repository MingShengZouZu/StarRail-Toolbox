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


def test_task_manager_progress_contract_v54():
    """验证 §5.4 统一进度状态机与 JSON 契约字段（含历史别名归一化）。"""
    from core.downloader import TaskManager

    tm = TaskManager()
    tid, _ = tm.create_task("core", "StarRailCore 共享底库", action="sync")
    t0 = tm.list_tasks()[0]
    assert t0["stage"] == "connecting"
    assert t0["done"] is False
    assert t0["error"] is None
    assert t0["percent"] == 0.0

    # 验证标准下载阶段与百分比自动计算
    tm.update(
        tid,
        stage="download",
        stageLabel="正在下载 icons-common.zip (2/2)",
        dlDone=4089446,
        dlTotal=6343884,
        speedBps=4404019,
        mirrorName="ghproxy.net",
    )
    t1 = tm.list_tasks()[0]
    assert t1["stage"] == "downloading"
    assert t1["stageLabel"] == "正在下载 icons-common.zip (2/2)"
    assert t1["downloadedBytes"] == 4089446
    assert t1["totalBytes"] == 6343884
    assert t1["speedBps"] == 4404019
    assert t1["mirror"] == "ghproxy.net"
    assert abs(t1["percent"] - 64.5) < 0.2
    assert t1["done"] is False

    # 验证校验与解压阶段映射
    tm.update(tid, stage="verify", stageLabel="正在校验 icons-common.zip (2/2)", speedBps=0)
    assert tm.list_tasks()[0]["stage"] == "verifying"
    tm.update(tid, stage="extract", stageLabel="正在解压 icons-common.zip (2/2)")
    assert tm.list_tasks()[0]["stage"] == "extracting"

    # 验证完成态
    tm.finish(tid, {"ok": True})
    t_done = tm.list_tasks()[0]
    assert t_done["stage"] == "done"
    assert t_done["percent"] == 100.0
    assert t_done["done"] is True
    assert t_done["error"] is None

    # 验证失败态
    tid2, _ = tm.create_task("calc", "StarRailCalc", action="install")
    tm.fail(tid2, "网络超时", cancelled=False)
    t_err = next(x for x in tm.list_tasks() if x["id"] == tid2)
    assert t_err["stage"] == "error"
    assert t_err["done"] is True
    assert t_err["error"] == "网络超时"
