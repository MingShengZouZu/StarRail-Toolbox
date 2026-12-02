#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRailToolbox 本体自更新引擎（对齐 CONTRACT.md §5.4）。

闭环能力：
  1. 非阻塞检测 MingShengZouZu/StarRailToolbox 最新 GitHub Release；
  2. 优先拉取轻量增量补丁包 StarRailToolbox-<ver>-app-patch.zip（支持多源测速、断点续传、.sha256 校验）；
  3. 覆盖前自动备份旧业务文件，失败自动回滚；打包态同步更新 _internal/ 对应资源目录；
  4. 严格输出 §5.4 统一进度 JSON 契约（connecting -> downloading -> verifying -> extracting -> done/error）；
  5. 支持更新后安全重启（先回收所有托管子进程与 services.json，再无黑窗拉起新实例）。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from core.downloader import (
    download_path_for,
    download_with_resume,
    fetch_expected_sha256,
    pick_release_assets,
)
from core.mirrors import MirrorManager
from core.paths import get_app_dir
from core.registry import fetch_latest_release, is_dev_git_dir, is_newer_version

DEFAULT_REPO = "MingShengZouZu/StarRailToolbox"
PATCH_PATTERN = "StarRailToolbox-*-app-patch.zip"
RELEASE_PATTERN = "StarRailToolbox-*-release.zip"
CHECKSUM_PATTERN = "*.sha256"

# 允许被增量补丁更新的顶层目录与文件（绝不触碰用户数据、.git 或运行中的 EXE）
_ALLOWED_PATCH_TOP_DIRS = {"web", "config", "core", "scripts"}
_ALLOWED_PATCH_ROOT_FILES = {"module.json", "StarRailToolbox.exe.config"}
# PyInstaller --onedir 打包态下需同步刷新的 _internal 内资源
_INTERNAL_SYNC_DIRS = {"web", "config"}
_INTERNAL_SYNC_FILES = {"module.json"}


