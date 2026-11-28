#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ECOSYSTEM-SPEC v1.0 对齐测试：bootstrap.json、services.json、双包筛选与增量补丁保护。"""
import json
import os
import shutil
import zipfile

from core.datahub import get_datahub_status
from core.downloader import pick_release_assets
from core.installer import apply_patch_zip
from core.paths import get_data_root, get_user_dir
from core.services import read_services, register_service, unregister_service


def test_starrail_hub_home_and_services_json(tmp_path, monkeypatch):
    data_root = tmp_path / "StarRailHubData"
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(data_root))
    assert os.path.normcase(get_data_root()) == os.path.normcase(str(data_root))

    # 验证 user/inventory.json 新 schema（rev + 结构化 stamina）
    user_dir = get_user_dir()
    inv_file = os.path.join(user_dir, "inventory.json")
    with open(inv_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "schema": "starrail-inventory-v1",
                "rev": 7,
                "source": "calc",
                "items": {"110111": 45},
                "stamina": {"current": 180, "max": 240, "reserve": 1200},
            },
            f,
        )
    dh = get_datahub_status(app_dir=str(tmp_path / "tb"))
    assert dh["inventory"]["exists"] is True
    assert dh["inventory"]["rev"] == 7
    assert "180/240" in dh["inventory"]["staminaText"]
    assert "1200" in dh["inventory"]["staminaText"]

    # 验证 services.json 注册与注销
    register_service("toolbox", "http://127.0.0.1:8730", version="0.1.0")
    svcs = read_services()
    assert svcs["toolbox"]["url"] == "http://127.0.0.1:8730"
    unregister_service("toolbox")
    assert "toolbox" not in read_services()


def test_dual_package_selection_and_patch_preserves_user_data(tmp_path, monkeypatch):
    monkeypatch.delenv("STARRAIL_MODULES_DIR", raising=False)
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path / "HubData"))

    rel = {
        "tag_name": "v1.4.0",
        "assets": [
            {"name": "StarRail-Calc-1.4.0-release.zip", "browser_download_url": "https://example/rel.zip", "size": 50000},
            {"name": "StarRail-Calc-1.4.0-app-patch.zip", "browser_download_url": "https://example/patch.zip", "size": 2000},
        ],
    }
    first = pick_release_assets(rel, asset_pattern="StarRail-Calc-*-release.zip", patch_pattern="StarRail-Calc-*-app-patch.zip", prefer_patch=False)
    assert first["isPatch"] is False and first["name"].endswith("-release.zip")

    upgrade = pick_release_assets(rel, asset_pattern="StarRail-Calc-*-release.zip", patch_pattern="StarRail-Calc-*-app-patch.zip", prefer_patch=True)
    assert upgrade["isPatch"] is True and upgrade["name"].endswith("-app-patch.zip")

    # 准备已安装目录 + 用户数据，验证增量补丁不覆盖 data/ 且保留已有 EXE
    hub = tmp_path / "StarRailHub"
    tb = hub / "StarRail-Toolbox"
    (tb / "config").mkdir(parents=True)
    src_reg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "registry.json")
    shutil.copyfile(src_reg, tb / "config" / "registry.json")

    calc = hub / "StarRail-Calc"
    (calc / "data").mkdir(parents=True)
    (calc / "StarRail-Calc.exe").write_bytes(b"KEEP-EXE")
    (calc / "data" / "inventory.json").write_text('{"keep":true}', encoding="utf-8")
    (calc / "module.json").write_text(json.dumps({"id": "calc", "version": "1.3.0"}), encoding="utf-8")

    pzip = tmp_path / "patch.zip"
    with zipfile.ZipFile(pzip, "w") as zf:
        zf.writestr("module.json", json.dumps({"id": "calc", "version": "1.4.0"}))
        zf.writestr("calc.js", "// updated")
        zf.writestr("data/inventory.json", '{"overwrite":true}')

    res = apply_patch_zip("calc", str(pzip), app_dir=str(tb))
    assert res["ok"] is True and res["patchApplied"] is True
    assert (calc / "StarRail-Calc.exe").read_bytes() == b"KEEP-EXE"
    assert (calc / "calc.js").read_text(encoding="utf-8") == "// updated"
    assert (calc / "data" / "inventory.json").read_text(encoding="utf-8") == '{"keep":true}'
