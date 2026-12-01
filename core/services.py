#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行时服务发现表（<dataRoot>/services.json）读写与 PID 存活校验（遵循 ECOSYSTEM-SPEC v1.0）。"""
import ctypes
import json
import os
import socket
import urllib.request

from core.paths import get_services_path

# 本地 127.0.0.1 请求专用 opener：绕过系统代理与 Windows 注册表代理查询
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def local_urlopen(url_or_req, timeout: float = 0.5):
    """发起直连本机的 HTTP 请求（不经由系统代理，避免代理软件干扰与注册表查询开销）。"""
    return _LOCAL_OPENER.open(url_or_req, timeout=timeout)


def get_listening_tcp_ports() -> set[int] | None:
    """在 Windows 下通过 iphlpapi.GetTcpTable 毫秒级获取所有 LISTEN 状态 IPv4 端口。

    返回 set[int] 表示成功获取；返回 None 表示当前平台或权限不支持，调用方应回退普通探测。
    """
    if os.name != "nt":
        return None
    try:
        iphlpapi = ctypes.windll.iphlpapi
        size = ctypes.c_ulong(0)
        ERROR_INSUFFICIENT_BUFFER = 122
        MIB_TCP_STATE_LISTEN = 2
        for _ in range(3):
            ret = iphlpapi.GetTcpTable(None, ctypes.byref(size), False)
            if ret not in (0, ERROR_INSUFFICIENT_BUFFER) or size.value <= 4:
                return None
            buf = (ctypes.c_ubyte * size.value)()
            ret = iphlpapi.GetTcpTable(ctypes.byref(buf), ctypes.byref(size), False)
            if ret == ERROR_INSUFFICIENT_BUFFER:
                continue
            if ret != 0:
                return None
            raw = bytes(buf)
            num = int.from_bytes(raw[0:4], "little")
            ports: set[int] = set()
            for i in range(num):
                off = 4 + i * 20
                if off + 20 > len(raw):
                    break
                state = int.from_bytes(raw[off:off + 4], "little")
                if state == MIB_TCP_STATE_LISTEN:
                    raw_port = int.from_bytes(raw[off + 8:off + 12], "little")
                    ports.add(socket.ntohs(raw_port & 0xFFFF))
            return ports
    except Exception:
        return None
    return None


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
