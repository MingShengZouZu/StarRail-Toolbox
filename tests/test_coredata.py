#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRailCore 三层分包增量合并、注册表 v2.3 与 inventory stamina 300 单元测试。"""
import json
import os
import zipfile

from core.coredata import (
    compute_required_packs,
    inspect_local_packs,
    is_pack_disk_ready,
    merge_local_manifest,
    plan_pack_sync,
)
from core.datahub import get_datahub_status
from core.registry import read_core_data_config, read_registry


def test_registry_v23_contract_alignment():
    reg = read_registry()
    by_id = {m["id"]: m for m in reg}

    assert "magicdata" in by_id
    assert "calc" in by_id
    assert "ocr" in by_id
    assert "runner" in by_id
    assert "datahub" not in by_id

    # 无连字符 PascalCase + 历史别名兼容
    assert by_id["magicdata"]["dirName"] == "StarRailMagicData"
    assert "StarRail-MagicData" in by_id["magicdata"]["aliases"]
    assert by_id["calc"]["dirName"] == "StarRailCalc"
    assert "StarRail-Calc" in by_id["calc"]["aliases"]
    assert by_id["ocr"]["dirName"] == "StarRailOCR"
    assert by_id["runner"]["dirName"] == "StarRailRunner"
    assert by_id["runner"]["port"] == 8734

    # 依赖分包声明对齐 §6.2
    assert by_id["magicdata"]["requires"] == ["core-meta", "icons-common", "art-hd"]
    assert by_id["calc"]["requires"] == ["core-meta", "icons-common"]
    assert by_id["ocr"]["requires"] == []
    assert "core-meta" in by_id["ocr"]["optional"]
    assert by_id["runner"]["requires"] == ["core-meta", "icons-common"]

    cd = read_core_data_config()
    assert cd["repo"] == "MingShengZouZu/StarRailCore"
    assert cd["manifestAsset"] == "manifest.json"


def test_partial_pack_manifest_merge_prevents_skipping_art_hd(tmp_path):
    """验证 §3.3 第 6 步：先装 Calc（只装 core-meta + icons-common），再装 MagicData 时不得误判 art-hd 已安装。"""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "data.json").write_text('{"characters":[]}', encoding="utf-8")
    icon_dir = data_dir / "assets" / "icon" / "item"
    icon_dir.mkdir(parents=True)
    (icon_dir / "110111.png").write_bytes(b"png")

    remote_mf = {
        "schema": "starrail-core-v1",
        "version": "1.4.1",
        "gameVersion": "2026-12-02",
        "updatedAt": "2026-12-02T00:00:00Z",
        "packs": {
            "core-meta": {"version": "1.4.1", "asset": "core-meta.zip", "sha256": "aaa", "size": 100},
            "icons-common": {"version": "1.4.1", "asset": "icons-common.zip", "sha256": "bbb", "size": 200},
            "art-hd": {"version": "1.4.1", "asset": "art-hd.zip", "sha256": "ccc", "size": 300},
        },
    }

    # 第一步：只同步了 core-meta 与 icons-common
    merged = merge_local_manifest(str(data_dir), remote_mf, ["core-meta", "icons-common"])
    assert set(merged["packs"].keys()) == {"core-meta", "icons-common"}
    assert "art-hd" not in merged["packs"]

    # 第二步：后续安装 MagicData 需要三层全装 -> plan_pack_sync 必须检出 art-hd 缺失
    needed = plan_pack_sync(str(data_dir), remote_mf, ["core-meta", "icons-common", "art-hd"])
    assert [x["id"] for x in needed] == ["art-hd"]
    assert needed[0]["reason"] == "missing"


def test_empty_dir_detection_triggers_resync(tmp_path):
    """即使 manifest.json 记录了某分包，但磁盘目录被清空，仍必须触发重下（§3.3 第 3 步）。"""
    data_dir = tmp_path / "data"
    (data_dir / "assets" / "icon").mkdir(parents=True)
    (data_dir / "data.json").write_text('{"characters":[]}', encoding="utf-8")
    remote_mf = {
        "schema": "starrail-core-v1",
        "version": "1.4.1",
        "packs": {
            "core-meta": {"version": "1.4.1", "asset": "core-meta.zip", "sha256": "aaa", "size": 10},
            "icons-common": {"version": "1.4.1", "asset": "icons-common.zip", "sha256": "bbb", "size": 20},
        },
    }
    (data_dir / "manifest.json").write_text(json.dumps(remote_mf), encoding="utf-8")

    assert is_pack_disk_ready(str(data_dir), "core-meta") is True
    assert is_pack_disk_ready(str(data_dir), "icons-common") is False

    needed = plan_pack_sync(str(data_dir), remote_mf, ["core-meta", "icons-common"])
    assert [x["id"] for x in needed] == ["icons-common"]
    assert needed[0]["reason"] == "empty-dir"


def test_datahub_status_reads_v23_stamina_300_and_farm_plan(tmp_path, monkeypatch):
    monkeypatch.setenv("STARRAIL_HUB_HOME", str(tmp_path))
    monkeypatch.delenv("STARRAIL_DATA_DIR", raising=False)

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "data.json").write_text('{"characters":[{}],"lightCones":[],"relics":[],"items":[]}', encoding="utf-8")
    (tmp_path / "user").mkdir()
    (tmp_path / "user" / "inventory.json").write_text(
        json.dumps({
            "schema": "starrail-inventory-v1",
            "rev": 5,
            "source": "ocr",
            "items": {"110111": 45},
            "stamina": {"power": 180, "powerMax": 300, "reservedPower": 1200, "fuel": 12},
        }),
        encoding="utf-8",
    )
    (tmp_path / "user" / "farm_plan.json").write_text(
        json.dumps({"schema": "starrail-farm-plan-v1", "rev": 2, "rows": [{"runs": 10}]}),
        encoding="utf-8",
    )

    st = get_datahub_status()
    assert st["inventory"]["staminaText"] == "180/300（后备 1200 · 燃料 12）"
    assert st["farmPlan"]["exists"] is True
    assert st["farmPlan"]["rows"] == 1
    assert st["corePacks"]["packs"][0]["id"] == "core-meta"
    assert st["corePacks"]["packs"][0]["installed"] is True


def test_compute_required_packs_union():
    mods = [
        {"id": "ocr", "requires": []},
        {"id": "calc", "requires": ["core-meta", "icons-common"]},
    ]
    assert compute_required_packs(mods) == ["core-meta", "icons-common"]
    assert compute_required_packs([{"id": "ocr", "requires": []}]) == ["core-meta"]
