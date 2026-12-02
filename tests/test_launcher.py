#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""启动器 WinError 740 提权回退逻辑单元测试。"""
import json
import os
import shutil
import types

from core import launcher


def test_launch_elevated_fallback_on_winerror_740(tmp_path, monkeypatch):
    if os.name != "nt":
        return
    monkeypatch.delenv("STARRAIL_MODULES_DIR", raising=False)
    hub = tmp_path / "StarRailHub"
    tb = hub / "StarRail-Toolbox"
    (tb / "config").mkdir(parents=True)
    src_reg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "registry.json")
    shutil.copyfile(src_reg, tb / "config" / "registry.json")

    calc = hub / "StarRail-Calc"
    calc.mkdir(parents=True)
    (calc / "module.json").write_text(
        json.dumps({"id": "calc", "name": "养成计算器", "version": "1.2.1", "exe": "StarRail-Calc.exe", "port": 0}),
        encoding="utf-8",
    )
    (calc / "StarRail-Calc.exe").write_bytes(b"MZ")

    def fake_popen(*args, **kwargs):
        err = OSError(13, "请求的操作需要提升")
        err.winerror = 740
        raise err

    called = {}

    class FakeShell32:
        def ShellExecuteW(self, hwnd, op, file, params, directory, show):
            called.update({"op": op, "file": file, "directory": directory})
            return 42

    monkeypatch.setattr(launcher, "probe_module_running", lambda *a, **kw: {"running": False, "port": 0})
    monkeypatch.setattr(launcher.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(launcher.ctypes, "windll", types.SimpleNamespace(shell32=FakeShell32()), raising=False)

    res = launcher.launch_module("calc", app_dir=str(tb))
    assert res["ok"] is True
    assert res["mode"] == "launched-elevated"
    assert called["op"] == "runas"
    assert called["file"].endswith("StarRail-Calc.exe")


def test_probe_does_not_cross_wire_adjacent_module_ports(monkeypatch):
    """验证 runner 监听 8734 时，探测 calc(8732) / ocr(8733) 绝不会串台误认成 runner。"""
    class FakeResp:
        status = 200
        def __init__(self, payload: dict):
            self._raw = json.dumps(payload).encode("utf-8")
        def read(self):
            return self._raw
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def fake_urlopen(url, timeout=0.45):
        if ":8734/" in url:
            return FakeResp({"ok": True, "app": "runner", "name": "StarRailRunner", "version": "0.1.0"})
        raise OSError("connection refused")

    monkeypatch.setattr(launcher, "read_services", lambda: {})
    monkeypatch.setattr(launcher, "local_urlopen", fake_urlopen)

    # 8734 正在监听（runner）
    listening = {8734}
    assert launcher.probe_module_running(8732, "calc_app.py", mod_id="calc", listening_ports=listening)["running"] is False
    assert launcher.probe_module_running(8733, "ocr_app.py", mod_id="ocr", listening_ports=listening)["running"] is False
    r = launcher.probe_module_running(8734, "runner_app.py", mod_id="runner", listening_ports=listening)
    assert r["running"] is True and r["port"] == 8734

    # 即使同端口 8734 返回了 runner 的身份，探测 calc 时也必须拒绝误认
    assert launcher._matches_module_status({"app": "runner", "name": "StarRailRunner"}, mod_id="calc") is False

