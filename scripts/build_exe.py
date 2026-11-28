#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StarRail-Toolbox Windows 单文件打包脚本（PyInstaller --onefile --uac-admin）。"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    entry = os.path.join(ROOT, "toolbox_app.py")
    web_dir = os.path.join(ROOT, "web")
    cfg_dir = os.path.join(ROOT, "config")
    mod_json = os.path.join(ROOT, "module.json")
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
        "--name",
        "StarRail-Toolbox",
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
        entry,
    ]
    print("执行打包命令：", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