def read_local_manifest(app_dir: str | None = None) -> dict:
    root = os.path.abspath(app_dir or get_app_dir())
    for cand in (
        os.path.join(root, "module.json"),
        os.path.join(root, "_internal", "module.json"),
    ):
        if os.path.isfile(cand):
            try:
                with open(cand, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                pass
    return {"id": "toolbox", "version": "0.2.0", "repo": DEFAULT_REPO}


def check_self_update(app_dir: str | None = None, timeout: int = 10) -> dict:
    """检测 StarRailToolbox 自身最新版本与增量补丁可用性。"""
    root = os.path.abspath(app_dir or get_app_dir())
    mf = read_local_manifest(root)
    local_ver = str(mf.get("version") or "0.0.0").strip().lstrip("vV")
    repo = str(mf.get("repo") or DEFAULT_REPO).strip().strip("/")
    dev_mode = is_dev_git_dir(root)

    rel = fetch_latest_release(repo, timeout=timeout)
    if not rel:
        return {
            "ok": False,
            "error": "无法访问 GitHub Releases（请检查网络或代理设置）",
            "currentVersion": local_ver,
            "latestVersion": "",
            "hasUpdate": False,
            "devMode": dev_mode,
            "hasPatch": False,
            "releaseUrl": f"https://github.com/{repo}/releases/latest",
            "checkedAt": time.time(),
        }

    tag = str(rel.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("vV")
    has_update = bool(latest_ver and is_newer_version(latest_ver, local_ver))
    release_url = str(rel.get("html_url") or f"https://github.com/{repo}/releases/latest")
    notes = str(rel.get("body") or "")[:1200]

    picked = pick_release_assets(
        rel,
        asset_pattern=RELEASE_PATTERN,
        checksum_pattern=CHECKSUM_PATTERN,
        patch_pattern=PATCH_PATTERN,
        prefer_patch=True,
    )
    has_patch = bool(picked.get("isPatch") and picked.get("url"))

    return {
        "ok": True,
        "currentVersion": local_ver,
        "latestVersion": latest_ver or local_ver,
        "tag": tag,
        "hasUpdate": has_update,
        "devMode": dev_mode,
        "hasPatch": has_patch,
        "patchName": str(picked.get("name") or "") if has_patch else "",
        "patchUrl": str(picked.get("url") or "") if has_patch else "",
        "patchSize": int(picked.get("size") or 0) if has_patch else 0,
        "checksumUrl": str(picked.get("checksumUrl") or ""),
        "releaseUrl": release_url,
        "releaseNotes": notes,
        "checkedAt": time.time(),
    }


def _safe_rel_path(member_name: str) -> str | None:
    rel = member_name.replace("\\", "/").lstrip("/")
    if not rel or rel.endswith("/"):
        return None
    parts = [p for p in rel.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return None
    if ":" in parts[0]:
        return None
    # 剥离可能存在的单层 StarRailToolbox/ 包装前缀
    if len(parts) >= 2 and parts[0].lower() in ("starrailtoolbox", "starrail-toolbox"):
        parts = parts[1:]
    top = parts[0]
    if len(parts) == 1:
        if top not in _ALLOWED_PATCH_ROOT_FILES:
            return None
    else:
        if top not in _ALLOWED_PATCH_TOP_DIRS:
            return None
    return "/".join(parts)


def apply_self_patch_zip(zip_path: str, app_dir: str | None = None) -> dict:
    """安全应用 StarRailToolbox 增量补丁包：先备份旧文件，再原子覆盖，任意异常自动回滚。"""
    root = os.path.abspath(app_dir or get_app_dir())
    if is_dev_git_dir(root):
        raise RuntimeError(f"检测到开发源码仓库（含 .git）：{root}，请改用 git pull 更新")
    if not os.path.isfile(zip_path):
        raise FileNotFoundError("补丁压缩包不存在")

    entries: list[tuple[str, bytes]] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = _safe_rel_path(info.filename)
            if not rel:
                continue
            entries.append((rel, zf.read(info)))

    if not entries:
        raise ValueError("增量补丁包内未包含有效的业务更新文件")

    # 规划目标写入路径（源码/普通目录 + 打包态 _internal 同步目录）
    internal_dir = os.path.join(root, "_internal")
    has_internal = os.path.isdir(internal_dir)
    write_targets: list[tuple[str, bytes]] = []
    for rel, data in entries:
        write_targets.append((os.path.join(root, *rel.split("/")), data))
        if has_internal:
            top = rel.split("/")[0]
            if top in _INTERNAL_SYNC_DIRS or rel in _INTERNAL_SYNC_FILES:
                write_targets.append((os.path.join(internal_dir, *rel.split("/")), data))

    backup_root = tempfile.mkdtemp(prefix="sr_toolbox_backup_")
    backed_up: list[tuple[str, str]] = []  # (target_path, backup_path)
    created_new: list[str] = []

    try:
        # 1. 备份所有将被覆盖的旧文件
        for idx, (target, _) in enumerate(write_targets):
            if os.path.isfile(target):
                bak = os.path.join(backup_root, f"{idx}.bak")
                shutil.copy2(target, bak)
                backed_up.append((target, bak))
            else:
                created_new.append(target)

        # 2. 通过同目录临时文件 + os.replace 逐个原子覆盖
        for target, data in write_targets:
            parent = os.path.dirname(target)
            os.makedirs(parent, exist_ok=True)
            tmp_file = target + f".sr_patch_{os.getpid()}.tmp"
            with open(tmp_file, "wb") as f:
                f.write(data)
            os.replace(tmp_file, target)

        new_mf = read_local_manifest(root)
        return {
            "ok": True,
            "updatedFiles": len(entries),
            "version": str(new_mf.get("version") or ""),
            "needRestart": True,
        }
    except Exception:
        # 3. 失败立即回滚：恢复旧文件并删除本次新建文件
        for target, bak in backed_up:
            try:
                if os.path.isfile(bak):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copy2(bak, target)
            except Exception:
                pass
        for target in created_new:
            try:
                if os.path.isfile(target):
                    os.remove(target)
            except Exception:
                pass
        raise
    finally:
        shutil.rmtree(backup_root, ignore_errors=True)


def schedule_self_restart(app_dir: str | None = None) -> list[str]:
    """无黑窗延迟拉起新的 StarRailToolbox 实例，供当前进程优雅退出后接管。"""
    root = os.path.abspath(app_dir or get_app_dir())
    if getattr(sys, "frozen", False):
        target_cmd = [sys.executable]
    else:
        script_path = os.path.join(root, "scripts", "toolbox_app.py")
        py = sys.executable
        if os.name == "nt" and py.lower().endswith("python.exe"):
            pyw = py[:-10] + "pythonw.exe"
            if os.path.isfile(pyw):
                py = pyw
        target_cmd = [py, script_path]

    if os.name == "nt":
        helper = (
            "import subprocess,sys,time;"
            "time.sleep(0.9);"
            "subprocess.Popen(sys.argv[1:],cwd=sys.argv[0] if False else None,"
            "creationflags=getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0))"
        )
        # 打包态 sys.executable 不是 python 解释器，改用 cmd.exe 静默延迟拉起
        if getattr(sys, "frozen", False):
            exe_quoted = target_cmd[0].replace('"', '""')
            cmd_line = f'ping -n 2 127.0.0.1 >nul & start "" /D "{root}" "{exe_quoted}"'
            subprocess.Popen(
                ["cmd.exe", "/c", cmd_line],
                cwd=root,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=(
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "DETACHED_PROCESS", 0)
                ),
            )
        else:
            subprocess.Popen(
                [sys.executable, "-c", helper, *target_cmd],
                cwd=root,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=(
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "DETACHED_PROCESS", 0)
                ),
            )
    else:
        subprocess.Popen(target_cmd, cwd=root, start_new_session=True)
    return target_cmd


class SelfUpdater:
    """Toolbox 本体自更新状态机（严格对齐 CONTRACT.md §5.4 进度 JSON 契约）。"""

    def __init__(self, app_dir: str, mirror_mgr: MirrorManager):
        self.app_dir = os.path.abspath(app_dir)
        self.mirror_mgr = mirror_mgr
        self._lock = threading.Lock()
        self._check_cache: dict | None = None
        self._cancel_ev: threading.Event | None = None
        self._state: dict = self._idle_state()

    def _idle_state(self) -> dict:
        return {
            "status": "idle",
            "stage": "idle",
            "stageLabel": "未开始",
            "percent": 0.0,
            "downloadedBytes": 0,
            "totalBytes": 0,
            "speedBps": 0,
            "mirror": "",
            "done": False,
            "error": None,
            "needRestart": False,
            "targetVersion": "",
            "releaseUrl": f"https://github.com/{DEFAULT_REPO}/releases/latest",
        }

    def check(self, force: bool = False) -> dict:
        with self._lock:
            cached = self._check_cache
        if not force and cached and (time.time() - float(cached.get("checkedAt") or 0) < 300):
            return dict(cached)
        res = check_self_update(self.app_dir)
        with self._lock:
            self._check_cache = dict(res)
        return res

    def get_status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _update_state(self, **fields):
        with self._lock:
            for k, v in fields.items():
                if v is not None or k == "error":
                    self._state[k] = v
            if self._state.get("totalBytes", 0) > 0 and "percent" not in fields:
                self._state["percent"] = round(
                    min(100.0, (float(self._state.get("downloadedBytes", 0)) / float(self._state["totalBytes"])) * 100.0),
                    1,
                )

    def cancel(self) -> bool:
        with self._lock:
            ev = self._cancel_ev
            if ev is None or self._state.get("status") != "running":
                return False
            ev.set()
            return True

    def start_update(self, switch_mirror: bool = False) -> dict:
        with self._lock:
            if self._state.get("status") == "running":
                return {"ok": True, "alreadyRunning": True, **self._state}
            ev = threading.Event()
            self._cancel_ev = ev
            self._state = {
                "status": "running",
                "stage": "connecting",
                "stageLabel": "正在检查最新版本与补丁包…",
                "percent": 0.0,
                "downloadedBytes": 0,
                "totalBytes": 0,
                "speedBps": 0,
                "mirror": "",
                "done": False,
                "error": None,
                "needRestart": False,
                "targetVersion": "",
                "releaseUrl": f"https://github.com/{DEFAULT_REPO}/releases/latest",
            }

        def _worker():
            try:
                if is_dev_git_dir(self.app_dir):
                    raise RuntimeError("当前为本地源码开发仓（含 .git），请改用 git pull 更新")

                if switch_mirror:
                    self._update_state(stage="connecting", stageLabel="正在切换镜像并重新测速…")
                    self.mirror_mgr.set_preferred("")
                    self.mirror_mgr.probe_all(force=True)

                info = self.check(force=True)
                if not info.get("ok"):
                    raise RuntimeError(info.get("error") or "获取最新版本信息失败")
                self._update_state(
                    targetVersion=info.get("latestVersion") or "",
                    releaseUrl=info.get("releaseUrl") or f"https://github.com/{DEFAULT_REPO}/releases/latest",
                )
                if not info.get("hasUpdate"):
                    self._update_state(
                        status="done",
                        stage="done",
                        stageLabel=f"当前已是最新版本 v{info.get('currentVersion')}",
                        percent=100.0,
                        speedBps=0,
                        done=True,
                        error=None,
                        needRestart=False,
                    )
                    return

                if not info.get("hasPatch") or not info.get("patchUrl"):
                    raise RuntimeError("新版本包含底层运行时变更，无增量补丁包，请点击下方按钮前往下载完整绿色包")

                repo = str(read_local_manifest(self.app_dir).get("repo") or DEFAULT_REPO).strip().strip("/")
                self._update_state(stage="connecting", stageLabel="正在优选国内加速镜像…")
                self.mirror_mgr.probe_all(force=False)

                dl_cands = self.mirror_mgr.ordered_candidates(
                    info["patchUrl"],
                    repo=repo,
                    tag=info.get("tag") or "",
                    asset=info.get("patchName") or "",
                )
                expected_sha256 = ""
                if info.get("checksumUrl"):
                    cs_cands = self.mirror_mgr.ordered_candidates(
                        info["checksumUrl"],
                        repo=repo,
                        tag=info.get("tag") or "",
                    )
                    expected_sha256 = fetch_expected_sha256(cs_cands, asset_name=info.get("patchName") or "")

                dest_zip = download_path_for("toolbox", info.get("tag") or "latest", info.get("patchName") or "patch.zip")

                def _dl_cb(**kw):
                    st = str(kw.get("stage") or "downloading")
                    if st == "connecting":
                        lbl = f"正在连接镜像 {kw.get('mirror') or ''}…"
                    elif st == "verifying":
                        lbl = "正在进行 SHA256 完整性校验…"
                    else:
                        lbl = f"正在下载 {info.get('patchName') or '补丁包'}"
                    self._update_state(
                        stage=st,
                        stageLabel=kw.get("stageLabel") or lbl,
                        percent=kw.get("percent"),
                        downloadedBytes=int(kw.get("downloadedBytes", kw.get("dlDone", 0)) or 0),
                        totalBytes=int(kw.get("totalBytes", kw.get("dlTotal", info.get("patchSize") or 0)) or 0),
                        speedBps=int(kw.get("speedBps") or 0),
                        mirror=str(kw.get("mirror") or ""),
                    )

                dl_res = download_with_resume(
                    candidates=dl_cands,
                    dest_path=dest_zip,
                    expected_size=int(info.get("patchSize") or 0),
                    expected_sha256=expected_sha256,
                    max_bytes=50 * 1024 * 1024,
                    cancel_event=ev,
                    progress_cb=_dl_cb,
                )

                self._update_state(
                    stage="extracting",
                    stageLabel="正在备份旧文件并应用增量补丁…",
                    speedBps=0,
                    mirror=str(dl_res.get("mirror") or ""),
                )
                apply_res = apply_self_patch_zip(dl_res["path"], app_dir=self.app_dir)
                try:
                    if os.path.isfile(dl_res["path"]):
                        os.remove(dl_res["path"])
                except OSError:
                    pass

                self._update_state(
                    status="done",
                    stage="done",
                    stageLabel=f"已更新至 v{apply_res.get('version') or info.get('latestVersion')}，请重启生效",
                    percent=100.0,
                    speedBps=0,
                    done=True,
                    error=None,
                    needRestart=True,
                )
            except InterruptedError as e:
                self._update_state(
                    status="cancelled",
                    stage="cancelled",
                    stageLabel="已取消更新（已保留断点）",
                    speedBps=0,
                    done=True,
                    error=str(e),
                    needRestart=False,
                )
            except Exception as e:
                self._update_state(
                    status="error",
                    stage="error",
                    stageLabel="更新失败",
                    speedBps=0,
                    done=True,
                    error=str(e),
                    needRestart=False,
                )

        threading.Thread(target=_worker, name="sr-self-update", daemon=True).start()
        return {"ok": True, **self.get_status()}
