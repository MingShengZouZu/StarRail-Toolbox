<div align="center">

<img src="web/assets/app.ico" alt="StarRailToolbox" width="84" height="84" />

# ✦ StarRailToolbox

**【StarRailHub 生态】《崩坏：星穹铁道》微内核统一工具箱**

多标签内嵌工作台 · 独立窗口一键切换 · 模块商店 · 国内多源测速下载 · `StarRailCore` 三层底库调度

[![Release](https://img.shields.io/github/v/release/MingShengZouZu/StarRail-Toolbox?style=flat-square&color=e8c46a&label=Release)](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-3b82f6?style=flat-square)](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776ab?style=flat-square)](#%EF%B8%8F-开发测试与打包)
[![Downloads](https://img.shields.io/github/downloads/MingShengZouZu/StarRail-Toolbox/total?style=flat-square&color=8b7bff&label=Downloads)](https://github.com/MingShengZouZu/StarRail-Toolbox/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/MingShengZouZu/StarRail-Toolbox/ci.yml?branch=main&style=flat-square&label=CI%20Tests)](https://github.com/MingShengZouZu/StarRail-Toolbox/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-MIT-64748b?style=flat-square)](LICENSE)

[界面预览](#-界面预览) · [生态全家桶](#-starrailhub-生态全家桶) · [核心功能与边界](#-核心功能与边界) · [快速开始](#-快速开始) · [开发与打包](#%EF%B8%8F-开发测试与打包) · [常见问题](#-常见问题-faq)

</div>

---

## 📸 界面预览

| 我的模块（大图标启动台） | 多标签内嵌工作台（一键弹出独立窗口） |
| :---: | :---: |
| ![我的模块](docs/screenshots/home.png) | ![多标签内嵌工作台](docs/screenshots/embedded.png) |
| **模块商店（紧凑横向列表 & 开发态保护）** | **设置中心（默认打开方式 & 多源加速测速）** |
| ![模块商店](docs/screenshots/store.png) | ![设置中心](docs/screenshots/settings.png) |

---

## 🌌 StarRailHub 生态全家桶

`StarRailHub` 全生态采用**彻底单向解耦 + 共享底库**架构：每个应用独立开发、独立发版、100% 可单独运行；统一通过 `StarRailCore` 共享数据底库，由 `StarRailToolbox` 提供可选的一站式装卸、多源更新与多标签内嵌工作台。

| 模块 | 仓库 | 职责定位 | 默认本地端口 |
| --- | --- | --- | --- |
| **StarRailToolbox**（本仓库） | [MingShengZouZu/StarRail-Toolbox](https://github.com/MingShengZouZu/StarRail-Toolbox) | 统一模块管家、多源测速下载器、`StarRailCore` 底库调度与多标签工作台 | `127.0.0.1:8730` |
| **StarRailCore** | [MingShengZouZu/StarRailCore](https://github.com/MingShengZouZu/StarRailCore) | 0 号纯数据与分层素材底库（`core-meta` / `icons-common` / `art-hd`）及契约总源 | 无（纯数据包） |
| **StarRailMagicData** | [MingShengZouZu/StarRailMagicData](https://github.com/MingShengZouZu/StarRailMagicData) | 纯视觉图鉴观察前端（角色 / 光锥 / 遗器 / 材料，零内置数据） | `127.0.0.1:8731` |
| **StarRailCalc** | [MingShengZouZu/StarRail-Calc](https://github.com/MingShengZouZu/StarRail-Calc) | 独立养成计算与刷取规划工作台（材料核算、背包与体力联动） | `127.0.0.1:8732` |
| **StarRailOCR** | [MingShengZouZu/StarRailOCR](https://github.com/MingShengZouZu/StarRailOCR) | 零点击离线背包材料与开拓力 / 燃料 OCR 识别工具 | `127.0.0.1:8733` |
| **StarRailRunner** | `MingShengZouZu/StarRailRunner`（即将公开） | 独立自动化执行器前端（消费刷取计划，驱动外部小助手） | `127.0.0.1:8734` |

> 全生态唯一上游契约规范：[StarRailCore/docs/CONTRACT.md](https://github.com/MingShengZouZu/StarRailCore/blob/main/docs/CONTRACT.md)（本地镜像：[docs/CONTRACT.md](docs/CONTRACT.md)，v2.3）。

---

## ✨ 核心功能与边界

| 维度 | 说明 |
| --- | --- |
| **🗂️ 多标签内嵌 + 独立窗口自由切换** | 顶部采用类 Windows 资源管理器 `42px` 紧凑多标签栏，各模块以**独立操作系统子进程（`--no-gui`）**隔离运行并无缝内嵌；随时点 `↗ 独立窗口` 弹出，或在设置中更改默认打开模式。 |
| **📦 `StarRailCore` 三层底库增量调度** | 自动按已装模块 `requires` 并集同步 `core-meta` / `icons-common` / `art-hd`，逐包校验 `size` + `sha256`、核验磁盘目录非空，并**增量合并原子写入**本地 `<dataRoot>/data/manifest.json`。 |
| **🚀 国内多源并发测速与可靠下载** | 内置多加速镜像源并发测速选优（支持手动锁定与失败自动切源），全链路支持 `Range` 断点续传（`.part`）、SHA256 校验、原子解压回滚与本地 ZIP 导入。 |
| **⚡ 毫秒级冷启动与 `.git` 开发保护** | 基于 Windows 内核 `GetTcpTable` 监听表预检 + 本地回环免代理 + Win32 单实例唤醒；检测到目标目录含 `.git` 时自动标为「源码」并拒绝覆盖更新或误删。 |
| **🧭 明确不做（职责边界）** | **不内置**任何游戏静态数据、图鉴立绘、养成计算逻辑或 OCR 模型；工具箱仅作轻量微内核管家与统一视觉壳。 |

---

## 🚀 快速开始

### 方式一：下载成品桌面版（推荐 · 开箱即用）

1. 前往 [**GitHub Releases 最新版本页**](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest)，下载完整绿色包 `StarRailToolbox-<版本>-release.zip`（首次安装）或轻量增量包 `StarRailToolbox-<版本>-app-patch.zip`（老版本覆盖升级）。
2. 解压至任意非系统盘目录（支持中文路径）。
3. 双击 `StarRailToolbox.exe`，确认管理员权限提示即可进入星穹黑金工作台；首次运行会自动读取或引导设置共享根目录 `<dataRoot>`（如 `D:\StarRailHubData`，指针存于 `%LOCALAPPDATA%\StarRailHub\bootstrap.json`）。

> [!TIP]
> 运行环境要求 Windows 10 / 11（64 位），使用系统自带的 Microsoft Edge WebView2 Runtime，无需安装 Python。

### 方式二：源码运行（开发者）

```powershell
git clone https://github.com/MingShengZouZu/StarRail-Toolbox.git
cd StarRail-Toolbox
pip install -r requirements.txt
python scripts/toolbox_app.py
```

---

## 🛠️ 开发、测试与打包

### 自动化测试与打包命令

```powershell
# 运行单元测试（覆盖注册表 v2.3、三层底库增量合并、下载器、安装器、内嵌托管与设置持久化）
pytest -v

# 无窗口本地服务与页面冒烟验证
python scripts/toolbox_app.py --smoke-test

# 打包 Windows 独立产物 + 双发行包与 .sha256（产物输出至 dist/）
pip install pyinstaller
python scripts/build_exe.py --release-zips
```

<details>
<summary><b>📁 项目目录结构（点击展开）</b></summary>

```text
StarRailToolbox/
├─ LICENSE                    MIT 开源协议
├─ module.json                工具箱自身模块元数据（端口 8730）
├─ requirements.txt           Python 运行依赖（pywebview 等）
├─ config/
│  ├─ registry.json           声明式生态模块注册表（v2.3：coreData + 4 大应用）
│  └─ mirrors.json            国内多源下载镜像配置
├─ core/
│  ├─ coredata.py             StarRailCore 三层底库增量同步与 manifest.json 合并引擎
│  ├─ datahub.py              共享底库、inventory.json（300 体力）与 farm_plan.json 诊断
│  ├─ paths.py                bootstrap.json 门牌号解析与跨目录定位
│  ├─ services.py             services.json 服务发现、GetTcpTable 快照与免代理本地请求
│  ├─ registry.py             平级模块探测、.git 开发态保护与真实图标发现
│  ├─ mirrors.py              多镜像源并发测速与自动择优
│  ├─ downloader.py           Range 断点续传、切源重试与 SHA256 校验下载引擎
│  ├─ installer.py            原子解压安装、本地 ZIP 导入与安全卸载
│  ├─ launcher.py             独立进程启动与 --no-gui 内嵌生命周期托管（EmbeddedManager）
│  └─ settings.py             工具箱偏好持久化（默认打开模式、侧边栏折叠态）
├─ scripts/
│  ├─ toolbox_app.py          pywebview 无边框桌面壳与本地 HTTP API 主入口（§4.2 安全基线）
│  └─ build_exe.py            PyInstaller --onedir 打包与双发行包构建工具
├─ web/
│  ├─ index.html / style.css / app.js   StarRailHub Design System v1 星穹黑金工作台
│  └─ assets/                 黑金同构应用图标（app.svg / app.ico）
├─ docs/
│  ├─ CONTRACT.md             全生态契约只读镜像（v2.3）
│  └─ screenshots/            最新无边框暗色实机截图
└─ tests/                     pytest 自动化测试套件
```

</details>

---

## ❓ 常见问题 (FAQ)

<details>
<summary><b>1. 为什么双击启动时会弹出管理员权限（UAC）提示？</b></summary>

生态内的 OCR 与执行器模块读取游戏窗口需要管理员权限。工具箱统一启用 `--uac-admin` 后，由工具箱拉起的所有子模块会自动继承权限，全程只需确认一次 UAC，同时避免写入 `<dataRoot>` 时被权限拦截。
</details>

<details>
<summary><b>2. 为什么部分模块在商店里显示「源码」，无法在线更新或卸载？</b></summary>

工具箱检测到目标模块目录内存在 `.git` 文件夹时，会判定为开发者本地源码仓并主动禁用在线覆盖与卸载，防止误删代码。
</details>

<details>
<summary><b>3. 如何在内嵌标签页和独立窗口之间切换？</b></summary>

在已打开模块标签页右上角点击 `↗ 独立窗口` 可临时弹出；在左侧「设置 → 模块默认打开方式」可随时切换默认模式。
</details>

---

## 📄 免责声明与开源协议

- 本项目代码基于 [MIT License](LICENSE) 开源。
- 《崩坏：星穹铁道》相关美术与文本版权归属米哈游（miHoYo / HoYoverse），本项目为玩家自制非商业开源辅助工具，不修改游戏客户端文件、内存数据或网络封包。
