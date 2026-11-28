#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRail-Toolbox 路径解析模块：统一处理平级生态目录、共享数据底库与本机缓存目录。"""
import os
import sys


def get_app_dir() -> str:
    """返回 StarRail-Toolbox 所在目录（兼容源码态与 PyInstaller 打包态）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_dir() -> str:
    """返回内置静态资源目录（PyInstaller --onefile 解压在 sys._MEIPASS）。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and os.path.isdir(meipass):
        return os.path.abspath(meipass)
    return get_app_dir()


def get_hub_parent_dir(app_dir: str | None = None) -> str:
    """返回平级生态父目录（如 StarRailHub/ 或统一工作父目录）。"""
    root = os.path.abspath(app_dir or get_app_dir())
    parent = os.path.dirname(root)
    return parent if parent and parent != root else root


def get_local_hub_dir() -> str:
    """返回 %LOCALAPPDATA%\\StarRailHub（非 Windows 退回 ~/.local/share/StarRailHub）。"""
    local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        return os.path.abspath(os.path.join(local_app, "StarRailHub"))
    return os.path.abspath(os.path.join(os.path.expanduser("~"), ".local", "share", "StarRailHub"))


def get_toolbox_state_dir() -> str:
    """返回工具箱状态与缓存目录（用于热更新注册表、镜像测速缓存、断点续传下载）。"""
    d = os.path.join(get_local_hub_dir(), "toolbox")
    os.makedirs(d, exist_ok=True)
    return d


def get_webview_profile_dir() -> str:
    """返回独立的 Edge WebView2 用户数据目录。"""
    d = os.path.join(get_toolbox_state_dir(), "webview_profile")
    os.makedirs(d, exist_ok=True)
    return d


def get_downloads_dir() -> str:
    """返回下载临时目录（存放 .part 断点续传文件与校验包）。"""
    d = os.path.join(get_toolbox_state_dir(), "downloads")
    os.makedirs(d, exist_ok=True)
    return d


def get_module_search_roots(app_dir: str | None = None) -> list[tuple[str, str]]:
    """按生态约定顺序返回模块搜索根目录列表 [(kind, path), ...]。

    顺序：
      1. STARRAIL_MODULES_DIR（环境变量显式覆盖）
      2. 平级父目录 ../
      3. 兼容旧版 <ROOT>/modules/
      4. %LOCALAPPDATA%\\StarRailHub\\modules\\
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

    add("local", os.path.join(root, "modules"))
    add("shared", os.path.join(get_local_hub_dir(), "modules"))
    return out


def get_shared_data_candidates(app_dir: str | None = None) -> list[tuple[str, str]]:
    """返回共享数据底库（web/data.json 或 manifest.json）的候选搜索目录。"""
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

    for kind, base in (
        ("datahub", os.path.join(parent, "StarRail-DataHub")),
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
    """定位共享背包/开拓力数据文件 data/inventory.json。"""
    root = os.path.abspath(app_dir or get_app_dir())
    parent = get_hub_parent_dir(root)
    env_dir = (os.environ.get("STARRAIL_DATA_DIR") or "").strip()

    candidates = []
    if env_dir:
        candidates.append(os.path.join(env_dir, "inventory.json"))
    candidates.extend([
        os.path.join(parent, "data", "inventory.json"),
        os.path.join(parent, "StarRail-MagicData", "data", "inventory.json"),
        os.path.join(parent, "StarRail MagicData", "data", "inventory.json"),
        os.path.join(get_local_hub_dir(), "data", "inventory.json"),
    ])
    for p in candidates:
        if os.path.isfile(p):
            return os.path.abspath(p)
    return os.path.abspath(os.path.join(get_local_hub_dir(), "data", "inventory.json"))
