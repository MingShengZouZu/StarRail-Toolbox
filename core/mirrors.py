#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多源加速镜像管理与并发测速选优模块。"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import threading
import time
import urllib.error
import urllib.request

from core.paths import get_app_dir, get_resource_dir, get_toolbox_state_dir

USER_AGENT = "StarRail-Toolbox/0.1"


def _read_json(path: str):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _mirrors_cache_path() -> str:
    return os.path.join(get_toolbox_state_dir(), "mirrors_cache.json")


def _prefs_path() -> str:
    return os.path.join(get_toolbox_state_dir(), "mirror_prefs.json")


def load_mirrors_config(app_dir: str | None = None) -> dict:
    """加载 mirrors.json（支持远程热更新缓存，内置配置兜底）。"""
    root = os.path.abspath(app_dir or get_app_dir())
    res_root = get_resource_dir()
    base = (
        _read_json(os.path.join(root, "config", "mirrors.json"))
        or _read_json(os.path.join(res_root, "config", "mirrors.json"))
        or {
            "schema": "starrail-toolbox-mirrors-v1",
            "probeTimeoutSec": 4,
            "cacheTtlSec": 600,
            "probeTarget": "https://raw.githubusercontent.com/MingShengZouZu/StarRail-Toolbox/main/module.json",
            "sources": [
                {"id": "ghfast", "name": "GHFast 国内加速", "kind": "gh-proxy", "prefix": "https://ghfast.top/", "priority": 20, "enabled": True},
                {"id": "ghproxy-net", "name": "GHProxy 国内镜像", "kind": "gh-proxy", "prefix": "https://ghproxy.net/", "priority": 30, "enabled": True},
                {"id": "github-direct", "name": "GitHub 直连（兜底）", "kind": "direct", "prefix": "", "priority": 100, "enabled": True},
            ],
        }
    )
    if app_dir is None:
        cached = _read_json(_mirrors_cache_path())
        if cached and isinstance(cached.get("sources"), list):
            if str(cached.get("updatedAt") or "") > str(base.get("updatedAt") or ""):
                return cached
    return base


def build_mirror_url(source: dict, raw_url: str, repo: str = "", tag: str = "", asset: str = "") -> str:
    """根据镜像源类型将原始 GitHub Release URL 转换为可下载 URL。"""
    kind = str(source.get("kind") or "direct")
    if kind == "cdn-template":
        tpl = str(source.get("urlTemplate") or "").strip()
        if not tpl:
            return ""
        return tpl.format(repo=repo, tag=tag, asset=asset, url=raw_url)
    if kind == "gh-proxy":
        prefix = str(source.get("prefix") or "").strip()
        if not prefix:
            return ""
        if raw_url.startswith(("https://github.com/", "https://raw.githubusercontent.com/")):
            return prefix.rstrip("/") + "/" + raw_url
        return ""
    # direct 兜底
    return raw_url


