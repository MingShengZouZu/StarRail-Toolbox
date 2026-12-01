<div align="center">

<img src="web/assets/app.ico" alt="StarRail-Toolbox" width="84" height="84" />

# ✦ StarRail-Toolbox

**《崩坏：星穹铁道》StarRailHub 生态微内核统一工具箱**

多标签内嵌工作台 · 独立窗口一键切换 · 模块商店 · 国内多源测速下载 · 共享底库管理

[![Release](https://img.shields.io/github/v/release/MingShengZouZu/StarRail-Toolbox?style=flat-square&color=e8c46a&label=Release)](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-3b82f6?style=flat-square)](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776ab?style=flat-square)](#%EF%B8%8F-开发者指南)
[![Downloads](https://img.shields.io/github/downloads/MingShengZouZu/StarRail-Toolbox/total?style=flat-square&color=8b7bff&label=Downloads)](https://github.com/MingShengZouZu/StarRail-Toolbox/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/MingShengZouZu/StarRail-Toolbox/ci.yml?branch=main&style=flat-square&label=CI%20Tests)](https://github.com/MingShengZouZu/StarRail-Toolbox/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-MIT-64748b?style=flat-square)](LICENSE)

[立即下载](#-快速开始) · [界面预览](#-界面预览) · [核心优势](#-为什么选择-starrail-toolbox) · [桌面工作台](#-多标签内嵌工作台与桌面交互) · [架构引擎](#-微内核架构与下载托管引擎) · [生态全家桶](#-starrailhub-生态全家桶) · [开发者指南](#%EF%B8%8F-开发者指南) · [常见问题](#-常见问题-faq)

</div>

---

## 📸 界面预览

| 我的模块（大图标启动台） | 多标签内嵌工作台（一键弹出独立窗口） |
| :---: | :---: |
| ![我的模块](web/assets/preview/home.png) | ![多标签内嵌工作台](web/assets/preview/embedded.png) |
| **模块商店（紧凑横向列表 & 开发态保护）** | **设置中心（默认打开方式 & 多源加速测速）** |
| ![模块商店](web/assets/preview/store.png) | ![设置中心](web/assets/preview/settings.png) |

---

## ✨ 为什么选择 StarRail-Toolbox？

| 特性 | 说明 |
| --- | --- |
| **🗂️ 多标签内嵌 + 独立窗口自由切换** | 顶部集成类 Windows 资源管理器多标签栏，各模块以**独立子进程（`--no-gui`）**隔离运行并无缝内嵌；随时点击右上角 `↗ 独立窗口` 弹出，或在设置中更改默认打开模式。 |
| **🧩 微内核与彻底单向解耦** | 生态内所有工具均保持独立开发、独立发版、100% 独立可用；工具箱仅作统一入口与管家，绝不强绑定、绝不互相侵入代码。 |
| **⚡ 毫秒级冷启动与无阻塞探活** | 基于 Windows 内核 `GetTcpTable` 监听端口预检、本地回环免代理与 Win32 单实例快速前置，告别未监听端口连接阻塞，首屏非阻塞即时渲染。 |
| **🚀 国内多源测速与断点续传** | 内置多加速节点并发测速择优（支持手动锁定或自动切源），全链路支持 `Range` 断点续传（`.part`）、SHA256 完整性校验、原子解压回滚与本地 ZIP 导入。 |
| **🛡️ 开发者友好：`.git` 源码保护** | 自动检测含 `.git` 目录的开发态仓库并标记「源码」，后端强制阻止在线覆盖更新与误删卸载，保护开发者本地代码。 |
| **💾 统一共享底库与存档管理** | 遵循 `StarRailHub` 共享数据规范（`bootstrap.json` + `<dataRoot>`），游戏底库与背包/体力存档全生态共享，全机只下载一次。 |

---

## 🚀 快速开始

### 方式一：下载成品桌面版（推荐 · 开箱即用）

无需安装 Python 或任何运行环境，3 步即可使用：

1. 前往 [**Releases 最新版本页**](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest)，下载完整绿色发行包 **`StarRail-Toolbox-<版本>-release.zip`**（约 10 MB）。
2. 解压至任意非系统盘目录（支持中文路径）。
3. 双击根目录下的 **`StarRail-Toolbox.exe`**，确认管理员权限提示即可进入无边框深空工作台。

> [!TIP]
> 已安装旧版本的老用户，升级时只需下载轻量增量包 **`StarRail-Toolbox-<版本>-app-patch.zip`**（约 110 KB）覆盖解压即可，绝不影响已安装模块与用户设置。

### 方式二：源码运行（开发者）

需要 **Python 3.12+**（Windows 使用系统自带 Edge WebView2）：

```powershell
# 克隆仓库
git clone https://github.com/MingShengZouZu/StarRail-Toolbox.git
cd StarRail-Toolbox

# 安装依赖
pip install -r requirements.txt

# 启动无边框统一工具箱
python scripts/toolbox_app.py
```

---

## 🖥️ 多标签内嵌工作台与桌面交互

`StarRail-Toolbox` 基于 Python + `pywebview`（Edge WebView2）构建，深空星轨视觉风格与 `StarRail-MagicData`、`StarRail-Calc`、`StarRailOCR` 保持一致：

- **资源管理器式多标签栏**：在「我的模块」点击任意模块磁贴即可在顶部创建标签页；内嵌模式下子模块自动隐藏自身标题栏，杜绝双标题栏割裂感。
- **可折叠左侧导航栏**：支持在「展开文字（196px）」与「精简纯图标（60px）」两种布局间一键切换，状态自动持久化记忆。
- **真实应用图标直读**：自动读取已安装模块的真实图标文件（`module.json["icon"]` / `web/assets/app.{svg,png,ico}`），无需重复维护图标副本。
- **进程隔离与无残留退出**：每个内嵌模块运行在独立子进程中，关闭标签页或退出工具箱时自动优雅回收由工具箱托管启动的无窗口进程。

### 常用交互操作

| 操作 | 功能 |
| --- | --- |
| 点击模块磁贴 | 按默认模式打开模块（默认在顶部新建内嵌标签页） |
| 悬停磁贴点击 `↗` | 临时以独立桌面窗口打开该模块 |
| 中键点击标签页 / 点 `×` | 关闭对应内嵌标签页并回收托管进程 |
| 右键点击标签页 | 打开快捷菜单（刷新 / 弹出独立窗口 / 关闭 / 关闭其他） |
| 顶栏右侧 `↻` / `↗ 独立窗口` | 刷新当前内嵌模块 / 将当前标签页无缝切换为独立窗口 |
| 点击左下角「收起 / 展开侧边栏」 | 切换展开态与纯图标精简侧边栏 |

---

## 🔄 微内核架构与下载/托管引擎

内置本机轻服务（`127.0.0.1:8730`）统一调度模块发现、多源下载与独立子进程托管：

```mermaid
flowchart LR
  UI["StarRail-Toolbox.exe<br/>(无边框多标签工作台)"] -->|localhost /api/*| SRV["scripts/toolbox_app.py<br/>(本地微内核服务 :8730)"]
  SRV -->|多源测速 / 断点续传| DL["core/downloader.py & mirrors.py<br/>(SHA256 校验 + 原子解压回滚)"]
  SRV -->|独立子进程托管| EMB["core/launcher.py<br/>(--no-gui 无窗口内嵌 / 独立窗口)"]
  SRV -->|底库与存档诊断| HUB["core/datahub.py & paths.py<br/>(bootstrap.json → dataRoot)"]
  EMB --> APPS["MagicData :8731 / Calc :8732 / OCR :8733<br/>(平等独立的平级子应用)"]
  HUB --> CORE["StarRailCore 共享底库 & 背包/体力存档<br/>(全机只下载一次，全生态只读共享)"]
```

---

## 🌌 StarRailHub 生态全家桶

| 模块 | 仓库 | 角色定位 | 默认本地端口 |
| --- | --- | --- | --- |
| **StarRail-Toolbox** | [MingShengZouZu/StarRail-Toolbox](https://github.com/MingShengZouZu/StarRail-Toolbox) | 统一模块管家、多源下载器与多标签内嵌工作台（本仓库） | `127.0.0.1:8730` |
| **StarRail-MagicData** | [MingShengZouZu/StarRail-MagicData](https://github.com/MingShengZouZu/StarRail-MagicData) | 离线视觉图鉴与数据检视端（角色 / 光锥 / 遗器 / 材料） | `127.0.0.1:8731` |
| **StarRail-Calc** | [MingShengZouZu/StarRail-Calc](https://github.com/MingShengZouZu/StarRail-Calc) | 独立养成计算器（材料核算、刷取规划、背包与体力联动） | `127.0.0.1:8732` |
| **StarRailOCR** | [MingShengZouZu/StarRailOCR](https://github.com/MingShengZouZu/StarRailOCR) | 零点击离线背包材料与开拓力 / 燃料 OCR 识别工具 | `127.0.0.1:8733` |
| **StarRailCore** | `MingShengZouZu/StarRailCore`（拆分规划中） | 0 号纯数据与分层素材底库（`core-meta` / `icons-common` / `art-hd`） | 无（纯数据包） |

> 完整的生态边界、共享目录规范、内嵌宿主协议与发版资产标准请参阅：[docs/ECOSYSTEM-SPEC.md](docs/ECOSYSTEM-SPEC.md)。

---

## 🛠️ 开发者指南

### 测试与冒烟验证

```powershell
# 运行单元测试（覆盖注册表、下载器、安装器、启动器、内嵌托管与设置持久化）
pytest -v

# 无窗口本地服务与页面冒烟测试
python scripts/toolbox_app.py --smoke-test
```

### 打包 Windows 独立 EXE 与双发行包

```powershell
pip install pyinstaller

# 仅构建 --onedir 可执行产物
python scripts/build_exe.py

# 一键构建完整发行包 + 增量补丁包 + .sha256 校验文件（输出至 dist/）
python scripts/build_exe.py --release-zips
```

### 子模块接入内嵌协议要点

如需将新模块接入工具箱的多标签内嵌工作台，只需满足 3 项轻量约定（详见 [ECOSYSTEM-SPEC.md](docs/ECOSYSTEM-SPEC.md) 第 5 节）：
1. **支持 `--no-gui` 参数**：仅启动本地 HTTP 服务并注册 `services.json`，不弹出独立窗口；
2. **嵌入态标题栏自隐藏**：前端检测 `?embedded=1` 或 `window.self !== window.top` 时为 `<html>` 添加 `sr-embedded` 类，隐藏自绘标题栏与窗口三键；
3. **探活与声明**：提供 `GET /api/status` 探活接口，并在 `module.json` 中声明 `"supportsEmbed": true`。

---

## 📁 目录结构

```text
StarRail-Toolbox/
├─ LICENSE                    MIT 开源协议
├─ module.json                工具箱自身模块元数据（端口 8730）
├─ requirements.txt           Python 运行依赖（pywebview 等）
├─ config/
│  ├─ registry.json           声明式生态模块注册表（支持远端热更新）
│  └─ mirrors.json            国内多源下载镜像配置
├─ core/
│  ├─ paths.py                bootstrap.json 门牌号解析与跨目录定位
│  ├─ services.py             services.json 服务发现、GetTcpTable 快照与免代理本地请求
│  ├─ registry.py             平级模块探测、.git 开发态识别与真实图标发现
│  ├─ mirrors.py              多镜像源并发测速与自动择优
│  ├─ downloader.py           Range 断点续传、切源重试与 SHA256 校验下载引擎
│  ├─ installer.py            原子解压安装、本地 ZIP 导入与安全卸载
│  ├─ launcher.py             独立进程启动与 --no-gui 内嵌生命周期托管（EmbeddedManager）
│  ├─ datahub.py              共享底库与背包/体力存档诊断
│  └─ settings.py             工具箱偏好持久化（默认打开模式、侧边栏折叠态）
├─ scripts/
│  ├─ toolbox_app.py          pywebview 无边框桌面壳与本地 HTTP API 主入口
│  └─ build_exe.py            PyInstaller --onedir 打包与双发行包构建工具
├─ web/
│  ├─ index.html / style.css / app.js   深空星轨多标签前端工作台
│  └─ assets/                 应用图标（app.ico / app.svg）与界面预览图
├─ docs/
│  └─ ECOSYSTEM-SPEC.md       StarRailHub 全生态架构与 StarRailCore 数据对接规范（v2.1）
└─ tests/                     pytest 自动化测试套件
```

---

## ❓ 常见问题 (FAQ)

<details>
<summary><b>1. 为什么双击 StarRail-Toolbox.exe 会弹出管理员权限（UAC）提示？</b></summary>

生态内的截图/OCR 模块在读取游戏窗口时需要管理员权限。工具箱统一启用 `--uac-admin` 后，由工具箱拉起的所有子模块会自动继承权限，全程只需确认一次 UAC，同时也能避免写入共享目录时触发权限拦截。
</details>

<details>
<summary><b>2. 为什么部分模块在商店里显示「源码」，无法在线更新或卸载？</b></summary>

当工具箱检测到目标模块目录内存在 `.git` 文件夹时，会判定该目录为开发者本地源码仓库，并主动禁用在线覆盖更新与卸载操作以防误删本地代码。如需测试在线安装，请在不含 `.git` 的干净目录中运行。
</details>

<details>
<summary><b>3. 如何在内嵌标签页和独立窗口之间切换？</b></summary>

- **临时切换**：在已打开模块标签页的右上角点击 `↗ 独立窗口`，即可将当前模块切换为独立桌面窗口；或在「我的模块」悬停磁贴点击右上角 `↗`。
- **修改默认方式**：进入左侧「设置」页面，可随时将默认打开方式切换为「工具箱内嵌标签页」或「独立窗口打开」。
</details>

<details>
<summary><b>4. 国内访问 GitHub 下载缓慢或失败怎么办？</b></summary>

工具箱内置多个国内加速镜像源，会在后台自动测速选优；若遇到单节点波动，下载器会自动切换备用源并支持断点续传。你也可以在「设置 → 下载加速镜像」手动测速并锁定节点，或直接导入本地 `.zip` 包完成安装。
</details>

---

## 📄 开源协议与免责声明

- 本项目代码基于 [MIT License](LICENSE) 开源。
- 本项目为《崩坏：星穹铁道》玩家自制开源工具，与米哈游（miHoYo / HoYoverse）无任何官方关联。工具箱仅提供本地模块管理与离线辅助能力，不修改游戏客户端文件、内存数据或网络封包。
