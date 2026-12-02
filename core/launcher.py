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
import threading
import time
import urllib.parse
import urllib.request

from core.paths import find_core_data_dir, get_app_dir
from core.registry import is_valid_id, locate_installed, read_registry
from core.services import (
    get_listening_tcp_ports,
    is_pid_alive,
    local_urlopen,
    read_services,
    unregister_service,
)


def _terminate_process_tree(proc: subprocess.Popen, timeout: float = 1.8) -> bool:
    """优雅终止托管子进程；超时后在 Windows 上使用 taskkill /T /F 清理整棵进程树，防止孤儿进程残留。"""
    if proc is None:
        return False
    if proc.poll() is not None:
        return True
    try:
        proc.terminate()
        try:
            proc.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            pass
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception:
                pass
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass
        return True
    except Exception:
        return False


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


def _matches_module_status(info: dict, mod_id: str = "", expected_server: str = "") -> bool:
    """严格校验 /api/status 响应归属，防止相邻端口（8731~8734）串台误认其他模块。"""
    if not isinstance(info, dict):
        return False
    # 1. 若响应声明了 app / id / moduleId，必须与 mod_id 一致
    resp_app = str(info.get("app") or info.get("id") or info.get("moduleId") or "").strip().lower()
    if mod_id and resp_app and resp_app != mod_id.strip().lower():
        return False
    # 2. 若响应声明了 server，且调用方指定了 expected_server，必须匹配
    srv = str(info.get("server") or "").strip().lower()
    exp = (expected_server or "").strip().lower()
    if exp and srv and exp not in srv:
        return False
    # 3. 若响应的 name 明确指向其他生态模块（例如 StarRailRunner），也拒绝误认
    resp_name = str(info.get("name") or "").strip().lower()
    if mod_id and resp_name:
        other_ids = {"magicdata", "calc", "ocr", "runner", "toolbox"} - {mod_id.strip().lower()}
        norm_name = resp_name.replace("-", "").replace(" ", "")
        for oid in other_ids:
            if f"starrail{oid}" in norm_name:
                return False
    return True


def probe_module_running(
    port: int,
    expected_server: str = "",
    timeout: float = 0.45,
    mod_id: str = "",
    listening_ports: set[int] | None = None,
    _use_tcp_filter: bool = True,
) -> dict:
    """探测单个独立模块是否已在本地运行（优先查 <dataRoot>/services.json，再精确探测自身默认端口）。"""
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
                            if _matches_module_status(info, mod_id=mod_id, expected_server=expected_server):
                                parsed = urllib.parse.urlsplit(url)
                                return {"running": True, "port": int(parsed.port or port or 0), "url": url, "info": info}
                except Exception:
                    pass

    if not port or port <= 0:
        return {"running": False, "port": 0}

    if listening_ports is None and _use_tcp_filter:
        listening_ports = get_listening_tcp_ports()

    # 生态端口为连续分配（8731~8734），仅探测本模块专属默认端口，严禁跨端口扫描撞上相邻模块
    if listening_ports is not None and port not in listening_ports:
        return {"running": False, "port": 0}
    try:
        with local_urlopen(f"http://127.0.0.1:{port}/api/status", timeout=timeout) as resp:
            if resp.status == 200:
                info = json.loads(resp.read().decode("utf-8"))
                if _matches_module_status(info, mod_id=mod_id, expected_server=expected_server):
                    return {"running": True, "port": port, "info": info}
    except Exception:
        pass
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


