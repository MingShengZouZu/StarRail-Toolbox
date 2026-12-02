#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRailCore 0 号纯数据底库三层分包检测与增量调度引擎（对齐 CONTRACT.md v2.3 §3）。

实现核心契约：
  1. 远端 manifest.json 仅拉取至临时/内存，严禁直接覆盖本地；
  2. 目标分包集合取已安装/目标模块 requires 并集 + 可选包；
  3. 仅对「本地 packs 缺失」「磁盘目录为空」或「sha256 变更」的分包执行下载；
  4. 逐包严格校验 size 与 sha256，防 zip-slip 安全解压至 <dataRoot>/data/；
  5. 全部目标包校验解压成功后，增量合并写入本地 <dataRoot>/data/manifest.json（原子 os.replace），
     绝不将未下载的分包写入本地 packs，避免后续安装其他模块时误判跳过。
"""
import hashlib
import json
import os
import tempfile
import urllib.error
import urllib.request
import zipfile

from core.downloader import compute_sha256, download_with_resume
from core.registry import fetch_latest_release, read_core_data_config

PACK_ORDER = ("core-meta", "icons-common", "art-hd")

PACK_META = {
    "core-meta": {
        "id": "core-meta",
        "name": "基础元数据（core-meta）",
        "desc": "全量角色、光锥、材料、遗器、行迹与曲线数据（data.json / data.js / trace-data.js / srdata.js）",
        "required": True,
    },
    "icons-common": {
        "id": "icons-common",
        "name": "通用图标包（icons-common）",
        "desc": "128×128 角色头像、材料、光锥、遗器与命途通用图标（assets/icon/）",
        "required": False,
    },
    "art-hd": {
        "id": "art-hd",
        "name": "高清立绘包（art-hd）",
        "desc": "高清角色立绘、半身像、光锥卡面与星空背景（assets/image/ & assets/bg/）",
        "required": False,
    },
}


def _has_any_file(directory: str) -> bool:
    if not directory or not os.path.isdir(directory):
        return False
    for _root, _dirs, files in os.walk(directory):
        if files:
            return True
    return False


def is_pack_disk_ready(data_dir: str, pack_id: str) -> bool:
    """校验分包对应的磁盘文件/目录是否实际非空（防空目录或被手动清理导致误判）。"""
    if not data_dir or not os.path.isdir(data_dir):
        return False
    if pack_id == "core-meta":
        p = os.path.join(data_dir, "data.json")
        return os.path.isfile(p) and os.path.getsize(p) > 0
    if pack_id == "icons-common":
        return _has_any_file(os.path.join(data_dir, "assets", "icon"))
    if pack_id == "art-hd":
        return _has_any_file(os.path.join(data_dir, "assets", "image"))
    return False


def read_local_manifest(data_dir: str) -> dict | None:
    if not data_dir:
        return None
    p = os.path.join(data_dir, "manifest.json")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def inspect_local_packs(data_dir: str) -> dict:
    """检查本地 <dataRoot>/data/manifest.json 与三层分包磁盘就绪状态。"""
    mf = read_local_manifest(data_dir)
    mf_packs = (mf.get("packs") if isinstance(mf, dict) else None) or {}
    if not isinstance(mf_packs, dict):
        mf_packs = {}

    packs: list[dict] = []
    for pid in PACK_ORDER:
        meta = PACK_META[pid]
        rec = mf_packs.get(pid) if isinstance(mf_packs.get(pid), dict) else None
        disk_ready = is_pack_disk_ready(data_dir, pid)
        recorded = rec is not None
        packs.append({
            "id": pid,
            "name": meta["name"],
            "desc": meta["desc"],
            "installed": bool(disk_ready),
            "manifestRecorded": recorded,
            "diskReady": disk_ready,
            "version": str(rec.get("version") or "") if rec else "",
            "sha256": str(rec.get("sha256") or "") if rec else "",
            "size": int(rec.get("size") or 0) if rec else 0,
            "asset": str(rec.get("asset") or f"{pid}.zip") if rec else f"{pid}.zip",
        })

    return {
        "schema": str(mf.get("schema") or "") if mf else "",
        "version": str(mf.get("version") or "") if mf else "",
        "gameVersion": str(mf.get("gameVersion") or "") if mf else "",
        "updatedAt": str(mf.get("updatedAt") or "") if mf else "",
        "manifestExists": mf is not None,
        "packs": packs,
    }


def compute_required_packs(modules: list[dict], extra_packs: list[str] | None = None) -> list[str]:
    """根据已安装（或指定）模块的 requires 字段求三层分包并集。"""
    wanted: set[str] = set()
    for m in modules or []:
        if not isinstance(m, dict):
            continue
        for req in m.get("requires") or []:
            if isinstance(req, str) and req in PACK_ORDER:
                wanted.add(req)
    for pid in extra_packs or []:
        if isinstance(pid, str) and pid in PACK_ORDER:
            wanted.add(pid)
    # 若没有任何模块声明，至少包含 core-meta
    if not wanted:
        wanted.add("core-meta")
    return [pid for pid in PACK_ORDER if pid in wanted]


def plan_pack_sync(data_dir: str, remote_manifest: dict, target_packs: list[str]) -> list[dict]:
    """比对本地 manifest.json 与磁盘目录，筛出需要下载/更新的分包列表。"""
    local_mf = read_local_manifest(data_dir)
    local_packs = (local_mf.get("packs") if isinstance(local_mf, dict) else None) or {}
    if not isinstance(local_packs, dict):
        local_packs = {}

    remote_packs = (remote_manifest.get("packs") if isinstance(remote_manifest, dict) else None) or {}
    needed: list[dict] = []

    for pid in PACK_ORDER:
        if pid not in target_packs:
            continue
        r_rec = remote_packs.get(pid)
        if not isinstance(r_rec, dict):
            continue
        l_rec = local_packs.get(pid) if isinstance(local_packs.get(pid), dict) else None
        disk_ready = is_pack_disk_ready(data_dir, pid)
        r_sha = str(r_rec.get("sha256") or "").lower().strip()
        l_sha = str(l_rec.get("sha256") or "").lower().strip() if l_rec else ""

        reason = ""
        if l_rec is None:
            reason = "missing"
        elif not disk_ready:
            reason = "empty-dir"
        elif r_sha and l_sha != r_sha:
            reason = "updated"

        if reason:
            needed.append({
                "id": pid,
                "reason": reason,
                "asset": str(r_rec.get("asset") or f"{pid}.zip"),
                "sha256": r_sha,
                "size": int(r_rec.get("size") or 0),
                "version": str(r_rec.get("version") or remote_manifest.get("version") or ""),
            })
    return needed


def merge_local_manifest(data_dir: str, remote_manifest: dict, synced_pack_ids: list[str]) -> dict:
    """增量合并写入本地 <dataRoot>/data/manifest.json（§3.3 第 6 步强制约束）。

    仅将本机实际已校验并解压落盘的分包写入本地 packs，同时保留既有且磁盘仍非空的分包，
    绝不把未下载的分包写入本地 packs。
    """
    os.makedirs(data_dir, exist_ok=True)
    existing = read_local_manifest(data_dir) or {}
    existing_packs = existing.get("packs") if isinstance(existing.get("packs"), dict) else {}
    remote_packs = remote_manifest.get("packs") if isinstance(remote_manifest.get("packs"), dict) else {}

    merged_packs: dict[str, dict] = {}
    # 1. 保留原先已记录且磁盘依然非空的分包
    for pid, rec in existing_packs.items():
        if pid in PACK_ORDER and isinstance(rec, dict) and is_pack_disk_ready(data_dir, pid):
            merged_packs[pid] = dict(rec)
    # 2. 合并本次新校验解压落盘的分包
    for pid in synced_pack_ids:
        if pid in PACK_ORDER and isinstance(remote_packs.get(pid), dict):
            merged_packs[pid] = dict(remote_packs[pid])

    merged = {
        "schema": str(remote_manifest.get("schema") or "starrail-core-v1"),
        "version": str(remote_manifest.get("version") or existing.get("version") or ""),
        "gameVersion": str(remote_manifest.get("gameVersion") or existing.get("gameVersion") or ""),
        "updatedAt": str(remote_manifest.get("updatedAt") or existing.get("updatedAt") or ""),
        "packs": merged_packs,
    }

    target = os.path.join(data_dir, "manifest.json")
    tmp = f"{target}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    os.replace(tmp, target)
    return merged


def _safe_extract_zip(zip_path: str, dest_dir: str) -> None:
    """防 zip-slip 路径穿越的安全解压至 dest_dir。"""
    dest_abs = os.path.abspath(dest_dir)
    os.makedirs(dest_abs, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            rel = info.filename.replace("\\", "/")
            if not rel or rel.startswith("/") or ".." in rel.split("/"):
                raise ValueError(f"压缩包包含非法路径：{info.filename}")
            out_path = os.path.abspath(os.path.join(dest_abs, *rel.split("/")))
            if os.path.commonpath([dest_abs, out_path]) != dest_abs:
                raise ValueError(f"检测到路径穿越：{info.filename}")
        zf.extractall(dest_abs)


def _build_candidates(raw_url: str, core_cfg: dict, mirror_mgr=None) -> list[dict]:
    if mirror_mgr is not None and hasattr(mirror_mgr, "build_candidate_urls"):
        return mirror_mgr.build_candidate_urls(raw_url)
    cands = []
    for i, prefix in enumerate(core_cfg.get("mirrors") or [""]):
        p = str(prefix or "")
        url = (p + raw_url) if p else raw_url
        cands.append({"id": f"m{i}", "name": p or "GitHub 直连", "url": url})
    return cands


def fetch_remote_manifest(
    app_dir: str | None = None,
    mirror_mgr=None,
    timeout: float = 12.0,
) -> dict:
    """从 MingShengZouZu/StarRailCore 最新 Release 拉取远端 manifest.json 与资产下载表。"""
    core_cfg = read_core_data_config(app_dir)
    repo = core_cfg["repo"]
    manifest_asset = core_cfg["manifestAsset"]

    rel = fetch_latest_release(repo, timeout=timeout)
    if not rel or not rel.get("assets"):
        raise RuntimeError(f"无法获取 {repo} 的最新 Release 信息，请检查网络或代理设置")

    assets_map: dict[str, str] = {}
    for a in rel.get("assets") or []:
        name = str(a.get("name") or "")
        url = str(a.get("browser_download_url") or a.get("url") or "")
        if name and url:
            assets_map[name] = url

    mf_url = assets_map.get(manifest_asset)
    if not mf_url:
        raise RuntimeError(f"{repo} 最新 Release 缺少 {manifest_asset} 清单资产")

    candidates = _build_candidates(mf_url, core_cfg, mirror_mgr=mirror_mgr)

    with tempfile.TemporaryDirectory(prefix="sr_core_mf_") as tmpdir:
        tmp_mf = os.path.join(tmpdir, "manifest.json")
        download_with_resume(
            candidates=candidates,
            dest_path=tmp_mf,
            expected_sha256="",
            timeout=int(timeout),
        )
        with open(tmp_mf, encoding="utf-8") as f:
            manifest = json.load(f)

    if not isinstance(manifest, dict) or not isinstance(manifest.get("packs"), dict):
        raise ValueError("远端 manifest.json 格式无效（缺少 packs 字段）")

    return {
        "repo": repo,
        "releaseTag": str(rel.get("tag_name") or rel.get("tag") or ""),
        "manifest": manifest,
        "assets": assets_map,
    }


def sync_core_packs(
    data_dir: str,
    target_packs: list[str],
    app_dir: str | None = None,
    mirror_mgr=None,
    progress_cb=None,
    cancel_event=None,
) -> dict:
    """执行 CONTRACT.md §3.3 完整 6 步增量同步与校验落盘。"""
    if progress_cb:
        progress_cb({
            "stage": "connecting",
            "stageLabel": "正在拉取 StarRailCore 远端清单…",
            "percent": 2.0,
            "downloadedBytes": 0,
            "totalBytes": 0,
            "speedBps": 0,
            "mirror": "",
        })

    remote = fetch_remote_manifest(app_dir=app_dir, mirror_mgr=mirror_mgr)
    remote_mf = remote["manifest"]
    assets_map = remote["assets"]

    needed = plan_pack_sync(data_dir, remote_mf, target_packs)
    if not needed:
        if progress_cb:
            progress_cb({
                "stage": "done",
                "stageLabel": "共享底库已是最新，无需下载",
                "percent": 100.0,
                "downloadedBytes": 0,
                "totalBytes": 0,
                "speedBps": 0,
                "mirror": "",
            })
        return {
            "ok": True,
            "upToDate": True,
            "version": str(remote_mf.get("version") or ""),
            "synced": [],
            "dataDir": data_dir,
        }

    core_cfg = read_core_data_config(app_dir)

    synced_ids: list[str] = []
    total_packs = len(needed)

    with tempfile.TemporaryDirectory(prefix="sr_core_sync_") as tmpdir:
        for idx, pack in enumerate(needed):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("用户已取消同步")
            pid = pack["id"]
            asset_name = pack["asset"]
            pack_seq = f"({idx + 1}/{total_packs})"
            raw_url = assets_map.get(asset_name)
            if not raw_url:
                raise RuntimeError(f"StarRailCore Release 缺少分包资产：{asset_name}")

            dest_zip = os.path.join(tmpdir, asset_name)
            base_pct = 5.0 + (idx / total_packs) * 85.0
            span_pct = 85.0 / total_packs

            def _sub_cb(**ev):
                if not progress_cb:
                    return
                dl_done = int(ev.get("downloadedBytes", ev.get("dlDone", 0)) or 0)
                dl_total = int(ev.get("totalBytes", ev.get("dlTotal", pack["size"])) or pack["size"] or 0)
                sub_p = float(ev.get("percent") or 0.0)
                if sub_p <= 0 and dl_total > 0:
                    sub_p = min(100.0, (dl_done / dl_total) * 100.0)
                pct = round(min(95.0, base_pct + (sub_p * span_pct / 100.0)), 1)
                st = str(ev.get("stage") or "downloading")
                if st == "connecting":
                    lbl = f"正在连接镜像拉取 {asset_name} {pack_seq}"
                elif st == "verifying":
                    lbl = f"正在校验 {asset_name} {pack_seq}"
                else:
                    lbl = f"正在下载 {asset_name} {pack_seq}"
                progress_cb({
                    "stage": st,
                    "stageLabel": lbl,
                    "percent": pct,
                    "downloadedBytes": dl_done,
                    "totalBytes": dl_total,
                    "speedBps": int(ev.get("speedBps") or 0),
                    "mirror": str(ev.get("mirror") or ev.get("mirrorName") or ""),
                })

            dl_res = download_with_resume(
                candidates=_build_candidates(raw_url, core_cfg, mirror_mgr=mirror_mgr),
                dest_path=dest_zip,
                expected_size=pack["size"],
                expected_sha256=pack["sha256"],
                progress_cb=_sub_cb,
                cancel_event=cancel_event,
            )

            # 强制校验 size 与 sha256（§3.3 第 4 步）
            if progress_cb:
                progress_cb({
                    "stage": "verifying",
                    "stageLabel": f"正在校验 {asset_name} {pack_seq}",
                    "percent": round(min(95.0, base_pct + span_pct), 1),
                    "downloadedBytes": pack["size"] or os.path.getsize(dest_zip),
                    "totalBytes": pack["size"] or os.path.getsize(dest_zip),
                    "speedBps": 0,
                    "mirror": str(dl_res.get("mirror") or ""),
                })
            actual_size = os.path.getsize(dest_zip)
            if pack["size"] > 0 and actual_size != pack["size"]:
                raise ValueError(
                    f"分包 {pid} 体积校验失败：期望 {pack['size']} B，实际 {actual_size} B"
                )
            if pack["sha256"]:
                actual_sha = compute_sha256(dest_zip).lower()
                if actual_sha != pack["sha256"].lower():
                    raise ValueError(f"分包 {pid} SHA256 校验失败")

            if progress_cb:
                progress_cb({
                    "stage": "extracting",
                    "stageLabel": f"正在解压 {asset_name} {pack_seq}",
                    "percent": round(min(96.0, base_pct + span_pct), 1),
                    "downloadedBytes": actual_size,
                    "totalBytes": pack["size"] or actual_size,
                    "speedBps": 0,
                    "mirror": str(dl_res.get("mirror") or ""),
                })
            _safe_extract_zip(dest_zip, data_dir)
            synced_ids.append(pid)

    merged = merge_local_manifest(data_dir, remote_mf, synced_ids)
    if progress_cb:
        progress_cb({
            "stage": "done",
            "stageLabel": f"底库同步完成（v{merged.get('version')}）",
            "percent": 100.0,
            "speedBps": 0,
        })

    return {
        "ok": True,
        "upToDate": False,
        "version": str(merged.get("version") or ""),
        "synced": synced_ids,
        "dataDir": data_dir,
    }
