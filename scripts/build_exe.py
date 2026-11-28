#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRail-Toolbox Windows 单文件打包脚本（PyInstaller --onefile --uac-admin --noupx）。

速度与稳定性优化：
  - --noupx：避免 UPX 解压拖慢启动与触发杀软误报；
  - --exclude-module：剥离本机环境中的无关重型库（tkinter/pytest/numpy 等），缩小单文件体积、加快冷启动；
  - 打包完成后自动将可执行文件同步到项目根目录 StarRail-Toolbox.exe，与 StarRail-Calc / StarRail-MagicData 保持一致。
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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


def main() -> int:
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
        "--onefile",
        "--noconsole",
        "--uac-admin",
        "--noupx",
        "--name",
        "StarRail-Toolbox",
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

    dist_exe = os.path.join(dist_dir, "StarRail-Toolbox.exe")
    root_exe = os.path.join(ROOT, "StarRail-Toolbox.exe")
    if os.path.isfile(dist_exe):
        try:
            shutil.copy2(dist_exe, root_exe)
            size_mb = os.path.getsize(root_exe) / (1024 * 1024)
            print(f"打包完成：{root_exe} ({size_mb:.1f} MB)", flush=True)
        except OSError as e:
            print(f"已生成 {dist_exe}，复制到根目录时提示：{e}", flush=True)
    if os.path.isdir(work_dir):
        shutil.rmtree(work_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
