#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模块原子安装器：ZIP 校验与原子解压、本地导入、GitHub 多源安装、.git 开发态保护与安全卸载。"""
import json
import os
import shutil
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
from core.registry import (
    fetch_latest_release,
    install_target_dir,
    is_dev_git_dir,
    is_valid_id,
    locate_installed,
    read_registry,
)

DEFAULT_MAX_ZIP_MB = 500


def _find_manifest_in_zip(zf: zipfile.ZipFile):
    """在 ZIP 中查找 module.json（支持顶层或单层子目录包裹），返回 (prefix, manifest_dict)。"""
    candidates = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        norm = info.filename.replace("\\", "/").lstrip("/")
        parts = [p for p in norm.split("/") if p]
        if not parts or ".." in parts:
            continue
        if parts[-1] == "module.json" and len(parts) <= 2:
            candidates.append((len(parts), "" if len(parts) == 1 else parts[0] + "/", info))
    if not candidates:
        return None, None
    candidates.sort(key=lambda x: x[0])
    _, prefix, info = candidates[0]
    try:
        mf = json.loads(zf.read(info).decode("utf-8"))
    except Exception:
        return None, None
    if not isinstance(mf, dict):
        return None, None
    return prefix, mf


def _detect_single_top_prefix(zf: zipfile.ZipFile) -> str:
    """当 ZIP 无 module.json 但全部文件位于同一顶层目录时，剥离该顶层目录。"""
    top_dirs = set()
    for info in zf.infolist():
        norm = info.filename.replace("\\", "/").lstrip("/")
        parts = [p for p in norm.split("/") if p]
        if not parts or ".." in parts:
            continue
        if len(parts) == 1 and not info.is_dir():
            return ""
        top_dirs.add(parts[0])
    if len(top_dirs) == 1:
        return next(iter(top_dirs)) + "/"
    return ""


def _validate_extracted_module(staging_dir: str, mf: dict):
    """按模块类型校验必要入口文件。"""
    mod_type = str(mf.get("type") or "standalone-app")
    if mod_type == "web-module":
        entry = mf.get("entry")
        if not isinstance(entry, dict) or not (entry.get("js") or entry.get("css")):
            raise ValueError("web-module 的 module.json 缺少有效的 entry 定义")
        for k in ("js", "css"):
            for frel in (entry.get(k) or []):
                if not os.path.isfile(os.path.join(staging_dir, frel)):
                    raise ValueError(f"安装包缺少入口文件：{frel}")
    elif mod_type == "standalone-app":
        exe = str(mf.get("exe") or "").strip()
        launcher = str(mf.get("launcher") or "").strip()
        if exe or launcher:
            has_exe = bool(exe and os.path.isfile(os.path.join(staging_dir, exe)))
            has_launcher = bool(launcher and os.path.isfile(os.path.join(staging_dir, launcher)))
            if not has_exe and not has_launcher:
                raise ValueError(f"安装包缺少启动入口（{exe or launcher}）")


