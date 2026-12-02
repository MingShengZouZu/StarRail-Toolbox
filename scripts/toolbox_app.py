#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRailToolbox 崩铁统一工具箱主程序入口。

特性：
  - 微内核桌面壳：Python + pywebview (Edge WebView2) 无边框居中窗口、单实例前置；
  - 本地 HTTP API：仅绑定 127.0.0.1:8730（占用自动顺延），所有写操作校验 X-SR-Request + Origin；
  - 生态统一管理：平级模块自动探测、.git 开发态保护、多源测速下载、Range 断点续传、SHA256 校验与共享底库诊断。
"""
import argparse
import atexit
from concurrent.futures import ThreadPoolExecutor, as_completed
import ctypes
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 兼容直接运行 scripts/toolbox_app.py：确保项目根目录在 sys.path 中
if not getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _PROJECT_ROOT not in sys.path:
        sys.path.insert(0, _PROJECT_ROOT)

from core.coredata import (
    PACK_ORDER,
    compute_required_packs,
    fetch_remote_manifest,
    plan_pack_sync,
    sync_core_packs,
)
from core.datahub import get_datahub_status
from core.downloader import TaskManager
from core.installer import install_from_github, install_from_zip, uninstall_module
from core.launcher import EmbeddedManager, launch_module, probe_all_running
from core.mirrors import MirrorManager
from core.paths import (
    find_core_data_dir,
    get_app_dir,
    get_hub_parent_dir,
    get_local_hub_dir,
    get_resource_dir,
    get_webview_profile_dir,
    write_bootstrap,
)
from core.services import (
    get_listening_tcp_ports,
    is_pid_alive,
    local_urlopen,
    read_services,
    register_service,
    unregister_service,
)
from core.registry import (
    fetch_latest_release,
    find_module_icon,
    is_valid_id,
    list_modules,
    read_registry,
    read_toolbox_manifest,
)
from core.selfupdate import SelfUpdater, schedule_self_restart
from core.settings import load_settings, record_module_usage, save_settings

WINDOW_TITLE = "StarRailToolbox — 星穹统一工具箱"
SERVER_NAME = "toolbox_app.py"
DEFAULT_PORT = 8730
WIN_WIDTH = 1180
WIN_HEIGHT = 760
WIN_MIN_SIZE = (900, 620)
BG_COLOR = "#080b14"

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
}


def _safe_stdout():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _get_work_area():
    if os.name == "nt":
        try:
            class RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
            rect = RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, 1920, 1040


def _center_pos(width: int, height: int):
    left, top, right, bottom = _get_work_area()
    avail_w = max(width, right - left)
    avail_h = max(height, bottom - top)
    x = max(left, min(left + (avail_w - width) // 2, right - width))
    y = max(top, min(top + (avail_h - height) // 2, bottom - height))
    return int(x), int(y)


def _focus_existing_window(title: str = WINDOW_TITLE) -> bool:
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _try_focus_running_instance(base_port: int = DEFAULT_PORT) -> bool:
    # 1. 极速路径（<0.1ms）：Windows 直接查找已有主窗口并前置，零网络开销
    if _focus_existing_window(WINDOW_TITLE):
        return True

    # 2. 快速路径（<1ms）：查 <dataRoot>/services.json 中已注册且存活的 toolbox 实例
    svc = read_services().get("toolbox")
    if isinstance(svc, dict):
        pid = int(svc.get("pid") or 0)
        url = str(svc.get("url") or "").rstrip("/")
        if url and pid != os.getpid() and (not pid or is_pid_alive(pid)):
            try:
                parsed = urllib.parse.urlsplit(url)
                origin = f"{parsed.scheme}://{parsed.netloc}"
                req = urllib.request.Request(
                    f"{url}/api/focus",
                    data=b"{}",
                    method="POST",
                    headers={
                        "Content-Type": "application/json",
                        "Origin": origin,
                        "X-SR-Request": "1",
                    },
                )
                with local_urlopen(req, timeout=0.8) as fr:
                    if fr.status == 200:
                        return True
            except Exception:
                pass

    # 3. 兜底路径：仅探测本机实际处于 LISTEN 状态的端口，避免 Windows 闭口 SYN 超时（原耗时 2.5s+）
    listening = get_listening_tcp_ports()
    for p in range(base_port, base_port + 5):
        if listening is not None and p not in listening:
            continue
        try:
            with local_urlopen(f"http://127.0.0.1:{p}/api/status", timeout=0.35) as resp:
                if resp.status != 200:
                    continue
                info = json.loads(resp.read().decode("utf-8"))
            if info.get("server") != SERVER_NAME:
                continue
            req = urllib.request.Request(
                f"http://127.0.0.1:{p}/api/focus",
                data=b"{}",
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{p}",
                    "X-SR-Request": "1",
                },
            )
            with local_urlopen(req, timeout=0.8) as fr:
                if fr.status == 200:
                    return True
        except Exception:
            continue
    return False


def _open_folder_in_explorer(path: str) -> bool:
    ap = os.path.abspath(path or "")
    if not ap or not os.path.exists(ap):
        return False
    if os.path.isfile(ap):
        ap = os.path.dirname(ap)
    try:
        if os.name == "nt":
            os.startfile(ap)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", ap])
        else:
            subprocess.Popen(["xdg-open", ap])
        return True
    except Exception:
        return False


def _find_python_with_webview() -> str:
    """在多版本 Python 环境下，自动扫描本机已安装 pywebview 的解释器。"""
    cands: list[str] = []
    cur = os.path.normcase(os.path.abspath(sys.executable))
    if os.name == "nt":
        for name in ("pythonw", "python"):
            p = shutil.which(name)
            if p:
                cands.append(p)
        local_app = os.environ.get("LOCALAPPDATA") or ""
        if local_app:
            for pat in ("Python3*\\pythonw.exe", "Python3*\\python.exe"):
                cands.extend(sorted(glob.glob(os.path.join(local_app, "Programs", "Python", pat)), reverse=True))
    else:
        for name in ("python3", "python"):
            p = shutil.which(name)
            if p:
                cands.append(p)

    seen = {cur}
    for cand in cands:
        ap = os.path.abspath(cand)
        nc = os.path.normcase(ap)
        if nc in seen or not os.path.isfile(ap):
            continue
        seen.add(nc)
        # 优先检测对应目录的 python.exe（避免 pythonw 无输出，但返回原 cand 保持无黑框）
        probe = ap
        if os.name == "nt" and probe.lower().endswith("pythonw.exe"):
            py_cli = probe[:-11] + "python.exe"
            if os.path.isfile(py_cli):
                probe = py_cli
        try:
            r = subprocess.run(
                [probe, "-c", "import webview"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=4,
            )
            if r.returncode == 0:
                return ap
        except Exception:
            continue
    return ""


def _ensure_ascii_pythonnet_runtime():
    """中文路径兼容（ECOSYSTEM-SPEC §3.2）：将 pythonnet/runtime 镜像至纯 ASCII 路径。"""
    if os.name != "nt":
        return
    res_dir = get_resource_dir()
    try:
        res_dir.encode("ascii")
        return
    except UnicodeEncodeError:
        pass
    src = os.path.join(res_dir, "pythonnet", "runtime")
    if not os.path.isdir(src):
        return
    dst = os.path.join(get_local_hub_dir(), "pythonnet_rt")
    try:
        os.makedirs(dst, exist_ok=True)
        for name in os.listdir(src):
            sp = os.path.join(src, name)
            dp = os.path.join(dst, name)
            if os.path.isfile(sp) and (not os.path.isfile(dp) or os.path.getsize(sp) != os.path.getsize(dp)):
                shutil.copy2(sp, dp)
        os.environ.setdefault("PYTHONNET_RUNTIME_DIR", dst)
    except Exception:
        pass


def _notify_error(title: str, message: str):
    try:
        if sys.stderr is not None:
            print(f"[{title}] {message}", file=sys.stderr, flush=True)
    except Exception:
        pass
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(None, str(message), str(title), 0x10)
            return
        except Exception:
            pass
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        pass


class ToolboxState:
    """集中管理运行时服务状态：镜像测速器、下载任务队列、远端版本缓存。"""

    def __init__(self, app_dir: str | None = None):
        self.app_dir = os.path.abspath(app_dir or get_app_dir())
        self.manifest = read_toolbox_manifest(self.app_dir)
        self.mirrors = MirrorManager(app_dir=app_dir)
        self.tasks = TaskManager()
        self.embedded = EmbeddedManager()
        self.self_updater = SelfUpdater(self.app_dir, self.mirrors)
        self.on_request_restart = None
        self._ver_lock = threading.Lock()
        self._remote_versions: dict[str, dict] = {}
        self.win_ref: list = [None]

    def get_remote_versions(self) -> dict[str, dict]:
        with self._ver_lock:
            return dict(self._remote_versions)

    def check_all_updates(self) -> dict[str, dict]:
        reg = read_registry(self.app_dir)
        targets = [m for m in reg if m.get("repo") and m.get("status") != "planned"]
        results: dict[str, dict] = {}
        if not targets:
            return results

        def _check_one(item: dict):
            rel = fetch_latest_release(item.get("repo") or "", timeout=10)
            if not rel:
                return item["id"], None
            tag = str(rel.get("tag_name") or "").lstrip("vV")
            notes = str(rel.get("body") or "").strip()[:500]
            return item["id"], {"version": tag, "tag": rel.get("tag_name") or "", "notes": notes}

        with ThreadPoolExecutor(max_workers=min(5, len(targets))) as pool:
            futs = [pool.submit(_check_one, item) for item in targets]
            for fut in as_completed(futs):
                try:
                    mid, info = fut.result()
                    if info:
                        results[mid] = info
                except Exception:
                    pass

        with self._ver_lock:
            self._remote_versions.update(results)
            return dict(self._remote_versions)

    def start_install_task(self, mod_id: str, switch_mirror: bool = False) -> dict:
        if not is_valid_id(mod_id):
            raise ValueError(f"非法模块 ID：{mod_id}")
        reg_item = next((m for m in read_registry(self.app_dir) if m["id"] == mod_id), None)
        mod_name = str((reg_item or {}).get("name") or mod_id)
        tid, cancel_ev = self.tasks.create_task(mod_id, mod_name, action="install")

        def _worker():
            try:
                if switch_mirror:
                    self.tasks.update(tid, stage="connecting", stageLabel="正在切换镜像并重新测速…")
                    self.mirrors.set_preferred("")
                    self.mirrors.probe_all(force=True)
                res = install_from_github(
                    mod_id,
                    mirror_mgr=self.mirrors,
                    app_dir=self.app_dir,
                    cancel_event=cancel_ev,
                    progress_cb=lambda **kw: self.tasks.update(tid, **kw),
                )
                self.tasks.finish(tid, res)
            except InterruptedError as e:
                self.tasks.fail(tid, str(e), cancelled=True)
            except Exception as e:
                self.tasks.fail(tid, str(e), cancelled=False)

        threading.Thread(target=_worker, name=f"sr-dl-{mod_id}", daemon=True).start()
        return {"ok": True, "taskId": tid, "moduleId": mod_id}

    def start_coredata_sync_task(self, packs: list[str] | None = None, switch_mirror: bool = False) -> dict:
        """异步同步 StarRailCore 三层底库分包（对齐 CONTRACT.md §3.3 & §5.4）。"""
        dh = get_datahub_status(self.app_dir)
        data_dir = dh.get("effectiveDataDir") or os.path.join(dh["dataRoot"], "data")
        if packs:
            target_packs = [p for p in PACK_ORDER if p in packs]
        else:
            installed_mods = [m for m in list_modules(app_dir=self.app_dir) if m.get("installed")]
            target_packs = compute_required_packs(installed_mods)
        if not target_packs:
            target_packs = ["core-meta"]

        tid, cancel_ev = self.tasks.create_task("core", "StarRailCore 共享底库", action="sync")
        self.tasks.update(tid, targetPacks=target_packs)

        def _worker():
            try:
                if switch_mirror:
                    self.tasks.update(tid, stage="connecting", stageLabel="正在切换镜像并重新测速…")
                    self.mirrors.set_preferred("")
                    self.mirrors.probe_all(force=True)

                def _cb(ev: dict):
                    self.tasks.update(
                        tid,
                        stage=ev.get("stage") or ev.get("phase") or "downloading",
                        stageLabel=ev.get("stageLabel") or ev.get("message") or "",
                        percent=ev.get("percent"),
                        downloadedBytes=ev.get("downloadedBytes", ev.get("downloaded", 0)),
                        totalBytes=ev.get("totalBytes", ev.get("total", 0)),
                        speedBps=ev.get("speedBps") or 0,
                        mirror=ev.get("mirror") or ev.get("mirrorName") or "",
                    )

                res = sync_core_packs(
                    data_dir=data_dir,
                    target_packs=target_packs,
                    app_dir=self.app_dir,
                    mirror_mgr=self.mirrors,
                    progress_cb=_cb,
                    cancel_event=cancel_ev,
                )
                self.tasks.finish(tid, res)
            except InterruptedError as e:
                self.tasks.fail(tid, str(e), cancelled=True)
            except Exception as e:
                self.tasks.fail(tid, str(e), cancelled=False)

        threading.Thread(target=_worker, name="sr-coredata-sync", daemon=True).start()
        return {"ok": True, "taskId": tid, "targetPacks": target_packs, "dataDir": data_dir}

    def focus_window(self):
        win = self.win_ref[0]
        if win is not None:
            try:
                win.restore()
            except Exception:
                pass
        _focus_existing_window(WINDOW_TITLE)


def create_http_server(port: int, state: ToolboxState, web_dir: str):
    """创建并绑定本地 HTTP 服务（127.0.0.1），端口冲突时自动顺延最多 10 个端口。"""
    web_abs = os.path.abspath(web_dir)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_json(self, status: int, payload: dict):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, full_path: str):
            ext = os.path.splitext(full_path)[1].lower()
            ctype = MIME.get(ext, "application/octet-stream")
            with open(full_path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _check_csrf(self) -> bool:
            host = (self.headers.get("Host") or "").strip().lower()
            if host and not (host.startswith("127.0.0.1:") or host.startswith("localhost:") or host in ("127.0.0.1", "localhost")):
                self._send_json(403, {"ok": False, "error": "非法的本地 Host（拒绝 DNS Rebinding）"})
                return False
            if self.headers.get("X-SR-Request") != "1":
                self._send_json(403, {"ok": False, "error": "缺少 X-SR-Request 安全请求头"})
                return False
            origin = (self.headers.get("Origin") or "").strip()
            if origin and not origin.startswith(("http://127.0.0.1:", "http://localhost:")):
                self._send_json(403, {"ok": False, "error": "非法的本地 Origin"})
                return False
            clen = int(self.headers.get("Content-Length") or 0)
            if clen > 0:
                ctype = (self.headers.get("Content-Type") or "").lower()
                if "application/json" not in ctype:
                    self._send_json(415, {"ok": False, "error": "本地写接口仅接受 application/json"})
                    return False
            return True

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 2 * 1024 * 1024:
                raise ValueError("请求体过大")
            raw = self.rfile.read(length).decode("utf-8")
            data = json.loads(raw) if raw.strip() else {}
            return data if isinstance(data, dict) else {}

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path == "/api/status":
                self._send_json(200, {
                    "ok": True,
                    "server": SERVER_NAME,
                    "version": state.manifest.get("version") or "0.1.0",
                    "appDir": state.app_dir,
                    "hubParentDir": get_hub_parent_dir(state.app_dir),
                    "activeTasks": state.tasks.active_count(),
                })
                return

            if path == "/api/modules":
                running = probe_all_running(state.app_dir)
                mods = list_modules(
                    app_dir=state.app_dir,
                    running_map=running,
                    remote_versions=state.get_remote_versions(),
                )
                emb_set = set(state.embedded.list_embedded())
                for m in mods:
                    m["embedded"] = m["id"] in emb_set
                self._send_json(200, {"ok": True, "modules": mods})
                return

            if path == "/api/settings":
                self._send_json(200, {"ok": True, **load_settings()})
                return

            if path == "/api/tasks":
                self._send_json(200, {"ok": True, "tasks": state.tasks.list_tasks()})
                return

            if path == "/api/mirrors":
                self._send_json(200, {"ok": True, **state.mirrors.get_status()})
                return

            if path == "/api/datahub":
                self._send_json(200, {"ok": True, **get_datahub_status(state.app_dir)})
                return

            if path == "/api/app/check":
                qs = urllib.parse.parse_qs(parsed.query)
                force = qs.get("force", ["0"])[0] in ("1", "true", "yes")
                self._send_json(200, state.self_updater.check(force=force))
                return

            if path == "/api/app/update/status":
                self._send_json(200, {"ok": True, **state.self_updater.get_status()})
                return

            if path == "/api/coredata/check":
                try:
                    dh = get_datahub_status(state.app_dir)
                    data_dir = dh.get("effectiveDataDir") or os.path.join(dh["dataRoot"], "data")
                    remote = fetch_remote_manifest(app_dir=state.app_dir, mirror_mgr=state.mirrors)
                    installed_mods = [m for m in list_modules(app_dir=state.app_dir) if m.get("installed")]
                    req_packs = compute_required_packs(installed_mods)
                    needed = plan_pack_sync(data_dir, remote["manifest"], req_packs)
                    self._send_json(200, {
                        "ok": True,
                        "remoteVersion": str(remote["manifest"].get("version") or ""),
                        "gameVersion": str(remote["manifest"].get("gameVersion") or ""),
                        "requiredPacks": req_packs,
                        "needed": needed,
                        "remotePacks": remote["manifest"].get("packs") or {},
                    })
                except Exception as e:
                    self._send_json(502, {"ok": False, "error": str(e)})
                return

            parts_get = [p for p in path.split("/") if p]
            if len(parts_get) == 3 and parts_get[0] == "api" and parts_get[1] == "core-icon":
                fname = parts_get[2]
                if fname.endswith(".png") and fname[:-4].isdigit():
                    _, cdir = find_core_data_dir(state.app_dir)
                    if cdir:
                        ico_path = os.path.join(cdir, "assets", "icon", "item", fname)
                        if os.path.isfile(ico_path):
                            try:
                                with open(ico_path, "rb") as f:
                                    raw = f.read()
                                self.send_response(200)
                                self.send_header("Content-Type", "image/png")
                                self.send_header("Cache-Control", "public, max-age=86400")
                                self.send_header("Content-Length", str(len(raw)))
                                self.end_headers()
                                self.wfile.write(raw)
                                return
                            except OSError:
                                pass
                self.send_response(404)
                self.end_headers()
                return

            if len(parts_get) == 4 and parts_get[0] == "api" and parts_get[1] == "modules" and parts_get[3] == "icon":
                ctype, raw = find_module_icon(parts_get[2], app_dir=state.app_dir)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            # 静态前端文件
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            if ".." in rel.split("/"):
                self._send_json(403, {"ok": False, "error": "Forbidden"})
                return
            full = os.path.abspath(os.path.join(web_abs, *rel.split("/")))
            try:
                in_web = os.path.commonpath([web_abs, full]) == web_abs
            except ValueError:
                in_web = False
            if in_web and os.path.isfile(full):
                self._send_file(full)
                return
            self._send_json(404, {"ok": False, "error": "Not Found"})

        def do_POST(self):
            if not self._check_csrf():
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            try:
                body = self._read_json_body()
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
                return

            try:
                if path == "/api/focus":
                    state.focus_window()
                    self._send_json(200, {"ok": True})
                    return

                if path == "/api/modules/check-updates":
                    vers = state.check_all_updates()
                    self._send_json(200, {"ok": True, "versions": vers})
                    return

                if path == "/api/mirrors/probe":
                    res = state.mirrors.probe_all(force=True)
                    self._send_json(200, {"ok": True, **res})
                    return

                if path == "/api/mirrors/select":
                    sel = state.mirrors.select_mirror(str(body.get("id") or "auto"))
                    self._send_json(200, {"ok": True, "selectedId": sel, **state.mirrors.get_status()})
                    return

                if path == "/api/mirrors/refresh":
                    info = state.mirrors.refresh_remote_config()
                    self._send_json(200, {"ok": True, **info, **state.mirrors.get_status()})
                    return

                if path == "/api/datahub/set-root":
                    new_root = str(body.get("dataRoot") or "").strip()
                    bs = write_bootstrap(new_root)
                    self._send_json(200, {"ok": True, "bootstrap": bs, **get_datahub_status(state.app_dir)})
                    return

                if path == "/api/coredata/sync":
                    packs = body.get("packs") if isinstance(body.get("packs"), list) else None
                    switch_mirror = bool(body.get("switchMirror"))
                    res = state.start_coredata_sync_task(packs=packs, switch_mirror=switch_mirror)
                    self._send_json(200, res)
                    return

                if path == "/api/settings":
                    updated = save_settings(body)
                    self._send_json(200, {"ok": True, **updated})
                    return

                if path == "/api/app/update":
                    res = state.self_updater.start_update(switch_mirror=bool(body.get("switchMirror")))
                    self._send_json(200, res)
                    return

                if path == "/api/app/update/cancel":
                    ok = state.self_updater.cancel()
                    self._send_json(200, {"ok": ok})
                    return

                if path == "/api/app/restart":
                    def _do_restart():
                        time.sleep(0.25)
                        try:
                            schedule_self_restart(state.app_dir)
                        except Exception:
                            pass
                        if callable(state.on_request_restart):
                            try:
                                state.on_request_restart()
                            except Exception:
                                pass
                    threading.Thread(target=_do_restart, name="sr-self-restart", daemon=True).start()
                    self._send_json(200, {"ok": True, "restarting": True})
                    return

                if path == "/api/open-url":
                    target_url = str(body.get("url") or "").strip()
                    if not target_url.startswith("https://github.com/MingShengZouZu/"):
                        self._send_json(400, {"ok": False, "error": "仅允许打开官方 GitHub 发行页"})
                        return
                    try:
                        import webbrowser
                        webbrowser.open(target_url)
                        self._send_json(200, {"ok": True})
                    except Exception as e:
                        self._send_json(500, {"ok": False, "error": str(e)})
                    return

                if path == "/api/open-dir":
                    target = str(body.get("path") or "").strip() or get_hub_parent_dir(state.app_dir)
                    ok = _open_folder_in_explorer(target)
                    self._send_json(200 if ok else 404, {"ok": ok, "path": target})
                    return

                parts = [p for p in path.split("/") if p]
                # /api/modules/<id>/<action>
                if len(parts) == 4 and parts[0] == "api" and parts[1] == "modules":
                    mod_id, action = parts[2], parts[3]
                    if action == "install":
                        res = state.start_install_task(mod_id, switch_mirror=bool(body.get("switchMirror")))
                        self._send_json(200, res)
                        return
                    if action == "import":
                        zip_path = str(body.get("zipPath") or "").strip()
                        res = install_from_zip(mod_id, zip_path, app_dir=state.app_dir)
                        self._send_json(200, res)
                        return
                    if action == "launch":
                        res = launch_module(mod_id, payload=body.get("payload"), app_dir=state.app_dir)
                        record_module_usage(mod_id)
                        self._send_json(200, res)
                        return
                    if action == "embed":
                        res = state.embedded.open_embedded(mod_id, app_dir=state.app_dir)
                        record_module_usage(mod_id)
                        self._send_json(200, res)
                        return
                    if action == "close-embed":
                        res = state.embedded.close_embedded(mod_id)
                        self._send_json(200, res)
                        return
                    if action == "popout":
                        res = state.embedded.popout_module(mod_id, app_dir=state.app_dir)
                        self._send_json(200, res)
                        return

                # /api/tasks/<tid>/cancel
                if len(parts) == 4 and parts[0] == "api" and parts[1] == "tasks" and parts[3] == "cancel":
                    ok = state.tasks.cancel(parts[2])
                    self._send_json(200 if ok else 404, {"ok": ok})
                    return

                self._send_json(404, {"ok": False, "error": "未知接口"})
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})

        def do_DELETE(self):
            if not self._check_csrf():
                return
            parts = [p for p in urllib.parse.urlsplit(self.path).path.split("/") if p]
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "modules":
                try:
                    res = uninstall_module(parts[2], app_dir=state.app_dir)
                    self._send_json(200, res)
                except Exception as e:
                    self._send_json(400, {"ok": False, "error": str(e)})
                return
            self._send_json(404, {"ok": False, "error": "未知接口"})

    for p in range(port, port + 10):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            return httpd, p
        except OSError:
            continue
    return None, 0


def main(argv=None) -> int:
    _safe_stdout()
    parser = argparse.ArgumentParser(description="StarRailToolbox 崩铁统一工具箱")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="本地 HTTP 端口（默认 8730）")
    parser.add_argument("--no-gui", action="store_true", help="无窗口模式：仅启动本地 HTTP 服务，供后台或集成调用")
    parser.add_argument("--debug", action="store_true", help="开启 WebView DevTools 调试")
    parser.add_argument("--smoke-test", action="store_true", help="冒烟测试模式：验证窗口与 API 后自动退出")
    args = parser.parse_args(argv)

    if not args.smoke_test and not args.no_gui and _try_focus_running_instance(args.port):
        return 0

    state = ToolboxState()
    web_dir = os.path.join(get_resource_dir(), "web")
    if not os.path.isdir(web_dir):
        web_dir = os.path.join(get_app_dir(), "web")

    httpd, actual_port = create_http_server(args.port, state, web_dir)
    if httpd is None:
        if not args.no_gui:
            _notify_error("端口被占用", f"端口 {args.port}-{args.port + 9} 均已被占用。")
        return 1

    threading.Thread(target=httpd.serve_forever, name="sr-toolbox-http", daemon=True).start()
    register_service("toolbox", f"http://127.0.0.1:{actual_port}", version=str(state.manifest.get("version") or "0.2.0"))
    # 延迟 1.2s 后再在后台做镜像测速，避免首帧启动阶段与 WebView2 竞争 GIL/CPU
    probe_timer = None
    if not args.smoke_test:
        probe_timer = threading.Timer(1.2, state.mirrors.probe_all, kwargs={"force": False})
        probe_timer.daemon = True
        probe_timer.start()

    # §5.3 双向生命周期回收：统一幂等清理闭包 + atexit + 信号 + 窗口关闭事件多重兜底
    cleanup_lock = threading.Lock()
    cleaned_flag = [False]
    stop_event = threading.Event()

    def _cleanup():
        with cleanup_lock:
            if cleaned_flag[0]:
                return
            cleaned_flag[0] = True
        if probe_timer is not None:
            try:
                probe_timer.cancel()
            except Exception:
                pass
        try:
            state.embedded.shutdown_all()
        except Exception:
            pass
        try:
            unregister_service("toolbox")
        except Exception:
            pass
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass

    atexit.register(_cleanup)

    def _request_graceful_exit():
        stop_event.set()
        w = state.win_ref[0]
        if w is not None:
            try:
                w.destroy()
            except Exception:
                pass
        _cleanup()

    state.on_request_restart = _request_graceful_exit

    def _handle_signal(_signum, _frame):
        _request_graceful_exit()

    for _sig_name in ("SIGINT", "SIGTERM"):
        _sig = getattr(signal, _sig_name, None)
        if _sig is not None:
            try:
                signal.signal(_sig, _handle_signal)
            except Exception:
                pass

    if args.no_gui:
        try:
            while not stop_event.wait(0.5):
                pass
        except KeyboardInterrupt:
            pass
        finally:
            _cleanup()
        return 0

    _ensure_ascii_pythonnet_runtime()

    try:
        import webview
    except ImportError:
        _cleanup()
        if not getattr(sys, "frozen", False) and os.environ.get("SR_TOOLBOX_REEXEC") != "1":
            alt = _find_python_with_webview()
            if alt:
                env = os.environ.copy()
                env["SR_TOOLBOX_REEXEC"] = "1"
                cmd = [alt, os.path.abspath(__file__)] + (list(argv) if argv is not None else sys.argv[1:])
                app_dir = get_app_dir()
                if args.smoke_test:
                    return subprocess.run(cmd, cwd=app_dir, env=env).returncode
                kw = {"cwd": app_dir, "env": env}
                if os.name == "nt":
                    kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                subprocess.Popen(cmd, **kw)
                return 0
        _notify_error("未安装 pywebview", "未检测到 pywebview，请先运行：pip install pywebview")
        return 1

    class ToolboxWindowAPI:
        def __init__(self):
            self._max = False

        def minimize(self):
            if state.win_ref[0] is not None:
                state.win_ref[0].minimize()

        def toggle_maximize(self):
            w = state.win_ref[0]
            if w is None:
                return False
            if self._max:
                w.restore()
                self._max = False
            else:
                w.maximize()
                self._max = True
            return self._max

        def close(self):
            if state.win_ref[0] is not None:
                state.win_ref[0].destroy()

        def pick_zip_file(self):
            w = state.win_ref[0]
            if w is None:
                return ""
            try:
                res = w.create_file_dialog(
                    webview.OPEN_DIALOG,
                    allow_multiple=False,
                    file_types=("模块压缩包 (*.zip)", "所有文件 (*.*)"),
                )
                if res and len(res) > 0:
                    return str(res[0])
            except Exception:
                pass
            return ""

        def pick_folder(self):
            w = state.win_ref[0]
            if w is None:
                return ""
            try:
                res = w.create_file_dialog(webview.FOLDER_DIALOG)
                if res and len(res) > 0:
                    return str(res[0])
            except Exception:
                pass
            return ""

        def open_folder(self, path: str = ""):
            return _open_folder_in_explorer(path or get_hub_parent_dir(state.app_dir))

    wx, wy = _center_pos(WIN_WIDTH, WIN_HEIGHT)
    url = f"http://127.0.0.1:{actual_port}/index.html"
    win = webview.create_window(
        WINDOW_TITLE,
        url=url,
        js_api=ToolboxWindowAPI(),
        x=wx,
        y=wy,
        width=WIN_WIDTH,
        height=WIN_HEIGHT,
        min_size=WIN_MIN_SIZE,
        resizable=True,
        frameless=True,
        easy_drag=False,
        shadow=True,
        background_color=BG_COLOR,
        text_select=True,
        zoomable=True,
    )
    state.win_ref[0] = win

    def _on_window_closing():
        try:
            state.embedded.shutdown_all()
        except Exception:
            pass

    try:
        win.events.closing += _on_window_closing
        win.events.closed += _cleanup
    except Exception:
        pass

    smoke_ok = [True]

    def _smoke(w):
        try:
            with local_urlopen(f"http://127.0.0.1:{actual_port}/api/status", timeout=5) as r:
                if r.status != 200:
                    smoke_ok[0] = False
            with local_urlopen(f"http://127.0.0.1:{actual_port}/api/modules", timeout=5) as r:
                if r.status != 200:
                    smoke_ok[0] = False
            time.sleep(1.0)
        except Exception:
            smoke_ok[0] = False
        finally:
            try:
                w.destroy()
            except Exception:
                pass

    start_kw = {
        "gui": "edgechromium" if os.name == "nt" else None,
        "debug": args.debug,
        "private_mode": False,
        "storage_path": get_webview_profile_dir(),
    }
    icon_cand = os.path.join(web_dir, "assets", "app.ico")
    if os.path.isfile(icon_cand):
        start_kw["icon"] = icon_cand

    try:
        if args.smoke_test:
            webview.start(_smoke, win, **start_kw)
        else:
            webview.start(**start_kw)
    finally:
        _cleanup()
    return 0 if smoke_ok[0] else 1


if __name__ == "__main__":
    sys.exit(main())
