#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRailToolbox Windows 打包脚本（对齐 ECOSYSTEM-SPEC v1.0 §3.2 & §6）。

默认特性：
  - --onedir（零解压秒开）+ --uac-admin + --noupx + 统一星穹图标；
  - 自动生成同级 StarRailToolbox.exe.config（启用 loadFromRemoteSources 防止 .NET 0x80131515）；
  - 同步输出至根目录（StarRailToolbox.exe + StarRailToolbox.exe.config + _internal/），与 StarRailMagicData 保持一致；
  - 传入 --release-zips 时按双包规范同步生成：
      * dist/StarRailToolbox-<ver>-release.zip（完整绿色发行包）
      * dist/StarRailToolbox-<ver>-app-patch.zip（轻量增量补丁包）
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXE_CONFIG_XML = """<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <runtime>
    <loadFromRemoteSources enabled="true"/>
  </runtime>
</configuration>
"""

EXCLUDES = [
    "tkinter",
    "_tkinter",
    "pytest",
    "unittest",
    "pydoc",
    "doctest",
    "test",
    "numpy",
    "pandas",
    "PIL",
    "Pillow",
    "matplotlib",
    "scipy",
    "cv2",
    "torch",
    "IPython",
    "notebook",
    "setuptools",
    "pkg_resources",
    "pip",
    "wheel",
]


def _read_version() -> str:
    mf = os.path.join(ROOT, "module.json")
    try:
        with open(mf, encoding="utf-8") as f:
            return str(json.load(f).get("version") or "0.1.0")
    except Exception:
        return "0.1.0"


def _write_exe_config(target_dir: str):
    cfg_path = os.path.join(target_dir, "StarRailToolbox.exe.config")
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write(EXE_CONFIG_XML)


def _zip_dir(src_dir: str, out_zip: str, prefix: str = ""):
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for base, _dirs, files in os.walk(src_dir):
            for fn in files:
                full = os.path.join(base, fn)
                rel = os.path.relpath(full, src_dir).replace("\\", "/")
                arc = f"{prefix}/{rel}" if prefix else rel
                zf.write(full, arc)


def _build_patch_zip(out_zip: str):
    """构建轻量增量补丁包（仅含核心脚本、前端与配置，不含 EXE/_internal 运行时）。"""
    include_dirs = ("core", "web", "config", "scripts")
    include_files = ("module.json", "README.md", "requirements.txt")
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for fn in include_files:
            full = os.path.join(ROOT, fn)
            if os.path.isfile(full):
                zf.write(full, fn)
        for d in include_dirs:
            dpath = os.path.join(ROOT, d)
            if not os.path.isdir(dpath):
                continue
            for base, _dirs, files in os.walk(dpath):
                if "__pycache__" in base:
                    continue
                for fn in files:
                    if fn.endswith((".pyc", ".pyo")):
                        continue
                    full = os.path.join(base, fn)
                    rel = os.path.relpath(full, ROOT).replace("\\", "/")
                    zf.write(full, rel)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="StarRailToolbox 打包工具")
    parser.add_argument("--onefile", action="store_true", help="使用单文件模式（默认为 --onedir 秒开模式）")
    parser.add_argument("--release-zips", action="store_true", help="额外生成双包发版压缩包（release.zip + app-patch.zip）")
    args = parser.parse_args(argv)

    entry = os.path.join(ROOT, "scripts", "toolbox_app.py")
    web_dir = os.path.join(ROOT, "web")
    cfg_dir = os.path.join(ROOT, "config")
    mod_json = os.path.join(ROOT, "module.json")
    icon_ico = os.path.join(web_dir, "assets", "app.ico")
    dist_dir = os.path.join(ROOT, "dist")
    work_dir = os.path.join(ROOT, "build")

    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile" if args.onefile else "--onedir",
        "--noconsole",
        "--uac-admin",
        "--noupx",
        "--name",
        "StarRailToolbox",
        "--paths",
        ROOT,
        "--distpath",
        dist_dir,
        "--workpath",
        work_dir,
        "--specpath",
        work_dir,
        "--add-data",
        f"{web_dir}{sep}web",
        "--add-data",
        f"{cfg_dir}{sep}config",
        "--add-data",
        f"{mod_json}{sep}.",
    ]
    if os.path.isfile(icon_ico):
        cmd.extend(["--icon", icon_ico])
    for mod in EXCLUDES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(entry)

    print("执行打包命令：", " ".join(cmd), flush=True)
    rc = subprocess.run(cmd, cwd=ROOT).returncode
    if rc != 0:
        return rc

    if args.onefile:
        dist_exe = os.path.join(dist_dir, "StarRailToolbox.exe")
        root_exe = os.path.join(ROOT, "StarRailToolbox.exe")
        if os.path.isfile(dist_exe):
            shutil.copy2(dist_exe, root_exe)
            _write_exe_config(ROOT)
            _write_exe_config(dist_dir)
    else:
        bundle_dir = os.path.join(dist_dir, "StarRailToolbox")
        _write_exe_config(bundle_dir)
        # 同步 --onedir 产物至根目录（与 StarRailMagicData 一致，零解压秒开）
        root_internal = os.path.join(ROOT, "_internal")
        bundle_internal = os.path.join(bundle_dir, "_internal")
        if os.path.isdir(root_internal):
            shutil.rmtree(root_internal, ignore_errors=True)
        if os.path.isdir(bundle_internal):
            shutil.copytree(bundle_internal, root_internal)
        shutil.copy2(os.path.join(bundle_dir, "StarRailToolbox.exe"), os.path.join(ROOT, "StarRailToolbox.exe"))
        shutil.copy2(
            os.path.join(bundle_dir, "StarRailToolbox.exe.config"),
            os.path.join(ROOT, "StarRailToolbox.exe.config"),
        )
        print(f"已生成秒开版 --onedir 运行程序：{os.path.join(ROOT, 'StarRailToolbox.exe')}", flush=True)

        if args.release_zips:
            ver = _read_version()
            rel_zip = os.path.join(dist_dir, f"StarRailToolbox-{ver}-release.zip")
            patch_zip = os.path.join(dist_dir, f"StarRailToolbox-{ver}-app-patch.zip")
            _zip_dir(bundle_dir, rel_zip, prefix="StarRailToolbox")
            _build_patch_zip(patch_zip)
            sha_files = []
            for zp in (rel_zip, patch_zip):
                h = hashlib.sha256()
                with open(zp, "rb") as f:
                    for chunk in iter(lambda: f.read(1024 * 1024), b""):
                        h.update(chunk)
                sha_path = zp + ".sha256"
                with open(sha_path, "w", encoding="utf-8", newline="\n") as sf:
                    sf.write(f"{h.hexdigest()}  {os.path.basename(zp)}\n")
                sha_files.append(sha_path)
            print(
                "已生成双包发版资产与 SHA256 校验文件：\n"
                + "\n".join(f"  - {p}" for p in (rel_zip, sha_files[0], patch_zip, sha_files[1])),
                flush=True,
            )

    if os.path.isdir(work_dir):
        shutil.rmtree(work_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
