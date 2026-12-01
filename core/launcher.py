#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一启动器与跨进程在线状态探测模块（/api/status 探活 + /api/push 窗口前置）。"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import ctypes
import glob
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

from core.paths import find_core_data_dir, get_app_dir
from core.registry import is_valid_id, locate_installed, read_registry
from core.services import get_listening_tcp_ports, is_pid_alive, local_urlopen, read_services


def _find_pythonw() -> str:
    if os.name == "nt":
        for name in ("pythonw", "python"):
            p = shutil.which(name)
            if p:
                return p
        local_app = os.environ.get("LOCALAPPDATA") or ""
        if local_app:
            for pat in ("Python3*\\pythonw.exe", "Python3*\\python.exe"):
                hits = sorted(glob.glob(os.path.join(local_app, "Programs", "Python", pat)), reverse=True)
                if hits:
                    return hits[0]
    return shutil.which("python3") or shutil.which("python") or sys.executable


def probe_module_running(
    port: int,
    expected_server: str = "",
    timeout: float = 0.45,
    mod_id: str = "",
    listening_ports: set[int] | None = None,
    _use_tcp_filter: bool = True,
) -> dict:
    """探测单个独立模块是否已在本地运行（优先查 <dataRoot>/services.json，再结合监听端口表回退探测）。"""
    if mod_id:
        svc = read_services().get(mod_id)
        if isinstance(svc, dict):
            pid = int(svc.get("pid") or 0)
            url = str(svc.get("url") or "").rstrip("/")
            if url and (not pid or is_pid_alive(pid)):
                try:
                    with local_urlopen(f"{url}/api/status", timeout=timeout) as resp:
                        if resp.status == 200:
                            info = json.loads(resp.read().decode("utf-8"))
                            parsed = urllib.parse.urlsplit(url)
                            return {"running": True, "port": int(parsed.port or port or 0), "url": url, "info": info}
                except Exception:
                    pass

    if not port or port <= 0:
        return {"running": False, "port": 0}

    if listening_ports is None and _use_tcp_filter:
        listening_ports = get_listening_tcp_ports()

    for p in range(port, port + 3):
        if listening_ports is not None and p not in listening_ports:
            continue
        try:
            with local_urlopen(f"http://127.0.0.1:{p}/api/status", timeout=timeout) as resp:
                if resp.status != 200:
                    continue
                info = json.loads(resp.read().decode("utf-8"))
            srv = str(info.get("server") or "")
            if expected_server and srv and expected_server not in srv:
                continue
            return {"running": True, "port": p, "info": info}
        except Exception:
            continue
    return {"running": False, "port": 0}


def probe_all_running(app_dir: str | None = None) -> dict[str, dict]:
    """并发探测注册表中所有带端口的模块运行状态。"""
    root = os.path.abspath(app_dir or get_app_dir())
    reg = read_registry(root)
    targets = []
    for item in reg:
        port = int(item.get("port") or 0)
        if port > 0:
            targets.append((item["id"], port, str(item.get("serverName") or "")))
    out: dict[str, dict] = {}
    if not targets:
        return out
    # 一次性快照本机监听端口表（Windows 下 <1ms），跳过所有未监听端口避免 SYN 超时
    listening_ports = get_listening_tcp_ports()
    with ThreadPoolExecutor(max_workers=min(6, len(targets))) as pool:
        futs = {
            pool.submit(probe_module_running, port, srv, 0.45, mid, listening_ports, False): mid
            for mid, port, srv in targets
        }
        for fut in as_completed(futs):
            mid = futs[fut]
            try:
                out[mid] = fut.result()
            except Exception:
                out[mid] = {"running": False, "port": 0}
    return out