def install_from_zip(
    mod_id: str,
    zip_path: str,
    app_dir: str | None = None,
    max_mb: int = DEFAULT_MAX_ZIP_MB,
) -> dict:
    """校验并将模块 ZIP 原子安装到平级目录（含 .git 开发态强保护与失败回滚）。"""
    if not is_valid_id(mod_id):
        raise ValueError(f"非法模块 ID：{mod_id}")
    if not os.path.isfile(zip_path):
        raise FileNotFoundError("安装包文件不存在")
    max_bytes = max(1, int(max_mb)) * 1024 * 1024
    if os.path.getsize(zip_path) > max_bytes:
        raise ValueError(f"安装包体积超过上限（{max_mb} MB）")

    root = os.path.abspath(app_dir or get_app_dir())
    # 若已定位到开发态目录（含别名目录如 StarRail MagicData），先做防覆盖检查
    existing_dir, _, _ = locate_installed(mod_id, app_dir=root)
    if existing_dir and is_dev_git_dir(existing_dir):
        raise RuntimeError(f"检测到开发源码仓库（含 .git）：{existing_dir}，已阻止覆盖以防丢失代码")

    target = install_target_dir(mod_id, root)
    if is_dev_git_dir(target):
        raise RuntimeError(f"检测到开发源码仓库（含 .git）：{target}，已阻止覆盖以防丢失代码")

    with zipfile.ZipFile(zip_path, "r") as zf:
        prefix, mf = _find_manifest_in_zip(zf)
        if mf is None:
            # 兼容尚未内置 module.json 的生态包，自动剥离单层目录
            prefix = _detect_single_top_prefix(zf)
            reg_item = next((m for m in read_registry(root) if m["id"] == mod_id), {})
            if not reg_item:
                raise ValueError("安装包缺少有效的 module.json")
            mf = {
                "id": mod_id,
                "name": reg_item.get("name") or mod_id,
                "version": "0.0.0",
                "type": reg_item.get("type") or "standalone-app",
            }
        else:
            mf_id = str(mf.get("id") or "").strip()
            if mf_id and mf_id != mod_id:
                raise ValueError(f"模块 ID 不匹配：期望 {mod_id}，包内声明为 {mf_id}")

        os.makedirs(os.path.dirname(target), exist_ok=True)
        staging = f"{target}.staging-{int(time.time() * 1000)}"
        if os.path.exists(staging):
            shutil.rmtree(staging, ignore_errors=True)
        os.makedirs(staging, exist_ok=True)

        extracted = 0
        try:
            staging_abs = os.path.abspath(staging)
            for info in zf.infolist():
                if info.is_dir():
                    continue
                norm = info.filename.replace("\\", "/").lstrip("/")
                if prefix:
                    if not norm.startswith(prefix):
                        continue
                    rel = norm[len(prefix):]
                else:
                    rel = norm
                rel = rel.lstrip("/")
                parts = [p for p in rel.split("/") if p]
                if not parts or ".." in parts:
                    continue
                if any(p == ".git" for p in parts):
                    continue
                dest = os.path.abspath(os.path.join(staging_abs, *parts))
                if os.path.commonpath([staging_abs, dest]) != staging_abs:
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(info, "r") as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                extracted += 1

            if extracted == 0:
                raise ValueError("安装包为空或结构无效")

            _validate_extracted_module(staging_abs, mf)

            backup = target + ".bak"
            if os.path.exists(backup):
                shutil.rmtree(backup, ignore_errors=True)
            if os.path.exists(target):
                os.replace(target, backup)
            try:
                os.replace(staging_abs, target)
            except Exception:
                if os.path.exists(backup) and not os.path.exists(target):
                    os.replace(backup, target)
                raise
            finally:
                if os.path.exists(backup):
                    shutil.rmtree(backup, ignore_errors=True)
        except Exception:
            if os.path.exists(staging):
                shutil.rmtree(staging, ignore_errors=True)
            raise

    return {
        "ok": True,
        "id": mod_id,
        "name": str(mf.get("name") or mod_id),
        "version": str(mf.get("version") or "0.0.0"),
        "targetDir": target,
        "files": extracted,
        "installedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def apply_patch_zip(
    mod_id: str,
    zip_path: str,
    app_dir: str | None = None,
    max_mb: int = DEFAULT_MAX_ZIP_MB,
) -> dict:
    """将轻量增量补丁包（*-app-patch.zip）覆盖写入已安装模块目录，绝不删除运行时与本地数据。"""
    if not is_valid_id(mod_id):
        raise ValueError(f"非法模块 ID：{mod_id}")
    if not os.path.isfile(zip_path):
        raise FileNotFoundError("补丁包文件不存在")
    if os.path.getsize(zip_path) > max(1, int(max_mb)) * 1024 * 1024:
        raise ValueError(f"补丁包体积超过上限（{max_mb} MB）")

    root = os.path.abspath(app_dir or get_app_dir())
    target, _, _ = locate_installed(mod_id, app_dir=root)
    if not target or not os.path.isdir(target):
        raise FileNotFoundError(f"模块 {mod_id} 尚未安装，无法应用增量补丁")
    if is_dev_git_dir(target):
        raise RuntimeError(f"检测到开发源码仓库（含 .git）：{target}，已阻止补丁覆盖")

    target_abs = os.path.abspath(target)
    updated = 0
    version = ""
    with zipfile.ZipFile(zip_path, "r") as zf:
        prefix, mf = _find_manifest_in_zip(zf)
        if mf is None:
            prefix = _detect_single_top_prefix(zf)
        else:
            mf_id = str(mf.get("id") or "").strip()
            if mf_id and mf_id != mod_id:
                raise ValueError(f"模块 ID 不匹配：期望 {mod_id}，补丁包声明为 {mf_id}")
            version = str(mf.get("version") or "")

        for info in zf.infolist():
            if info.is_dir():
                continue
            norm = info.filename.replace("\\", "/").lstrip("/")
            if prefix:
                if not norm.startswith(prefix):
                    continue
                rel = norm[len(prefix):]
            else:
                rel = norm
            rel = rel.lstrip("/")
            parts = [p for p in rel.split("/") if p]
            if not parts or ".." in parts or any(p == ".git" for p in parts):
                continue
            # 保护用户数据与缓存子目录不被补丁覆写
            if parts[0].lower() in ("data", "user", "cache", "logs"):
                continue
            dest = os.path.abspath(os.path.join(target_abs, *parts))
            if os.path.commonpath([target_abs, dest]) != target_abs:
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp_dest = dest + ".patch.tmp"
            with zf.open(info, "r") as src, open(tmp_dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            os.replace(tmp_dest, dest)
            updated += 1

    if updated == 0:
        raise ValueError("补丁包中未包含可更新的文件")
    return {
        "ok": True,
        "id": mod_id,
        "version": version,
        "targetDir": target_abs,
        "files": updated,
        "patchApplied": True,
        "installedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def install_from_github(
    mod_id: str,
    mirror_mgr: MirrorManager,
    app_dir: str | None = None,
    cancel_event=None,
    progress_cb=None,
) -> dict:
    """从 GitHub Release 多源测速下载、断点续传、SHA256 校验并原子安装/增量更新模块。"""
    def emit(**kw):
        if progress_cb:
            try:
                progress_cb(**kw)
            except Exception:
                pass

    root = os.path.abspath(app_dir or get_app_dir())
    reg_item = next((m for m in read_registry(root) if m["id"] == mod_id), None)
    if not reg_item:
        raise ValueError(f"注册表中未找到模块：{mod_id}")
    if reg_item.get("status") == "planned":
        raise RuntimeError(f"模块 {reg_item.get('name') or mod_id} 仍在规划中，暂未发布")

    existing_dir, _, _ = locate_installed(mod_id, reg_item, root)
    if existing_dir and is_dev_git_dir(existing_dir):
        raise RuntimeError(f"检测到本地开发仓库（含 .git）：{existing_dir}，请改用 git pull 更新")

    repo = (reg_item.get("repo") or "").strip().strip("/")
    if not repo or "/" not in repo:
        raise ValueError(f"模块 {mod_id} 未配置 GitHub 仓库")

    emit(stage="connecting", stageLabel=f"查询 {repo} 最新发布版本…", percent=0.0)
    rel = fetch_latest_release(repo)
    if not rel:
        raise RuntimeError(f"仓库 {repo} 暂无可用的正式 Release 或无法访问 GitHub API")

    already_installed = bool(existing_dir and os.path.isdir(existing_dir))
    asset = pick_release_assets(
        rel,
        asset_pattern=str(reg_item.get("assetPattern") or ""),
        checksum_pattern=str(reg_item.get("checksumPattern") or "*.sha256"),
        patch_pattern=str(reg_item.get("patchPattern") or ""),
        prefer_patch=already_installed,
    )
    if not asset["url"]:
        raise RuntimeError("Release 中未找到可用的 .zip 模块包")

    emit(stage="connecting", stageLabel="优选国内加速镜像…", percent=0.0)
    mirror_mgr.probe_all(force=False)

    dl_cands = mirror_mgr.ordered_candidates(
        asset["url"], repo=repo, tag=asset["tag"], asset=asset["name"]
    )
    expected_sha256 = ""
    if asset["checksumUrl"]:
        cs_cands = mirror_mgr.ordered_candidates(asset["checksumUrl"], repo=repo, tag=asset["tag"])
        expected_sha256 = fetch_expected_sha256(cs_cands, asset_name=asset["name"])

    dest_zip = download_path_for(mod_id, asset["tag"], asset["name"])
    max_mb = int(reg_item.get("maxSizeMB") or DEFAULT_MAX_ZIP_MB)

    dl_res = download_with_resume(
        candidates=dl_cands,
        dest_path=dest_zip,
        expected_size=asset["size"],
        expected_sha256=expected_sha256,
        max_bytes=max_mb * 1024 * 1024,
        cancel_event=cancel_event,
        progress_cb=lambda **kw: emit(
            stage=kw.get("stage", "downloading"),
            stageLabel=kw.get("stageLabel") or f"正在下载 {asset['name']}",
            mirror=kw.get("mirror", ""),
            percent=kw.get("percent"),
            downloadedBytes=kw.get("downloadedBytes", kw.get("dlDone", 0)),
            totalBytes=kw.get("totalBytes", kw.get("dlTotal", 0)),
            speedBps=kw.get("speedBps", 0),
        ),
    )

    if asset.get("isPatch") and already_installed:
        emit(stage="extracting", stageLabel="正在应用轻量增量补丁…", speedBps=0)
        res = apply_patch_zip(mod_id, dl_res["path"], app_dir=root, max_mb=max_mb)
    else:
        emit(stage="extracting", stageLabel="正在原子解压并校验模块…", speedBps=0)
        res = install_from_zip(mod_id, dl_res["path"], app_dir=root, max_mb=max_mb)
    res["asset"] = asset["name"]
    res["tag"] = asset["tag"]
    res["mirror"] = dl_res["mirror"]
    res["sha256Verified"] = bool(expected_sha256)
    try:
        if os.path.isfile(dl_res["path"]):
            os.remove(dl_res["path"])
    except OSError:
        pass
    return res


def uninstall_module(mod_id: str, app_dir: str | None = None) -> dict:
    """安全卸载模块（含 .git 开发态强保护）。"""
    if not is_valid_id(mod_id):
        raise ValueError(f"非法模块 ID：{mod_id}")
    root = os.path.abspath(app_dir or get_app_dir())
    mod_dir, _, _ = locate_installed(mod_id, app_dir=root)
    target = mod_dir or install_target_dir(mod_id, root)
    if is_dev_git_dir(target):
        raise RuntimeError(f"检测到本地开发仓库（含 .git）：{target}，已阻止卸载以防误删源码")

    removed = False
    if os.path.isdir(target):
        shutil.rmtree(target)
        removed = True
    legacy = os.path.join(root, "modules", mod_id)
    if os.path.normcase(os.path.abspath(legacy)) != os.path.normcase(os.path.abspath(target)) and os.path.isdir(legacy):
        if not is_dev_git_dir(legacy):
            shutil.rmtree(legacy, ignore_errors=True)
            removed = True
    return {"ok": True, "id": mod_id, "removed": removed}
