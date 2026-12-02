#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试默认打开方式设置、模块真实图标发现与内嵌服务附着逻辑。"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading

import pytest

from core.launcher import EmbeddedManager
from core.registry import find_module_icon
from core.settings import load_settings, record_module_usage, save_settings


def test_settings_default_and_persistence(tmp_path, monkeypatch):
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path / "hub"))
    s0 = load_settings()
    assert s0["defaultOpenMode"] == "embedded"
    assert s0["pinnedModules"] == []
    assert s0["usageCounts"] == {}

    s1 = save_settings({"defaultOpenMode": "window", "pinnedModules": ["calc", "magicdata", "calc"]})
    assert s1["defaultOpenMode"] == "window"
    assert s1["pinnedModules"] == ["calc", "magicdata"]

    s2 = record_module_usage("calc")
    s2 = record_module_usage("calc")
    assert s2["usageCounts"]["calc"] == 2
    assert load_settings()["usageCounts"]["calc"] == 2

    with pytest.raises(ValueError):
        save_settings({"defaultOpenMode": "invalid"})


def test_find_module_icon_reads_real_file_and_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path / "hub"))
    tb_dir = tmp_path / "StarRail-Toolbox"
    tb_dir.mkdir()
    (tb_dir / "config").mkdir()
    (tb_dir / "config" / "registry.json").write_text(json.dumps({
        "schema": "starrail-toolbox-registry-v2",
        "modules": [
            {"id": "demo", "dirName": "StarRail-Demo", "name": "Demo", "type": "standalone-app", "port": 0},
        ],
    }), encoding="utf-8")

    # 未安装时返回 SVG 兜底
    ctype0, raw0 = find_module_icon("demo", app_dir=str(tb_dir))
    assert ctype0 == "image/svg+xml"
    assert b"<svg" in raw0

    # 安装后优先读取模块自身图标文件
    mod_dir = tmp_path / "StarRail-Demo"
    (mod_dir / "web" / "assets").mkdir(parents=True)
    (mod_dir / "module.json").write_text(json.dumps({"id": "demo", "name": "Demo", "version": "1.0.0"}), encoding="utf-8")
    (mod_dir / "web" / "assets" / "app.svg").write_text("<svg id='custom-demo'/>", encoding="utf-8")

    ctype1, raw1 = find_module_icon("demo", app_dir=str(tb_dir))
    assert ctype1 == "image/svg+xml"
    assert b"custom-demo" in raw1


def test_embedded_manager_attaches_live_module(tmp_path, monkeypatch):
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path / "hub"))

    class FakeHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_GET(self):
            if self.path == "/api/status":
                raw = json.dumps({"ok": True, "server": "demo_app.py"}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_response(404)
            self.end_headers()

    srv = HTTPServer(("127.0.0.1", 0), FakeHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    try:
        tb_dir = tmp_path / "StarRail-Toolbox"
        tb_dir.mkdir()
        (tb_dir / "config").mkdir()
        (tb_dir / "config" / "registry.json").write_text(json.dumps({
            "schema": "starrail-toolbox-registry-v2",
            "modules": [
                {"id": "demo", "dirName": "StarRail-Demo", "name": "Demo", "type": "standalone-app", "port": port, "serverName": "demo_app.py"},
            ],
        }), encoding="utf-8")
        mod_dir = tmp_path / "StarRail-Demo"
        mod_dir.mkdir()
        (mod_dir / "module.json").write_text(json.dumps({"id": "demo", "name": "Demo", "version": "1.0.0", "port": port}), encoding="utf-8")

        mgr = EmbeddedManager()
        res = mgr.open_embedded("demo", app_dir=str(tb_dir))
        assert res["ok"] is True
        assert res["attached"] is True
        assert res["url"] == f"http://127.0.0.1:{port}/?embedded=1"
        assert "demo" in mgr.list_embedded()

        c = mgr.close_embedded("demo")
        assert c["ok"] is True
        assert c["stoppedProcess"] is False
        assert "demo" not in mgr.list_embedded()
    finally:
        srv.shutdown()
        srv.server_close()


def test_embedded_manager_shutdown_reaps_managed_process_and_cleans_services(tmp_path, monkeypatch):
    """验证 §5.3：关闭页签与 shutdown_all() 可靠回收 --no-gui 托管子进程并清理残留 services.json。"""
    import subprocess
    import sys
    from core.services import read_services, register_service

    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path / "hub"))

    # 拉起一个长驻子进程模拟托管的 --no-gui 模块服务
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        register_service("demo", "http://127.0.0.1:8799", version="1.0.0", pid=proc.pid)
        assert "demo" in read_services()

        mgr = EmbeddedManager()
        mgr._managed["demo"] = {"proc": proc, "port": 8799, "url": "http://127.0.0.1:8799/?embedded=1"}

        mgr.shutdown_all()
        assert proc.poll() is not None, "托管子进程应当已被可靠终止"
        assert "demo" not in mgr.list_embedded()
        assert "demo" not in read_services(), "残留的 services.json 条目应当被宿主兜底清理"

        # 幂等性校验：重复调用 shutdown_all 不抛错
        mgr.shutdown_all()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