def launch_module(mod_id: str, payload: dict | None = None, app_dir: str | None = None) -> dict:
    """启动独立模块；若已在线则优先通过 /api/push 或 /api/focus 前置窗口。"""
    if not is_valid_id(mod_id):
        raise ValueError(f"非法模块 ID：{mod_id}")
    root = os.path.abspath(app_dir or get_app_dir())
    reg_item = next((m for m in read_registry(root) if m["id"] == mod_id), {})
    mod_dir, mf, _ = locate_installed(mod_id, reg_item, root)
    if not mod_dir or mf is None:
        raise FileNotFoundError(f"模块 {mod_id} 尚未安装")

    base_port = int(mf.get("port") or reg_item.get("port") or 0)
    expected_server = str(reg_item.get("serverName") or mf.get("launcher") or "")

    # 1. 若进程已在运行，尝试前置窗口
    if base_port > 0:
        status = probe_module_running(base_port, expected_server)
        if status.get("running"):
            p = status["port"]
            body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
            for endpoint in ("/api/push", "/api/focus"):
                try:
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{p}{endpoint}",
                        data=body,
                        method="POST",
                        headers={
                            "Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{p}",
                            "X-SR-Request": "1",
                        },
                    )
                    with local_urlopen(req, timeout=1.2) as r:
                        if r.status == 200:
                            return {"ok": True, "id": mod_id, "mode": "focused", "port": p}
                except Exception:
                    continue
            return {"ok": True, "id": mod_id, "mode": "already-running", "port": p}

    # 2. 按顺序寻找启动入口：EXE -> exeAliases -> launcher Python 脚本
    exe_names = []
    for cand_name in [mf.get("exe"), reg_item.get("defaultExe"), *(reg_item.get("exeAliases") or [])]:
        if isinstance(cand_name, str) and cand_name.strip() and cand_name.strip() not in exe_names:
            exe_names.append(cand_name.strip())

    cmd = None
    is_bat = False
    for name in exe_names:
        cand = os.path.join(mod_dir, name)
        if os.path.isfile(cand):
            if cand.lower().endswith(".bat"):
                cmd = ["cmd.exe", "/c", cand]
                is_bat = True
            else:
                cmd = [cand]
            break

    if cmd is None:
        launcher_name = str(mf.get("launcher") or reg_item.get("defaultLauncher") or "").strip()
        if launcher_name:
            script_path = os.path.join(mod_dir, launcher_name)
            if os.path.isfile(script_path):
                py = sys.executable if (not getattr(sys, "frozen", False)) else _find_pythonw()
                if os.name == "nt" and py.lower().endswith("python.exe") and reg_item.get("type") != "cli-tool":
                    pyw = py[:-10] + "pythonw.exe"
                    if os.path.isfile(pyw):
                        py = pyw
                cmd = [py, script_path]

    if not cmd:
        raise FileNotFoundError(f"模块 {mod_id} 缺少可执行入口或启动脚本")

    env = os.environ.copy()
    _, core_data_dir = find_core_data_dir(root)
    if core_data_dir and not env.get("STARRAIL_DATA_DIR"):
        env["STARRAIL_DATA_DIR"] = core_data_dir

    kw: dict = {"cwd": mod_dir, "env": env}
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if is_bat or reg_item.get("type") == "cli-tool":
            flags |= getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        kw["creationflags"] = flags

    try:
        subprocess.Popen(cmd, **kw)
    except OSError as e:
        # Windows 下非管理员进程启动带 --uac-admin manifest 的 EXE 会触发 WinError 740
        if os.name == "nt" and getattr(e, "winerror", None) == 740:
            params = subprocess.list2cmdline(cmd[1:]) if len(cmd) > 1 else ""
            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", cmd[0], params, mod_dir, 1)
            if int(ret) <= 32:
                raise PermissionError(f"提权启动失败（ShellExecuteW 返回码 {ret}），请在 UAC 弹窗中允许运行")
            return {"ok": True, "id": mod_id, "mode": "launched-elevated"}
        raise
    return {"ok": True, "id": mod_id, "mode": "launched"}
