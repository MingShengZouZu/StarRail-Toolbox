#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模块注册表加载、平级探测、版本比较、开发态(.git)识别与依赖图解析。"""
import json
import os
import re
import urllib.error
import urllib.request

from core.paths import (
    find_core_data_dir,
    get_app_dir,
    get_module_search_roots,
    get_resource_dir,
    get_toolbox_state_dir,
)

MOD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
SEMVER_RE = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-.](.+))?$")


def is_valid_id(mod_id: str) -> bool:
    return bool(isinstance(mod_id, str) and MOD_ID_RE.match(mod_id))


def parse_semver(ver: str) -> tuple[int, int, int, int, str]:
    """将版本号解析为可比较元组；正式版优先于同主次修的预发布版。"""
    s = (ver or "").strip()
    m = SEMVER_RE.match(s)
    if not m:
        return (0, 0, 0, 0, s)
    major = int(m.group(1) or 0)
    minor = int(m.group(2) or 0)
    patch = int(m.group(3) or 0)
    pre = m.group(4) or ""
    # 无 pre-release 记为 1，有 pre-release 记为 0
    return (major, minor, patch, 0 if pre else 1, pre)


def is_newer_version(remote_ver: str, local_ver: str) -> bool:
    if not remote_ver:
        return False
    if not local_ver:
        return True
    return parse_semver(remote_ver) > parse_semver(local_ver)


def _registry_cache_path() -> str:
    return os.path.join(get_toolbox_state_dir(), "registry_cache.json")


def _read_json_file(path: str):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def read_registry_raw(app_dir: str | None = None) -> dict:
    """读取注册表（优先使用同级 config/registry.json，其次内置资源，若远程缓存更新则合并）。"""
    root = os.path.abspath(app_dir or get_app_dir())
    res_root = get_resource_dir()
    base = (
        _read_json_file(os.path.join(root, "config", "registry.json"))
        or _read_json_file(os.path.join(res_root, "config", "registry.json"))
        or {"schema": "starrail-toolbox-registry-v2", "modules": []}
    )
    # 仅在未传入自定义 app_dir（避免污染单元测试）时合并远程缓存
    if app_dir is None:
        cached = _read_json_file(_registry_cache_path())
        if cached and isinstance(cached.get("modules"), list):
            if str(cached.get("updatedAt") or "") > str(base.get("updatedAt") or ""):
                return cached
    return base


def read_registry(app_dir: str | None = None) -> list[dict]:
    data = read_registry_raw(app_dir)
    mods = data.get("modules") if isinstance(data, dict) else None
    return [m for m in (mods or []) if isinstance(m, dict) and is_valid_id(m.get("id", ""))]


def read_core_data_config(app_dir: str | None = None) -> dict:
    """读取注册表顶层的 StarRailCore 0 号纯数据底库配置。"""
    data = read_registry_raw(app_dir)
    cd = data.get("coreData") if isinstance(data, dict) else None
    if not isinstance(cd, dict):
        cd = {}
    return {
        "repo": str(cd.get("repo") or "MingShengZouZu/StarRailCore"),
        "manifestAsset": str(cd.get("manifestAsset") or "manifest.json"),
        "mirrors": list(cd.get("mirrors") or ["https://ghfast.top/", "https://ghproxy.net/", ""]),
    }


def read_toolbox_manifest(app_dir: str | None = None) -> dict:
    root = os.path.abspath(app_dir or get_app_dir())
    res_root = get_resource_dir()
    return (
        _read_json_file(os.path.join(root, "module.json"))
        or _read_json_file(os.path.join(res_root, "module.json"))
        or {"id": "toolbox", "name": "星穹统一工具箱", "version": "0.1.0", "port": 8730}
    )


def get_module_dir_name(mod_id: str, app_dir: str | None = None) -> str:
    """获取模块的规范平级目录名（优先 registry.dirName，其次 repo 尾部，兜底 mod_id）。"""
    for item in read_registry(app_dir):
        if item.get("id") == mod_id:
            dn = str(item.get("dirName") or "").strip()
            if dn and "/" not in dn and "\\" not in dn and dn not in (".", ".."):
                return dn
            repo = str(item.get("repo") or "").strip()
            if "/" in repo:
                tail = repo.rsplit("/", 1)[-1].strip()
                if tail and tail not in (".", ".."):
                    return tail
    return mod_id


