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
