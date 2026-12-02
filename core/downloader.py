#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可靠下载引擎：Range 断点续传、失败自动切源、SHA256 校验与异步任务队列。"""
import fnmatch
import hashlib
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid

from core.paths import get_downloads_dir

USER_AGENT = "StarRailToolbox/0.1"
CHUNK_SIZE = 65536
SHA256_RE = re.compile(r"\b([a-fA-F0-9]{64})\b")


def compute_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def verify_sha256(file_path: str, expected_hex: str) -> bool:
    exp = (expected_hex or "").strip().lower()
    if not exp:
        return True
    return compute_sha256(file_path) == exp


def pick_release_assets(
    rel: dict,
    asset_pattern: str = "",
    checksum_pattern: str = "*.sha256",
    patch_pattern: str = "",
    prefer_patch: bool = False,
) -> dict:
    """从 GitHub Release 中挑选模块包与可选的 SHA256 校验文件（支持双包策略：完整包 / 增量补丁包）。"""
    assets = rel.get("assets") or []
    dl_url, asset_name, expected_size, is_patch = "", "", 0, False

    if prefer_patch and patch_pattern:
        for a in assets:
            nm = a.get("name") or ""
            if fnmatch.fnmatch(nm.lower(), patch_pattern.lower()):
                dl_url = a.get("browser_download_url") or ""
                asset_name = nm
                expected_size = int(a.get("size") or 0)
                is_patch = True
                break

    if not dl_url and asset_pattern:
        for a in assets:
            nm = a.get("name") or ""
            if fnmatch.fnmatch(nm.lower(), asset_pattern.lower()):
                dl_url = a.get("browser_download_url") or ""
                asset_name = nm
                expected_size = int(a.get("size") or 0)
                break
    if not dl_url:
        for a in assets:
            nm = a.get("name") or ""
            if nm.lower().endswith(".zip") and "-app-patch" not in nm.lower():
                dl_url = a.get("browser_download_url") or ""
                asset_name = nm
                expected_size = int(a.get("size") or 0)
                break
    if not dl_url:
        for a in assets:
            nm = a.get("name") or ""
            if nm.lower().endswith(".zip"):
                dl_url = a.get("browser_download_url") or ""
                asset_name = nm
                expected_size = int(a.get("size") or 0)
                break
    if not dl_url:
        zipball = rel.get("zipball_url") or ""
        if zipball:
            tag = rel.get("tag_name") or "latest"
            dl_url, asset_name, expected_size = zipball, f"source-{tag}.zip", 0

    checksum_url = ""
    if checksum_pattern:
        for a in assets:
            nm = (a.get("name") or "").lower()
            if fnmatch.fnmatch(nm, checksum_pattern.lower()) or nm in ("checksums.txt", "sha256sums.txt"):
                checksum_url = a.get("browser_download_url") or ""
                break

    return {
        "url": dl_url,
        "name": asset_name,
        "size": expected_size,
        "isPatch": is_patch,
        "checksumUrl": checksum_url,
        "tag": str(rel.get("tag_name") or ""),
    }


