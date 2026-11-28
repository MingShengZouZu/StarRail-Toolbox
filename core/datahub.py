#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""共享底库与背包/开拓力（inventory.json）状态诊断模块。"""
import json
import os
import time

from core.paths import (
    find_core_data_dir,
    find_inventory_path,
    get_app_dir,
    get_hub_parent_dir,
    get_local_hub_dir,
)


def get_datahub_status(app_dir: str | None = None) -> dict:
    """汇总当前生效的共享数据底库、条目规模以及 inventory.json 联动状态。"""
    root = os.path.abspath(app_dir or get_app_dir())
    source_kind, data_dir = find_core_data_dir(root)
    ready = bool(data_dir)

    stats = {
        "characters": 0,
        "lightCones": 0,
        "relics": 0,
        "items": 0,
        "updatedAt": "",
    }
    data_json = os.path.join(data_dir, "data.json") if data_dir else ""
    if data_json and os.path.isfile(data_json):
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

    inv_path = find_inventory_path(root)
    inv_exists = os.path.isfile(inv_path)
    inv_info = {
        "path": inv_path,
        "exists": inv_exists,
        "itemCount": 0,
        "stamina": None,
        "updatedAt": "",
    }
    if inv_exists:
        try:
            with open(inv_path, encoding="utf-8") as f:
                inv = json.load(f)
            if isinstance(inv, dict):
                items = inv.get("items") if isinstance(inv.get("items"), dict) else {}
                inv_info["itemCount"] = len(items)
                if "stamina" in inv:
                    inv_info["stamina"] = inv.get("stamina")
                elif "trailblazePower" in inv:
                    inv_info["stamina"] = inv.get("trailblazePower")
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
        "hubParentDir": get_hub_parent_dir(root),
        "sharedRootDir": os.path.join(get_local_hub_dir(), "data"),
        "envDataDir": (os.environ.get("STARRAIL_DATA_DIR") or "").strip(),
        "stats": stats,
        "inventory": inv_info,
    }