def install_target_dir(mod_id: str, app_dir: str | None = None) -> str:
    """计算模块默认安装目标路径：优先 STARRAIL_MODULES_DIR，其次平级目录 ../<dirName>。"""
    root = os.path.abspath(app_dir or get_app_dir())
    dir_name = get_module_dir_name(mod_id, root)
    env_dir = (os.environ.get("STARRAIL_MODULES_DIR") or "").strip()
    if env_dir:
        return os.path.join(os.path.abspath(env_dir), dir_name)
    parent = os.path.dirname(root)
    if parent and os.path.normcase(parent) != os.path.normcase(root):
        return os.path.join(parent, dir_name)
    return os.path.join(root, "modules", mod_id)


def _read_manifest(mod_dir: str) -> dict | None:
    return _read_json_file(os.path.join(mod_dir, "module.json"))


def _read_fallback_version(mod_dir: str) -> str:
    """当模块尚未提供 module.json 时，尝试从 VERSION 或 pyproject.toml 提取版本号。"""
    ver_file = os.path.join(mod_dir, "VERSION")
    if os.path.isfile(ver_file):
        try:
            with open(ver_file, encoding="utf-8") as f:
                txt = f.read().strip().splitlines()[0].strip()
            if txt:
                return txt
        except Exception:
            pass
    pyproj = os.path.join(mod_dir, "pyproject.toml")
    if os.path.isfile(pyproj):
        try:
            with open(pyproj, encoding="utf-8") as f:
                content = f.read(4096)
            m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
            if m:
                return m.group(1).strip()
        except Exception:
            pass
    return ""


def _matches_detect_files(mod_dir: str, detect_files: list[str]) -> bool:
    if not detect_files:
        return False
    for rel in detect_files:
        if os.path.exists(os.path.join(mod_dir, rel)):
            return True
    return False


def is_dev_git_dir(mod_dir: str) -> bool:
    """判断目录是否为本地开发 Git 仓库（含 .git 目录或工作树 .git 文件）。"""
    if not mod_dir:
        return False
    git_path = os.path.join(mod_dir, ".git")
    return os.path.isdir(git_path) or os.path.isfile(git_path)


def locate_installed(mod_id: str, meta: dict | None = None, app_dir: str | None = None):
    """定位已安装模块，返回 (mod_dir, manifest_or_synthesized, source_kind)。"""
    if not is_valid_id(mod_id):
        return None, None, ""
    root = os.path.abspath(app_dir or get_app_dir())
    reg_item = meta or next((m for m in read_registry(root) if m["id"] == mod_id), {})
    dir_name = get_module_dir_name(mod_id, root)
    aliases = [str(a).strip() for a in (reg_item.get("aliases") or []) if isinstance(a, str) and a.strip()]
    names: list[str] = []
    for cand in [dir_name, *aliases, mod_id]:
        if cand and cand not in names:
            names.append(cand)
    detect_files = [str(x) for x in (reg_item.get("detectFiles") or []) if isinstance(x, str)]

    for src_kind, base in get_module_search_roots(root):
        for name in names:
            d = os.path.join(base, name)
            if not os.path.isdir(d):
                continue
            if os.path.normcase(os.path.abspath(d)) == os.path.normcase(root):
                continue
            mf = _read_manifest(d)
            if mf is not None:
                mf_id = str(mf.get("id") or "").strip()
                if not mf_id or mf_id == mod_id:
                    return d, mf, src_kind
            elif _matches_detect_files(d, detect_files):
                synth = {
                    "id": mod_id,
                    "name": reg_item.get("name") or mod_id,
                    "version": _read_fallback_version(d) or "0.0.0-dev",
                    "description": reg_item.get("description") or "",
                    "repo": reg_item.get("repo") or "",
                    "type": reg_item.get("type") or "standalone-app",
                    "port": reg_item.get("port") or 0,
                    "exe": reg_item.get("defaultExe") or "",
                    "launcher": reg_item.get("defaultLauncher") or "",
                    "requires": reg_item.get("requires") or [],
                    "optional": reg_item.get("optional") or [],
                    "_synthesized": True,
                }
                return d, synth, src_kind
    return None, None, ""


