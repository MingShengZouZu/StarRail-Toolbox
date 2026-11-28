#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原子安装器、路径穿越防护与 .git 开发态保护测试。"""
import json
import os
import shutil
import zipfile

import pytest

from core.installer import install_from_zip, uninstall_module


def _setup_sandbox(tmp_path):
    hub = tmp_path / "StarRailHub"
    tb = hub / "StarRail-Toolbox"
    (tb / "config").mkdir(parents=True)
    src_reg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "registry.json")
    shutil.copyfile(src_reg, tb / "config" / "registry.json")
    return hub, tb


def _make_calc_zip(zip_path, version="1.2.1", include_traversal=False):
    mf = {
        "id": "calc",
        "name": "养成计算器",
        "version": version,
        "type": "standalone-app",
        "launcher": "calc_app.py",
    }
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("StarRail-Calc/module.json", json.dumps(mf, ensure_ascii=False))
        zf.writestr("StarRail-Calc/calc_app.py", "print('ok')\n")
        if include_traversal:
            zf.writestr("StarRail-Calc/../../evil.txt", "blocked")


def test_atomic_install_and_uninstall(tmp_path, monkeypatch):
    monkeypatch.delenv("STARRAIL_MODULES_DIR", raising=False)
    hub, tb = _setup_sandbox(tmp_path)
    z = tmp_path / "calc.zip"
    _make_calc_zip(z, version="1.2.1", include_traversal=True)

    res = install_from_zip("calc", str(z), app_dir=str(tb))
    assert res["ok"] is True
    assert res["version"] == "1.2.1"

    target = hub / "StarRail-Calc"
    assert (target / "module.json").is_file()
    assert (target / "calc_app.py").is_file()
    # 路径穿越文件必须被丢弃
    assert not (hub / "evil.txt").exists()
    assert not (tmp_path / "evil.txt").exists()

    ures = uninstall_module("calc", app_dir=str(tb))
    assert ures["ok"] is True and ures["removed"] is True
    assert not target.exists()


def test_git_dev_protection_blocks_overwrite_and_uninstall(tmp_path, monkeypatch):
    monkeypatch.delenv("STARRAIL_MODULES_DIR", raising=False)
    hub, tb = _setup_sandbox(tmp_path)
    target = hub / "StarRail-Calc"
    (target / ".git").mkdir(parents=True)
    (target / "module.json").write_text(json.dumps({"id": "calc", "version": "1.0.0"}), encoding="utf-8")

    z = tmp_path / "calc.zip"
    _make_calc_zip(z, version="1.3.0")

    with pytest.raises(RuntimeError, match=r"\.git"):
        install_from_zip("calc", str(z), app_dir=str(tb))

    with pytest.raises(RuntimeError, match=r"\.git"):
        uninstall_module("calc", app_dir=str(tb))

    assert (target / ".git").is_dir()
