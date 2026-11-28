#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行时服务发现表（<dataRoot>/services.json）读写与 PID 存活校验（遵循 ECOSYSTEM-SPEC v1.0）。"""
import ctypes
import json
import os

from core.paths import get_services_path


def is_pid_alive(pid: int) -> bool:
    """跨平台轻量检查 PID 是否仍在运行。"""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32
            h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                return False
            try:
                code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == STILL_ACTIVE
                return False
            finally:
                kernel32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def read_services() -> dict:
    p = get_services_path()
    if not os.path.isfile(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_services_atomic(data: dict):
    p = get_services_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def register_service(app_id: str, url: str, version: str = "", pid: int | None = None):
    """将当前服务原子注册到 <dataRoot>/services.json。"""
    data = read_services()
    data[app_id] = {
        "url": url,
        "pid": int(pid or os.getpid()),
        "version": str(version or ""),
    }
    try:
        _write_services_atomic(data)
    except OSError:
        pass


def unregister_service(app_id: str, pid: int | None = None):
    """退出时仅注销属于本 PID 的服务条目。"""
    data = read_services()
    entry = data.get(app_id)
    if not isinstance(entry, dict):
        return
    cur_pid = int(pid or os.getpid())
    if entry.get("pid") and int(entry["pid"]) != cur_pid:
        return
    data.pop(app_id, None)
    try:
        _write_services_atomic(data)
    except OSError:
        pass