def list_modules(app_dir: str | None = None, running_map: dict | None = None, remote_versions: dict | None = None) -> list[dict]:
    """扫描注册表与平级目录，返回完整的模块状态列表。"""
    root = os.path.abspath(app_dir or get_app_dir())
    reg = read_registry(root)
    by_id: dict[str, dict] = {}
    order: list[str] = []

    for item in reg:
        mid = item["id"]
        by_id[mid] = dict(item)
        order.append(mid)

    # 发现未在注册表中声明、但含 module.json 的平级/共享模块
    for _src_kind, base in get_module_search_roots(root):
        if not os.path.isdir(base):
            continue
        try:
            for name in sorted(os.listdir(base)):
                cand_dir = os.path.join(base, name)
                if not os.path.isdir(cand_dir):
                    continue
                if os.path.normcase(os.path.abspath(cand_dir)) == os.path.normcase(root):
                    continue
                mf = _read_manifest(cand_dir)
                if not mf:
                    continue
                mid = str(mf.get("id") or name).strip()
                if not is_valid_id(mid) or mid == "toolbox" or mid in by_id:
                    continue
                by_id[mid] = {
                    "id": mid,
                    "dirName": name,
                    "name": mf.get("name") or mid,
                    "category": mf.get("category") or "app",
                    "repo": mf.get("repo") or "",
                    "description": mf.get("description") or "",
                    "type": mf.get("type") or "standalone-app",
                    "port": int(mf.get("port") or 0),
                    "provides": mf.get("provides") or [],
                    "requires": mf.get("requires") or [],
                    "optional": mf.get("optional") or [],
                }
                order.append(mid)
        except OSError:
            pass

    # 第一遍：定位已安装状态并收集已提供的能力（provides）
    located: dict[str, tuple[str | None, dict | None, str]] = {}
    provided_caps: set[str] = set()
    core_kind, core_dir = find_core_data_dir(root)
    if core_dir:
        provided_caps.add("core-data")

    for mid in order:
        meta = by_id[mid]
        mod_dir, mf, src_kind = locate_installed(mid, meta, root)
        located[mid] = (mod_dir, mf, src_kind)
        if mf is not None:
            for cap in (mf.get("provides") or meta.get("provides") or []):
                if isinstance(cap, str) and cap:
                    provided_caps.add(cap)

    running_map = running_map or {}
    remote_versions = remote_versions or {}
    result: list[dict] = []

    for mid in order:
        meta = by_id[mid]
        mod_dir, mf, src_kind = located[mid]
        installed = mf is not None
        dev_mode = bool(installed and mod_dir and is_dev_git_dir(mod_dir))
        local_ver = str(mf.get("version") or "0.0.0") if installed else ""
        remote_info = remote_versions.get(mid) or {}
        latest_ver = str(remote_info.get("version") or "")
        has_update = bool(installed and latest_ver and is_newer_version(latest_ver, local_ver))

        reqs = list(
            mf.get("requires") if installed and isinstance(mf.get("requires"), list) else (meta.get("requires") or [])
        )
        opts = list(
            mf.get("optional") if installed and isinstance(mf.get("optional"), list) else (meta.get("optional") or [])
        )
        deps = [{"id": r, "ready": r in provided_caps} for r in reqs]
        opt_deps = [{"id": o, "ready": o in provided_caps} for o in opts]
        run_info = running_map.get(mid) or {"running": False, "port": 0}

        result.append({
            "id": mid,
            "name": (mf.get("name") if installed and mf.get("name") else meta.get("name") or mid),
            "category": meta.get("category") or "app",
            "description": (mf.get("description") if installed and mf.get("description") else meta.get("description") or ""),
            "repo": (mf.get("repo") if installed and mf.get("repo") else meta.get("repo") or ""),
            "type": (mf.get("type") if installed and mf.get("type") else meta.get("type") or "standalone-app"),
            "supportsEmbed": bool(
                (mf.get("supportsEmbed") if installed and "supportsEmbed" in mf else meta.get("supportsEmbed"))
                or (int((mf.get("port") if installed and mf.get("port") else meta.get("port")) or 0) > 0
                    and (mf.get("type") if installed and mf.get("type") else meta.get("type")) == "standalone-app")
            ),
            "iconUrl": f"/api/modules/{mid}/icon",
            "status": meta.get("status") or "active",
            "port": int((mf.get("port") if installed and mf.get("port") else meta.get("port")) or 0),
            "provides": list(mf.get("provides") if installed and isinstance(mf.get("provides"), list) else (meta.get("provides") or [])),
            "requires": reqs,
            "optional": opts,
            "dependencies": deps,
            "optionalDeps": opt_deps,
            "dependenciesReady": all(d["ready"] for d in deps),
            "installed": installed,
            "version": local_ver,
            "latestVersion": latest_ver,
            "releaseNotes": str(remote_info.get("notes") or ""),
            "hasUpdate": has_update,
            "devMode": dev_mode,
            "source": src_kind if installed else "",
            "installDir": mod_dir or "",
            "dirName": get_module_dir_name(mid, root),
            "running": bool(run_info.get("running")),
            "runningPort": int(run_info.get("port") or 0),
        })
    return result


