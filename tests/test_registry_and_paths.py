#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路径解析、平级模块探测、版本号比较与共享底库测试。"""
import json
import os
import shutil

from core.datahub import get_datahub_status
from core.registry import is_newer_version, list_modules, locate_installed


def _setup_sandbox(tmp_path):
    hub = tmp_path / "StarRailHub"
    tb = hub / "StarRail-Toolbox"
    (tb / "config").mkdir(parents=True)
    # 拷贝项目内置 registry.json
    src_reg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "registry.json")
    shutil.copyfile(src_reg, tb / "config" / "registry.json")
    return hub, tb


def test_semver_compare():
    assert is_newer_version("1.2.0", "1.1.9")
    assert is_newer_version("v1.2.0", "1.2.0-beta.1")
    assert not is_newer_version("1.2.0", "1.2.0")
    assert not is_newer_version("1.1.0", "1.2.0")


def test_sibling_and_alias_detection(tmp_path, monkeypatch):
    monkeypatch.delenv("STARRAIL_MODULES_DIR", raising=False)
    monkeypatch.delenv("STARRAIL_DATA_DIR", raising=False)
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path / "isolated_hub"))
    hub, tb = _setup_sandbox(tmp_path)

    # 1. 创建带空格别名的 MagicData（含 .git 与 web/data.json）
    md = hub / "StarRail MagicData"
    (md / ".git").mkdir(parents=True)
    (md / "web").mkdir(parents=True)
    (md / "web" / "data.json").write_text(json.dumps({"characters": [1, 2], "lightCones": [1]}), encoding="utf-8")
    (md / "VERSION").write_text("2.3.1\n", encoding="utf-8")

    # 2. 创建标准 module.json 的 StarRail-Calc
    calc = hub / "StarRail-Calc"
    calc.mkdir(parents=True)
    (calc / "module.json").write_text(
        json.dumps({"id": "calc", "name": "养成计算器", "version": "1.2.0", "requires": ["core-data"]}),
        encoding="utf-8",
    )

    d, mf, kind = locate_installed("magicdata", app_dir=str(tb))
    assert d is not None and kind == "sibling"
    assert mf["version"] == "2.3.1"

    mods = {m["id"]: m for m in list_modules(app_dir=str(tb))}
    assert mods["magicdata"]["installed"] is True
    assert mods["magicdata"]["devMode"] is True
    assert mods["calc"]["installed"] is True
    assert mods["calc"]["devMode"] is False
    assert mods["calc"]["dependenciesReady"] is True

    dh = get_datahub_status(app_dir=str(tb))
    assert dh["ready"] is True
    assert dh["stats"]["characters"] == 2
    assert dh["stats"]["lightCones"] == 1
