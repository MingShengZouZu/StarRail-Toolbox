#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRailHub 轻 Core 路径与 Bootstrap 解析器（遵循 ECOSYSTEM-SPEC v1.0）。

数据根目录 <dataRoot> 定位优先级：
  1. 环境变量 STARRAIL_HUB_HOME（最高优先级，开发/测试隔离用）
  2. 门牌号指针文件 %LOCALAPPDATA%\\StarRailHub\\bootstrap.json（schema: starrail-hub-bootstrap-v1）
  3. 兼容旧环境变量 STARRAIL_DATA_DIR 或回退至 %LOCALAPPDATA%\\StarRailHub
"""
import json
import os
import sys


BOOTSTRAP_SCHEMA = "starrail-hub-bootstrap-v1"


def get_app_dir() -> str:
    """返回 StarRailToolbox 所在目录（兼容源码态与 PyInstaller --onedir/--onefile 打包态）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_dir() -> str:
    """返回内置静态资源目录（兼容 PyInstaller --onedir _internal 与 --onefile _MEIPASS）。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and os.path.isdir(meipass):
        return os.path.abspath(meipass)
    return get_app_dir()


def get_hub_parent_dir(app_dir: str | None = None) -> str:
    """返回平级生态父目录。"""
    root = os.path.abspath(app_dir or get_app_dir())
    parent = os.path.dirname(root)
    return parent if parent and parent != root else root


def get_local_hub_dir() -> str:
    """返回 C 盘唯一固定锚点目录 %LOCALAPPDATA%\\StarRailHub（仅存放 bootstrap.json 与 pythonnet_rt）。"""
    local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        return os.path.abspath(os.path.join(local_app, "StarRailHub"))
    return os.path.abspath(os.path.join(os.path.expanduser("~"), ".local", "share", "StarRailHub"))


def get_bootstrap_path() -> str:
    return os.path.join(get_local_hub_dir(), "bootstrap.json")


def read_bootstrap() -> dict | None:
    p = get_bootstrap_path()
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and str(data.get("dataRoot") or "").strip():
            return data
    except Exception:
        pass
    return None


def write_bootstrap(data_root: str) -> dict:
    """原子写入 %LOCALAPPDATA%\\StarRailHub\\bootstrap.json 并初始化标准子目录树。"""
    ap = os.path.abspath((data_root or "").strip())
    if not ap:
        raise ValueError("dataRoot 不能为空")
    for sub in ("data", "user", "cache", "logs", "apps"):
        os.makedirs(os.path.join(ap, sub), exist_ok=True)

    anchor = get_local_hub_dir()
    os.makedirs(anchor, exist_ok=True)
    payload = {"schema": BOOTSTRAP_SCHEMA, "dataRoot": ap}
    target = get_bootstrap_path()
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, target)
    return payload


def get_data_root() -> str:
    """按 ECOSYSTEM-SPEC v1.0 解析统一生态数据目录 <dataRoot>。"""
    env_home = (os.environ.get("STARRAIL_HUB_HOME") or "").strip()
    if env_home:
        return os.path.abspath(env_home)
    bs = read_bootstrap()
    if bs:
        return os.path.abspath(str(bs["dataRoot"]).strip())
    return get_local_hub_dir()


def get_data_root_info() -> dict:
    """返回当前 <dataRoot> 及其来源（env / bootstrap / fallback）。"""
    env_home = (os.environ.get("STARRAIL_HUB_HOME") or "").strip()
    if env_home:
        return {"dataRoot": os.path.abspath(env_home), "source": "env", "bootstrapConfigured": bool(read_bootstrap())}
    bs = read_bootstrap()
    if bs:
        return {"dataRoot": os.path.abspath(str(bs["dataRoot"]).strip()), "source": "bootstrap", "bootstrapConfigured": True}
    return {"dataRoot": get_local_hub_dir(), "source": "fallback", "bootstrapConfigured": False}


def get_user_dir() -> str:
    d = os.path.join(get_data_root(), "user")
    os.makedirs(d, exist_ok=True)
    return d


def get_cache_dir(app_id: str = "toolbox") -> str:
    d = os.path.join(get_data_root(), "cache", app_id)
    os.makedirs(d, exist_ok=True)
    return d


def get_log_path(app_id: str = "toolbox") -> str:
    d = os.path.join(get_data_root(), "logs")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{app_id}.log")


def get_services_path() -> str:
    d = get_data_root()
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "services.json")


def get_toolbox_state_dir() -> str:
    """返回工具箱状态与缓存目录（落盘于 <dataRoot>/cache/toolbox，避免污染 C 盘）。"""
    return get_cache_dir("toolbox")


def get_webview_profile_dir() -> str:
    """返回独立的 Edge WebView2 用户数据目录（<dataRoot>/cache/toolbox/webview_profile）。"""
    d = os.path.join(get_cache_dir("toolbox"), "webview_profile")
    os.makedirs(d, exist_ok=True)
    return d


def get_downloads_dir() -> str:
    """返回下载临时目录（存放 .part 断点续传文件与校验包）。"""
    d = os.path.join(get_cache_dir("toolbox"), "downloads")
    os.makedirs(d, exist_ok=True)
    return d


def get_module_search_roots(app_dir: str | None = None) -> list[tuple[str, str]]:
    """按生态约定顺序返回模块搜索根目录列表 [(kind, path), ...]。

    顺序：
      1. STARRAIL_MODULES_DIR（环境变量显式覆盖）
      2. 平级父目录 ../（兼容本地开发态仓库与绿色平级解压）
      3. <dataRoot>/apps/（ECOSYSTEM-SPEC 标准安装根目录）
      4. 兼容旧版 <ROOT>/modules/ 与 %LOCALAPPDATA%\\StarRailHub\\modules\\
    """
    root = os.path.abspath(app_dir or get_app_dir())
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(kind: str, path: str):
        if not path:
            return
        ap = os.path.abspath(path)
        norm = os.path.normcase(ap)
        if norm not in seen:
            seen.add(norm)
            out.append((kind, ap))

    env_dir = (os.environ.get("STARRAIL_MODULES_DIR") or "").strip()
    if env_dir:
        add("env", env_dir)

    parent = os.path.dirname(root)
    if parent and os.path.normcase(parent) != os.path.normcase(root):
        add("sibling", parent)

    add("apps", os.path.join(get_data_root(), "apps"))
    add("local", os.path.join(root, "modules"))
    add("shared", os.path.join(get_local_hub_dir(), "modules"))
    return out


def get_shared_data_candidates(app_dir: str | None = None) -> list[tuple[str, str]]:
    """返回共享数据底库（data.json 或 manifest.json）的候选搜索目录。"""
    root = os.path.abspath(app_dir or get_app_dir())
    parent = get_hub_parent_dir(root)
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(kind: str, path: str):
        if not path:
            return
        ap = os.path.abspath(path)
        norm = os.path.normcase(ap)
        if norm not in seen:
            seen.add(norm)
            out.append((kind, ap))

    env_dir = (os.environ.get("STARRAIL_DATA_DIR") or "").strip()
    if env_dir:
        add("env", env_dir)
        add("env", os.path.join(env_dir, "web"))

    # CONTRACT v2.3 共享目录 <dataRoot>/data/
    add("data-root", os.path.join(get_data_root(), "data"))

    for kind, base in (
        ("coredata", os.path.join(parent, "StarRailCore", "dist")),
        ("magicdata", os.path.join(parent, "StarRailMagicData", "web")),
        ("magicdata", os.path.join(parent, "StarRail-MagicData", "web")),
        ("magicdata", os.path.join(parent, "StarRail MagicData", "web")),
        ("sibling-data", os.path.join(parent, "data")),
        ("shared-data", os.path.join(get_local_hub_dir(), "data")),
        ("shared-data", os.path.join(get_local_hub_dir(), "data", "web")),
    ):
        add(kind, base)
    return out


def find_core_data_dir(app_dir: str | None = None) -> tuple[str, str]:
    """定位当前生效的共享底库目录，返回 (source_kind, dir_path)，未找到返回 ('', '')。"""
    for kind, cand in get_shared_data_candidates(app_dir):
        if os.path.isfile(os.path.join(cand, "data.json")) or os.path.isfile(os.path.join(cand, "manifest.json")):
            return kind, cand
    return "", ""


def find_inventory_path(app_dir: str | None = None) -> str:
    """定位共享背包/开拓力数据文件（优先 <dataRoot>/user/inventory.json，兼容旧路径）。"""
    root = os.path.abspath(app_dir or get_app_dir())
    parent = get_hub_parent_dir(root)
    env_dir = (os.environ.get("STARRAIL_DATA_DIR") or "").strip()

    candidates = [
        os.path.join(get_data_root(), "user", "inventory.json"),
    ]
    if env_dir:
        candidates.append(os.path.join(env_dir, "inventory.json"))
    candidates.extend([
        os.path.join(parent, "data", "inventory.json"),
        os.path.join(parent, "StarRailMagicData", "data", "inventory.json"),
        os.path.join(parent, "StarRail-MagicData", "data", "inventory.json"),
        os.path.join(parent, "StarRail MagicData", "data", "inventory.json"),
        os.path.join(get_local_hub_dir(), "data", "inventory.json"),
    ])
    for p in candidates:
        if os.path.isfile(p):
            return os.path.abspath(p)
    return os.path.abspath(os.path.join(get_data_root(), "user", "inventory.json"))