class EmbeddedManager:
    """管理工具箱内嵌显示的无窗口（--no-gui）模块后台服务生命周期。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._managed: dict[str, dict] = {}  # mod_id -> {"proc": Popen | None, "port": int, "url": str}

    def list_embedded(self) -> list[str]:
        with self._lock:
            alive: list[str] = []
            dead: list[str] = []
            for mid, info in self._managed.items():
                proc = info.get("proc")
                if proc is not None and proc.poll() is not None:
                    dead.append(mid)
                else:
                    alive.append(mid)
            for mid in dead:
                self._managed.pop(mid, None)
            return alive

    def _build_headless_cmd(self, mod_dir: str, mf: dict, reg_item: dict) -> list[str]:
        """构造无窗口服务启动命令（优先 Python 脚本 --no-gui，其次 EXE --no-gui）。"""
        launcher_name = str(mf.get("launcher") or reg_item.get("defaultLauncher") or "").strip()
        if launcher_name:
            script_path = os.path.join(mod_dir, launcher_name)
            if os.path.isfile(script_path):
                py = sys.executable if (not getattr(sys, "frozen", False)) else _find_pythonw()
                if os.name == "nt" and py.lower().endswith("python.exe"):
                    pyw = py[:-10] + "pythonw.exe"
                    if os.path.isfile(pyw):
                        py = pyw
                return [py, script_path, "--no-gui"]

        exe_names = []
        for cand_name in [mf.get("exe"), reg_item.get("defaultExe"), *(reg_item.get("exeAliases") or [])]:
            if isinstance(cand_name, str) and cand_name.strip() and cand_name.strip() not in exe_names:
                exe_names.append(cand_name.strip())
        for name in exe_names:
            cand = os.path.join(mod_dir, name)
            if os.path.isfile(cand) and not cand.lower().endswith(".bat"):
                return [cand, "--no-gui"]
        raise FileNotFoundError("该模块未找到支持无窗口模式的启动入口")

    def open_embedded(self, mod_id: str, app_dir: str | None = None, wait_timeout: float = 8.0) -> dict:
        """以内嵌模式启动或附着模块，返回可直接加载进 iframe 的本地 URL。"""
        if not is_valid_id(mod_id):
            raise ValueError(f"非法模块 ID：{mod_id}")
        root = os.path.abspath(app_dir or get_app_dir())
        reg_item = next((m for m in read_registry(root) if m["id"] == mod_id), {})
        mod_dir, mf, _ = locate_installed(mod_id, reg_item, root)
        if not mod_dir or mf is None:
            raise FileNotFoundError(f"模块 {mod_id} 尚未安装")

        base_port = int(mf.get("port") or reg_item.get("port") or 0)
        if base_port <= 0:
            raise ValueError(f"模块 {mod_id} 不支持内嵌显示（无本地 Web 服务端口）")
        expected_server = str(reg_item.get("serverName") or mf.get("launcher") or "")

        # 1. 若已在运行，直接附着复用
        status = probe_module_running(base_port, expected_server, mod_id=mod_id)
        if status.get("running") and status.get("port"):
            port = int(status["port"])
            url = f"http://127.0.0.1:{port}/?embedded=1"
            with self._lock:
                if mod_id not in self._managed:
                    self._managed[mod_id] = {"proc": None, "port": port, "url": url}
                else:
                    self._managed[mod_id]["port"] = port
                    self._managed[mod_id]["url"] = url
            return {"ok": True, "id": mod_id, "mode": "embedded", "port": port, "url": url, "attached": True}

        # 2. 启动 --no-gui 无窗口后台服务
        cmd = self._build_headless_cmd(mod_dir, mf, reg_item)
        env = os.environ.copy()
        _, core_data_dir = find_core_data_dir(root)
        if core_data_dir and not env.get("STARRAIL_DATA_DIR"):
            env["STARRAIL_DATA_DIR"] = core_data_dir

        kw: dict = {
            "cwd": mod_dir,
            "env": env,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            kw["creationflags"] = (
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )

        proc = subprocess.Popen(cmd, **kw)

        # 3. 轮询等待本地 HTTP 服务就绪
        deadline = time.monotonic() + wait_timeout
        ready_port = 0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"模块 {mod_id} 后台服务提前退出（退出码 {proc.returncode}）")
            st = probe_module_running(base_port, expected_server, timeout=0.25, mod_id=mod_id)
            if st.get("running") and st.get("port"):
                ready_port = int(st["port"])
                break
            time.sleep(0.08)

        if not ready_port:
            _terminate_process_tree(proc, timeout=1.2)
            raise TimeoutError(f"等待模块 {mod_id} 本地服务就绪超时")

        url = f"http://127.0.0.1:{ready_port}/?embedded=1"
        with self._lock:
            self._managed[mod_id] = {"proc": proc, "port": ready_port, "url": url}
        return {"ok": True, "id": mod_id, "mode": "embedded", "port": ready_port, "url": url, "attached": False}

    def close_embedded(self, mod_id: str) -> dict:
        """关闭内嵌页签；若后台服务由工具箱拉起则一并优雅回收进程树并清理残留 services.json。"""
        with self._lock:
            info = self._managed.pop(mod_id, None)
        stopped = False
        if info and info.get("proc") is not None:
            proc = info["proc"]
            pid = getattr(proc, "pid", 0) or 0
            stopped = _terminate_process_tree(proc, timeout=1.8)
            # 若托管子进程被强杀未能自行注销 services.json，由宿主兜底清理
            try:
                svcs = read_services()
                rec = svcs.get(mod_id)
                if isinstance(rec, dict):
                    rec_pid = int(rec.get("pid") or 0)
                    if (pid and rec_pid == pid) or (rec_pid and not is_pid_alive(rec_pid)):
                        unregister_service(mod_id, pid=rec_pid)
            except Exception:
                pass
        return {"ok": True, "id": mod_id, "stoppedProcess": stopped}

    def popout_module(self, mod_id: str, app_dir: str | None = None) -> dict:
        """从内嵌视图平滑弹出为独立桌面窗口：先回收工具箱托管的 headless 进程，再拉起独立窗口。"""
        res = self.close_embedded(mod_id)
        if res.get("stoppedProcess"):
            # 给系统留极短时间释放端口与 services.json
            time.sleep(0.15)
        return launch_module(mod_id, app_dir=app_dir)

    def shutdown_all(self):
        """工具箱退出时可靠回收所有由工具箱拉起的无窗口子进程（幂等）。"""
        with self._lock:
            ids = list(self._managed.keys())
        for mid in ids:
            self.close_embedded(mid)
