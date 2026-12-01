#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工具箱用户偏好设置持久化模块（默认打开模式、常用模块固定与使用频次）。"""
import json
import os

from core.paths import get_toolbox_state_dir

DEFAULT_SETTINGS = {
    "defaultOpenMode": "embedded",  # "embedded" | "window"
    "sidebarCompact": False,        # 左侧导航栏是否折叠为纯图标精简模式
    "pinnedModules": [],            # 预留：用户固定模块
    "usageCounts": {},              # 预留：打开频次统计
}

VALID_OPEN_MODES = {"embedded", "window"}


def _settings_path() -> str:
    return os.path.join(get_toolbox_state_dir(), "settings.json")


def _write_settings(data: dict):
    path = _settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass


def load_settings() -> dict:
    out = {
        "defaultOpenMode": DEFAULT_SETTINGS["defaultOpenMode"],
        "sidebarCompact": bool(DEFAULT_SETTINGS["sidebarCompact"]),
        "pinnedModules": [],
        "usageCounts": {},
    }
    path = _settings_path()
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                mode = str(data.get("defaultOpenMode") or "").strip()
                if mode in VALID_OPEN_MODES:
                    out["defaultOpenMode"] = mode
                if isinstance(data.get("sidebarCompact"), bool):
                    out["sidebarCompact"] = data["sidebarCompact"]
                pinned = data.get("pinnedModules")
                if isinstance(pinned, list):
                    seen: list[str] = []
                    for x in pinned:
                        if isinstance(x, str) and x.strip() and x.strip() not in seen:
                            seen.append(x.strip())
                    out["pinnedModules"] = seen
                counts = data.get("usageCounts")
                if isinstance(counts, dict):
                    out["usageCounts"] = {
                        str(k): int(v)
                        for k, v in counts.items()
                        if isinstance(k, str) and isinstance(v, (int, float)) and int(v) > 0
                    }
        except Exception:
            pass
    return out


def save_settings(patch: dict) -> dict:
    cur = load_settings()
    if isinstance(patch, dict):
        if "defaultOpenMode" in patch:
            mode = str(patch.get("defaultOpenMode") or "").strip()
            if mode not in VALID_OPEN_MODES:
                raise ValueError(f"无效的打开模式：{mode}（仅支持 embedded / window）")
            cur["defaultOpenMode"] = mode
        if "sidebarCompact" in patch:
            cur["sidebarCompact"] = bool(patch.get("sidebarCompact"))
        if "pinnedModules" in patch:
            raw = patch.get("pinnedModules")
            if not isinstance(raw, list):
                raise ValueError("pinnedModules 必须为数组")
            seen: list[str] = []
            for x in raw:
                if isinstance(x, str) and x.strip() and x.strip() not in seen:
                    seen.append(x.strip())
            cur["pinnedModules"] = seen
    _write_settings(cur)
    return cur


def record_module_usage(mod_id: str) -> dict:
    """记录一次模块打开频次，供「常用模块」自动排序。"""
    cur = load_settings()
    mid = (mod_id or "").strip()
    if mid:
        counts = dict(cur.get("usageCounts") or {})
        counts[mid] = int(counts.get(mid) or 0) + 1
        cur["usageCounts"] = counts
        _write_settings(cur)
    return cur
