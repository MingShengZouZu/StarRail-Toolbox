#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""共享底库与背包/开拓力（inventory.json）状态诊断模块（对齐 ECOSYSTEM-SPEC v1.0）。"""
import json
import os
import time

from core.paths import (
    find_core_data_dir,
    find_inventory_path,
    get_app_dir,
    get_bootstrap_path,
    get_data_root_info,
    get_hub_parent_dir,
)


_DATA_STATS_CACHE: dict = {"key": None, "stats": None}


def _read_data_json_stats(data_json: str) -> dict:
    """按 (路径, mtime_ns, size) 缓存 data.json 统计，避免重复解析大 JSON。"""
    default_stats = {
        "characters": 0,
        "lightCones": 0,
        "relics": 0,
        "items": 0,
        "updatedAt": "",
    }
    if not data_json or not os.path.isfile(data_json):
        return default_stats
    try:
        st = os.stat(data_json)
        cache_key = (os.path.abspath(data_json), st.st_mtime_ns, st.st_size)
        if _DATA_STATS_CACHE["key"] == cache_key and isinstance(_DATA_STATS_CACHE["stats"], dict):
            return dict(_DATA_STATS_CACHE["stats"])
    except OSError:
        cache_key = None

    stats = dict(default_stats)
    try:
        with open(data_json, encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            stats["characters"] = len(raw.get("characters") or raw.get("chars") or [])
            stats["lightCones"] = len(raw.get("lightCones") or raw.get("lcs") or [])
            stats["relics"] = len(raw.get("relics") or [])
            stats["items"] = len(raw.get("items") or raw.get("materials") or [])
            stats["updatedAt"] = str(raw.get("updatedAt") or raw.get("version") or "")
    except Exception:
        pass
    if not stats["updatedAt"]:
        try:
            stats["updatedAt"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(data_json)))
        except OSError:
            pass
    if cache_key is not None:
        _DATA_STATS_CACHE["key"] = cache_key
        _DATA_STATS_CACHE["stats"] = dict(stats)
    return stats


def get_datahub_status(app_dir: str | None = None) -> dict:
    """汇总当前生效的 <dataRoot>、共享数据底库规模以及 inventory.json 联动状态。"""
    root = os.path.abspath(app_dir or get_app_dir())
    dr_info = get_data_root_info()
    source_kind, data_dir = find_core_data_dir(root)
    ready = bool(data_dir)

    data_json = os.path.join(data_dir, "data.json") if data_dir else ""
    stats = _read_data_json_stats(data_json)

    inv_path = find_inventory_path(root)
    inv_exists = os.path.isfile(inv_path)
    inv_info = {
        "path": inv_path,
        "exists": inv_exists,
        "rev": 0,
        "source": "",
        "itemCount": 0,
        "stamina": None,
        "staminaText": "—",
        "updatedAt": "",
    }
    if inv_exists:
        try:
            with open(inv_path, encoding="utf-8") as f:
                inv = json.load(f)
            if isinstance(inv, dict):
                items = inv.get("items") if isinstance(inv.get("items"), dict) else {}
                inv_info["itemCount"] = len(items)
                inv_info["rev"] = int(inv.get("rev") or 0)
                inv_info["source"] = str(inv.get("source") or "")
                stam = inv.get("stamina")
                if isinstance(stam, dict):
                    cur = stam.get("current", 0)
                    mx = stam.get("max", 240)
                    resv = stam.get("reserve")
                    inv_info["stamina"] = stam
                    inv_info["staminaText"] = f"{cur}/{mx}" + (f"（后备 {resv}）" if resv is not None else "")
                elif stam is not None:
                    inv_info["stamina"] = stam
                    inv_info["staminaText"] = str(stam)
                elif "trailblazePower" in inv:
                    inv_info["stamina"] = inv.get("trailblazePower")
                    inv_info["staminaText"] = str(inv.get("trailblazePower"))
                inv_info["updatedAt"] = str(inv.get("updatedAt") or "")
        except Exception:
            pass
        if not inv_info["updatedAt"]:
            try:
                inv_info["updatedAt"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(inv_path)))
            except OSError:
                pass

    return {
        "ready": ready,
        "sourceKind": source_kind,
        "dataDir": data_dir,
        "dataRoot": dr_info["dataRoot"],
        "dataRootSource": dr_info["source"],
        "bootstrapConfigured": dr_info["bootstrapConfigured"],
        "bootstrapPath": get_bootstrap_path(),
        "hubParentDir": get_hub_parent_dir(root),
        "envDataDir": (os.environ.get("STARRAIL_DATA_DIR") or "").strip(),
        "stats": stats,
        "inventory": inv_info,
    }