def fetch_expected_sha256(candidates: list[dict], asset_name: str = "", timeout: int = 10) -> str:
    """尝试从 Release 附带的 .sha256 / checksums.txt 中解析目标文件的 SHA256。"""
    for c in candidates:
        try:
            req = urllib.request.Request(c["url"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                text = resp.read(65536).decode("utf-8", errors="replace")
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if asset_name:
                for ln in lines:
                    if asset_name.lower() in ln.lower():
                        m = SHA256_RE.search(ln)
                        if m:
                            return m.group(1).lower()
            for ln in lines:
                m = SHA256_RE.search(ln)
                if m:
                    return m.group(1).lower()
        except Exception:
            continue
    return ""


def download_with_resume(
    candidates: list[dict],
    dest_path: str,
    expected_size: int = 0,
    expected_sha256: str = "",
    max_bytes: int = 512 * 1024 * 1024,
    timeout: int = 25,
    cancel_event: threading.Event | None = None,
    progress_cb=None,
) -> dict:
    """带 Range 断点续传与失败自动切源的下载函数。

    临时文件写入 ``dest_path + ".part"``，下载并校验通过后再原子重命名为 ``dest_path``。
    """
    if not candidates:
        raise ValueError("无可用的下载候选源")

    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    part_path = dest_path + ".part"
    last_err = None

    def emit(**kw):
        if progress_cb:
            try:
                progress_cb(**kw)
            except Exception:
                pass

    for idx, cand in enumerate(candidates):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("下载已取消")

        url = cand["url"]
        mirror_name = cand.get("name") or cand.get("id") or "direct"
        existing = os.path.getsize(part_path) if os.path.isfile(part_path) else 0
        if expected_size and existing > expected_size:
            os.remove(part_path)
            existing = 0

        headers = {"User-Agent": USER_AGENT}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"

        emit(
            stage="connecting",
            stageLabel=f"正在连接镜像 {mirror_name}…",
            mirror=mirror_name,
            mirrorIndex=idx + 1,
            mirrorTotal=len(candidates),
            percent=round((existing / expected_size) * 100.0, 1) if expected_size > 0 else 0.0,
            downloadedBytes=existing,
            totalBytes=expected_size,
            dlDone=existing,
            dlTotal=expected_size,
            speedBps=0,
        )

        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                if existing > 0 and status == 206:
                    mode = "ab"
                    cl = int(resp.headers.get("Content-Length") or 0)
                    total = (existing + cl) if cl > 0 else expected_size
                    done = existing
                else:
                    # 服务端不支持 Range 或返回 200，从头写入
                    mode = "wb"
                    cl = int(resp.headers.get("Content-Length") or 0)
                    total = cl or expected_size
                    done = 0

                if total and total > max_bytes:
                    raise ValueError(f"下载体积 {total} 字节超出上限 {max_bytes}")

                emit(
                    stage="downloading",
                    mirror=mirror_name,
                    percent=round((done / total) * 100.0, 1) if total > 0 else 0.0,
                    downloadedBytes=done,
                    totalBytes=total,
                    dlDone=done,
                    dlTotal=total,
                    speedBps=0,
                )

                t_window = time.perf_counter()
                bytes_window = 0
                speed_bps = 0.0

                with open(part_path, mode) as out:
                    while True:
                        if cancel_event and cancel_event.is_set():
                            raise InterruptedError("下载已取消")
                        chunk = resp.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        out.write(chunk)
                        n = len(chunk)
                        done += n
                        bytes_window += n
                        if done > max_bytes:
                            raise ValueError("下载体积超出允许上限")
                        now = time.perf_counter()
                        dt = now - t_window
                        if dt >= 0.25:
                            speed_bps = bytes_window / dt
                            t_window = now
                            bytes_window = 0
                            pct = round(min(100.0, (done / total) * 100.0), 1) if total > 0 else 0.0
                            emit(
                                stage="downloading",
                                mirror=mirror_name,
                                percent=pct,
                                downloadedBytes=done,
                                totalBytes=total,
                                dlDone=done,
                                dlTotal=total,
                                speedBps=int(speed_bps),
                            )

                final_total = total or done
                emit(
                    stage="downloading",
                    mirror=mirror_name,
                    percent=100.0 if final_total > 0 else 0.0,
                    downloadedBytes=done,
                    totalBytes=final_total,
                    dlDone=done,
                    dlTotal=final_total,
                    speedBps=int(speed_bps),
                )

            if expected_sha256:
                emit(
                    stage="verifying",
                    mirror=mirror_name,
                    stageLabel="正在进行 SHA256 完整性校验…",
                    speedBps=0,
                )
                actual = compute_sha256(part_path)
                if actual != expected_sha256.strip().lower():
                    # 校验失败删除损坏的 .part 再切下一个源重试
                    try:
                        os.remove(part_path)
                    except OSError:
                        pass
                    raise ValueError(f"SHA256 校验失败（期望 {expected_sha256[:12]}…，实际 {actual[:12]}…）")

            os.replace(part_path, dest_path)
            return {
                "path": dest_path,
                "size": os.path.getsize(dest_path),
                "mirror": mirror_name,
                "sha256": compute_sha256(dest_path) if expected_sha256 else "",
            }
        except InterruptedError:
            raise
        except Exception as e:
            last_err = e
            continue

    raise RuntimeError(f"所有镜像源均下载失败：{last_err}")


_STAGE_ALIASES = {
    "init": "connecting",
    "queued": "connecting",
    "check": "connecting",
    "probe": "connecting",
    "probing": "connecting",
    "manifest": "connecting",
    "fetching-release": "connecting",
    "download": "downloading",
    "verify": "verifying",
    "extract": "extracting",
    "failed": "error",
}


class TaskManager:
    """管理后台下载/安装任务，遵循 CONTRACT.md §5.4 统一进度 JSON 契约供前端轮询与取消。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: dict[str, dict] = {}
        self._cancels: dict[str, threading.Event] = {}

    def create_task(self, mod_id: str, mod_name: str, action: str = "install") -> tuple[str, threading.Event]:
        tid = uuid.uuid4().hex[:12]
        ev = threading.Event()
        now = time.time()
        task = {
            "id": tid,
            "moduleId": mod_id,
            "moduleName": mod_name,
            "action": action,
            "status": "running",
            "stage": "connecting",
            "stageLabel": "正在连接镜像…",
            "percent": 0.0,
            "downloadedBytes": 0,
            "totalBytes": 0,
            "speedBps": 0,
            "mirror": "",
            "done": False,
            "error": None,
            "result": None,
            "createdAt": now,
            "updatedAt": now,
        }
        with self._lock:
            self._tasks[tid] = task
            self._cancels[tid] = ev
        return tid, ev

    def update(self, task_id: str, **fields):
        with self._lock:
            t = self._tasks.get(task_id)
            if not t:
                return
            # 归一化历史字段名到 §5.4 标准契约
            if "phase" in fields and "stage" not in fields:
                fields["stage"] = fields.pop("phase")
            else:
                fields.pop("phase", None)
            if "dlDone" in fields and "downloadedBytes" not in fields:
                fields["downloadedBytes"] = fields.pop("dlDone")
            else:
                fields.pop("dlDone", None)
            if "dlTotal" in fields and "totalBytes" not in fields:
                fields["totalBytes"] = fields.pop("dlTotal")
            else:
                fields.pop("dlTotal", None)
            if "mirrorName" in fields and "mirror" not in fields:
                fields["mirror"] = fields.pop("mirrorName")
            else:
                fields.pop("mirrorName", None)
            if "message" in fields and not fields.get("stageLabel"):
                fields["stageLabel"] = fields.pop("message")
            else:
                fields.pop("message", None)

            if "stage" in fields and isinstance(fields["stage"], str):
                raw_st = fields["stage"].strip().lower()
                fields["stage"] = _STAGE_ALIASES.get(raw_st, raw_st or "connecting")

            explicit_pct = fields.pop("percent", None)
            for k, v in fields.items():
                if v is not None or k == "error":
                    t[k] = v

            if explicit_pct is not None:
                t["percent"] = round(max(0.0, min(100.0, float(explicit_pct))), 1)
            elif t.get("totalBytes", 0) > 0:
                t["percent"] = round(min(100.0, (float(t.get("downloadedBytes", 0)) / float(t["totalBytes"])) * 100.0), 1)

            t["updatedAt"] = time.time()

    def finish(self, task_id: str, result: dict):
        self.update(
            task_id,
            status="done",
            stage="done",
            stageLabel="完成",
            percent=100.0,
            done=True,
            error=None,
            result=result,
            speedBps=0,
        )

    def fail(self, task_id: str, error: str, cancelled: bool = False):
        self.update(
            task_id,
            status="cancelled" if cancelled else "error",
            stage="cancelled" if cancelled else "error",
            stageLabel="已取消（已保留断点）" if cancelled else "失败",
            done=True,
            error=str(error or "未知错误"),
            speedBps=0,
        )

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            ev = self._cancels.get(task_id)
            if not ev:
                return False
            ev.set()
            return True

    def list_tasks(self) -> list[dict]:
        with self._lock:
            items = list(self._tasks.values())
        items.sort(key=lambda x: x["createdAt"], reverse=True)
        return items[:30]

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for t in self._tasks.values() if t["status"] == "running")


def download_path_for(mod_id: str, tag: str, asset_name: str) -> str:
    safe_tag = re.sub(r"[^a-zA-Z0-9._-]+", "_", tag or "latest")
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", asset_name or f"{mod_id}.zip")
    return os.path.join(get_downloads_dir(), f"{mod_id}-{safe_tag}-{safe_name}")