def fetch_latest_release(repo: str, timeout: int = 12) -> dict | None:
    """查询 GitHub 仓库最新非草稿 Release。"""
    repo = (repo or "").strip().strip("/")
    if not repo or "/" not in repo:
        return None
    url = f"https://api.github.com/repos/{repo}/releases?per_page=3"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "StarRailToolbox/0.1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            releases = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
    releases = [r for r in (releases or []) if isinstance(r, dict) and not r.get("draft")]
    return releases[0] if releases else None


_ICON_MIME = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
}

_FALLBACK_ICON_SPECS = {
    "magicdata": ("#e4c378", "#f6e0a2", "✦"),
    "calc": ("#6ea8fe", "#f6e0a2", "∑"),
    "ocr": ("#34d399", "#edf0f7", "◎"),
    "runner": ("#e4c378", "#6ea8fe", "▶"),
}


def _make_fallback_svg(mod_id: str) -> bytes:
    c1, c2, sym = _FALLBACK_ICON_SPECS.get(mod_id, ("#e4c378", "#f6e0a2", (mod_id[:1] or "★").upper()))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
        '<defs><linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#171e32"/><stop offset="100%" stop-color="#090d18"/>'
        '</linearGradient></defs>'
        '<rect x="2" y="2" width="60" height="60" rx="14" fill="url(#g)" '
        f'stroke="{c1}" stroke-opacity="0.72" stroke-width="2"/>'
        f'<text x="32" y="42" text-anchor="middle" font-size="30" font-family="Segoe UI, sans-serif" '
        f'font-weight="700" fill="{c2}">{sym}</text>'
        '</svg>'
    )
    return svg.encode("utf-8")


def find_module_icon(mod_id: str, app_dir: str | None = None) -> tuple[str, bytes]:
    """查找并返回模块的应用程序图标 (content_type, raw_bytes)。

    优先读取已安装模块目录中的实际图标文件（支持 module.json 声明或常见路径），
    确保子模块后续更换图标时工具箱自动同步显示；未找到时返回模块专属 SVG 兜底图标。
    """
    if not is_valid_id(mod_id):
        return "image/svg+xml", _make_fallback_svg("app")

    root = os.path.abspath(app_dir or get_app_dir())
    mod_dir, mf, _ = locate_installed(mod_id, app_dir=root)
    if mod_dir and os.path.isdir(mod_dir):
        candidates: list[str] = []
        if isinstance(mf, dict) and isinstance(mf.get("icon"), str) and mf["icon"].strip():
            candidates.append(mf["icon"].strip())
        candidates.extend([
            "web/assets/app.svg",
            "web/assets/app.png",
            "web/assets/app.ico",
            "assets/app.svg",
            "assets/app.png",
            "assets/app.ico",
            "_internal/web/assets/app.svg",
            "_internal/web/assets/app.png",
            "_internal/web/assets/app.ico",
            "web/app.svg",
            "web/app.png",
            "web/app.ico",
            "app.svg",
            "app.png",
            "app.ico",
            "icon.ico",
        ])
        mod_abs = os.path.abspath(mod_dir)
        for rel in candidates:
            full = os.path.abspath(os.path.join(mod_abs, rel))
            try:
                if os.path.commonpath([mod_abs, full]) != mod_abs:
                    continue
            except ValueError:
                continue
            if os.path.isfile(full):
                ext = os.path.splitext(full)[1].lower()
                ctype = _ICON_MIME.get(ext)
                if ctype:
                    try:
                        with open(full, "rb") as f:
                            return ctype, f.read()
                    except OSError:
                        pass

    return "image/svg+xml", _make_fallback_svg(mod_id)