class MirrorManager:
    """负责并发测速、缓存优选结果以及手动/自动镜像模式切换。"""

    def __init__(self, app_dir: str | None = None):
        self.app_dir = app_dir
        self._lock = threading.Lock()
        self._probe_results: dict[str, dict] = {}
        self._last_probed_at: float = 0.0
        self._selected_id: str = "auto"
        self._load_prefs()

    def _load_prefs(self):
        if self.app_dir is not None:
            return
        data = _read_json(_prefs_path())
        if data and isinstance(data.get("selectedId"), str):
            self._selected_id = data["selectedId"] or "auto"

    def _save_prefs(self):
        if self.app_dir is not None:
            return
        try:
            with open(_prefs_path(), "w", encoding="utf-8") as f:
                json.dump({"selectedId": self._selected_id}, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def select_mirror(self, mirror_id: str) -> str:
        with self._lock:
            self._selected_id = (mirror_id or "auto").strip() or "auto"
            self._save_prefs()
            return self._selected_id

    def get_selected(self) -> str:
        with self._lock:
            return self._selected_id

    def _probe_one(self, source: dict, target_url: str, timeout: float) -> dict:
        sid = str(source.get("id") or "")
        url = build_mirror_url(source, target_url)
        if not url:
            return {"id": sid, "ok": False, "latencyMs": -1, "error": "未配置地址"}
        t0 = time.perf_counter()
        # 优先使用 HEAD 探测；部分代理不接受 HEAD 时退回 Range: bytes=0-0
        for method, extra_headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
            req = urllib.request.Request(
                url,
                method=method,
                headers={"User-Agent": USER_AGENT, **extra_headers},
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    code = int(getattr(resp, "status", 200) or 200)
                    if 200 <= code < 400:
                        ms = int(round((time.perf_counter() - t0) * 1000))
                        return {"id": sid, "ok": True, "latencyMs": ms, "status": code, "error": ""}
            except urllib.error.HTTPError as e:
                if method == "HEAD" and e.code in (400, 403, 405):
                    continue
                return {"id": sid, "ok": False, "latencyMs": -1, "status": e.code, "error": f"HTTP {e.code}"}
            except Exception as e:
                return {"id": sid, "ok": False, "latencyMs": -1, "error": str(e)[:120]}
        return {"id": sid, "ok": False, "latencyMs": -1, "error": "探测失败"}

    def probe_all(self, target_url: str = "", force: bool = False) -> dict:
        cfg = load_mirrors_config(self.app_dir)
        ttl = float(cfg.get("cacheTtlSec") or 600)
        with self._lock:
            if not force and self._probe_results and (time.time() - self._last_probed_at) < ttl:
                return self.get_status()

        sources = [s for s in (cfg.get("sources") or []) if isinstance(s, dict) and s.get("enabled")]
        timeout = float(cfg.get("probeTimeoutSec") or 4)
        probe_url = target_url or str(cfg.get("probeTarget") or "https://github.com/")

        results: dict[str, dict] = {}
        if sources:
            with ThreadPoolExecutor(max_workers=min(6, len(sources))) as pool:
                futs = {pool.submit(self._probe_one, s, probe_url, timeout): s for s in sources}
                for fut in as_completed(futs):
                    res = fut.result()
                    results[res["id"]] = res

        with self._lock:
            self._probe_results = results
            self._last_probed_at = time.time()
            return self.get_status()

    def get_status(self) -> dict:
        cfg = load_mirrors_config(self.app_dir)
        sources = []
        for s in (cfg.get("sources") or []):
            if not isinstance(s, dict):
                continue
            sid = str(s.get("id") or "")
            pr = self._probe_results.get(sid) or {}
            sources.append({
                "id": sid,
                "name": s.get("name") or sid,
                "kind": s.get("kind") or "direct",
                "prefix": s.get("prefix") or "",
                "priority": int(s.get("priority") or 50),
                "enabled": bool(s.get("enabled")),
                "ok": pr.get("ok"),
                "latencyMs": pr.get("latencyMs", -1),
                "error": pr.get("error", ""),
            })
        best = self._pick_best_from_list(sources)
        return {
            "selectedId": self._selected_id,
            "bestId": best["id"] if best else "",
            "bestName": best["name"] if best else "",
            "bestLatencyMs": best["latencyMs"] if best else -1,
            "lastProbedAt": int(self._last_probed_at) if self._last_probed_at else 0,
            "sources": sources,
        }

    def _pick_best_from_list(self, sources: list[dict]) -> dict | None:
        enabled = [s for s in sources if s.get("enabled")]
        if not enabled:
            return None
        if self._selected_id != "auto":
            for s in enabled:
                if s["id"] == self._selected_id:
                    return s
        ok_sources = [s for s in enabled if s.get("ok") is True and s.get("latencyMs", -1) >= 0]
        if ok_sources:
            ok_sources.sort(key=lambda x: (x["latencyMs"], x["priority"]))
            return ok_sources[0]
        enabled.sort(key=lambda x: x["priority"])
        return enabled[0]

    def ordered_candidates(self, raw_url: str, repo: str = "", tag: str = "", asset: str = "") -> list[dict]:
        """返回按测速与用户偏好排序后的候选下载源列表 [{id, name, url}, ...]。"""
        cfg = load_mirrors_config(self.app_dir)
        sources = [s for s in (cfg.get("sources") or []) if isinstance(s, dict) and s.get("enabled")]
        with self._lock:
            selected = self._selected_id
            probes = dict(self._probe_results)

        def sort_key(s: dict):
            sid = str(s.get("id") or "")
            prio = int(s.get("priority") or 50)
            if selected != "auto" and sid == selected:
                return (0, 0, prio)
            pr = probes.get(sid)
            if pr and pr.get("ok") is True and pr.get("latencyMs", -1) >= 0:
                return (1, int(pr["latencyMs"]), prio)
            if pr and pr.get("ok") is False:
                return (3, 999999, prio)
            return (2, 0, prio)

        sources.sort(key=sort_key)
        out = []
        seen_urls = set()
        for s in sources:
            u = build_mirror_url(s, raw_url, repo=repo, tag=tag, asset=asset)
            if u and u not in seen_urls:
                seen_urls.add(u)
                out.append({"id": s.get("id") or "", "name": s.get("name") or "", "url": u})
        if raw_url and raw_url not in seen_urls:
            out.append({"id": "github-direct", "name": "GitHub 直连（兜底）", "url": raw_url})
        return out

    def refresh_remote_config(self, timeout: int = 8) -> dict:
        """热更新 mirrors.json 远程配置（走现有优选镜像加速）。"""
        cfg = load_mirrors_config(self.app_dir)
        remote_url = str(cfg.get("remoteUrl") or "").strip()
        if not remote_url:
            raise ValueError("未配置 remoteUrl")
        cands = self.ordered_candidates(remote_url)
        last_err = None
        for c in cands:
            try:
                req = urllib.request.Request(c["url"], headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
                    raise ValueError("远程 mirrors.json 格式无效")
                with open(_mirrors_cache_path(), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                return {"ok": True, "source": c["name"], "updatedAt": data.get("updatedAt") or ""}
            except Exception as e:
                last_err = e
        raise RuntimeError(f"刷新镜像表失败：{last_err}")
