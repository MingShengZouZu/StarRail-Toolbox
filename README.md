<div align="center">
  <img src="web/assets/app.svg" width="84" height="84" alt="StarRail-Toolbox Logo" />
  <h1>StarRail-Toolbox</h1>
  <p><strong>《崩坏：星穹铁道》StarRailHub 生态微内核统一工具箱</strong></p>
  <p>模块启动台 · 多标签内嵌工作台 · 模块商店 · 国内多源测速下载器 · 共享底库管理</p>

  <p>
    <a href="https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest">
      <img src="https://img.shields.io/github/v/release/MingShengZouZu/StarRail-Toolbox?style=flat-square&color=5865F2&label=Release" alt="Latest Release" />
    </a>
    <a href="https://github.com/MingShengZouZu/StarRail-Toolbox/actions/workflows/ci.yml">
      <img src="https://img.shields.io/github/actions/workflow/status/MingShengZouZu/StarRail-Toolbox/ci.yml?style=flat-square&label=CI" alt="CI Status" />
    </a>
    <a href="https://github.com/MingShengZouZu/StarRail-Toolbox/releases">
      <img src="https://img.shields.io/github/downloads/MingShengZouZu/StarRail-Toolbox/total?style=flat-square&color=10B981&label=Downloads" alt="Downloads" />
    </a>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?style=flat-square" alt="Platform" />
    <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square" alt="Python" />
  </p>

  <p>
    <a href="#-核心特性">核心特性</a> ·
    <a href="#-快速上手">快速上手</a> ·
    <a href="#-starrailhub-生态全家桶">生态全家桶</a> ·
    <a href="#-目录与架构">目录与架构</a> ·
    <a href="#-开发与构建">开发与构建</a> ·
    <a href="#-常见问题">常见问题</a>
  </p>
</div>

---

## 简介

`StarRail-Toolbox` 是 `StarRailHub` 生态的统一入口与微内核管理器。生态内每个工具模块都保持**独立开发、独立发版、100% 独立可用**；通过工具箱，你可以一站式完成模块安装、国内多源加速更新、共享底库维护，并在同一窗口内以**资源管理器式多标签页**流畅使用各个模块。

---

## ✨ 核心特性

- **🗂️ 多标签内嵌工作台 + 一键独立窗口**
  - 顶部集成类 Windows 资源管理器多标签栏，支持点击切换、中键/右键关闭、一键刷新（`↻`）与一键弹出独立窗口（`↗ 独立窗口`）。
  - 各模块仍以**独立操作系统子进程（`--no-gui`）**隔离运行，崩溃互不影响；可在「设置」中自由指定默认打开模式（内嵌显示 / 独立窗口）。
- **🧭 简洁工作台与可折叠侧边栏**
  - 侧边栏支持「展开文字 / 精简纯图标」一键折叠并持久化记忆。
  - **我的模块**：大图标启动磁贴，直接读取并展示已安装模块的真实应用图标。
  - **模块商店**：紧凑横向列表，清晰展示模块简介、版本状态、依赖关系与一键安装/更新操作。
- **⚡ 毫秒级冷启动与无阻塞探活**
  - 启动期采用 Win32 `FindWindowW` 单实例快速唤醒与内核 `GetTcpTable` 监听端口快照预检，避免 Windows 未监听端口的 TCP 超时阻塞；本地回环请求强制绕过系统代理，首屏非阻塞即时渲染。
- **🚀 国内多源并发测速与可靠下载**
  - 内置多加速镜像源（GHFast、GHProxy 及 GitHub 直连兜底），支持并发测速自动择优或手动锁定。
  - 全链路支持 `Range` 断点续传（`.part`）、失败自动切源、SHA256 完整性校验、原子解压与失败回滚，并支持本地 ZIP 离线导入。
- **🛡️ 开发者友好：`.git` 源码保护**
  - 自动识别含 `.git` 目录的开发态仓库并标记为「开发态」，后端强制禁止在线覆盖更新与卸载删除，避免误伤本地开发代码。
- **💾 统一共享底库与用户存档**
  - 遵循 `StarRailHub` 共享数据目录规范，游戏基础数据与背包/开拓力存档全生态共享，数据底库全机只下载一次，卸载重装模块不丢存档。

---

## 🚀 快速上手

### 方式一：普通用户下载（推荐）

1. 前往 [**GitHub Releases**](https://github.com/MingShengZouZu/StarRail-Toolbox/releases/latest) 页面。
2. 首次安装请下载完整绿色包 `StarRail-Toolbox-<版本>-release.zip`（如已安装旧版仅需增量升级，可下载轻量补丁包 `StarRail-Toolbox-<版本>-app-patch.zip` 覆盖）。
3. 解压至任意非系统盘目录，双击 `StarRail-Toolbox.exe` 启动即可。

> **运行环境**：Windows 10 / 11（64 位），依赖系统内置的 Microsoft Edge WebView2 Runtime（Win11 默认自带）。

### 方式二：开发者源码运行

```powershell
git clone https://github.com/MingShengZouZu/StarRail-Toolbox.git
cd StarRail-Toolbox
pip install -r requirements.txt
python scripts/toolbox_app.py
```

---

## 🌌 StarRailHub 生态全家桶

所有模块均遵循统一架构规范，既可单独下载使用，也可由 `StarRail-Toolbox` 统一托管与内嵌运行：

| 模块 | 仓库 | 职责说明 | 默认本地端口 |
|---|---|---|---|
| **StarRail-Toolbox** | [MingShengZouZu/StarRail-Toolbox](https://github.com/MingShengZouZu/StarRail-Toolbox) | 统一模块管家、多源下载器与多标签内嵌工作台（本仓库） | `127.0.0.1:8730` |
| **StarRail-MagicData** | [MingShengZouZu/StarRail-MagicData](https://github.com/MingShengZouZu/StarRail-MagicData) | 离线视觉图鉴与数据检视端（角色 / 光锥 / 遗器 / 材料） | `127.0.0.1:8731` |
| **StarRail-Calc** | [MingShengZouZu/StarRail-Calc](https://github.com/MingShengZouZu/StarRail-Calc) | 独立养成计算器（材料核算、刷取规划、背包与体力联动） | `127.0.0.1:8732` |
| **StarRailOCR** | [MingShengZouZu/StarRailOCR](https://github.com/MingShengZouZu/StarRailOCR) | 零点击离线背包材料与开拓力 / 燃料 OCR 识别工具 | `127.0.0.1:8733` |
| **StarRailCore** | `MingShengZouZu/StarRailCore`（拆分规划中） | 0 号纯数据与分层素材底库（`core-meta` / `icons-common` / `art-hd`） | 无（纯数据包） |

> 完整的生态边界、共享目录规范、内嵌宿主协议与发版资产标准请参阅：[docs/ECOSYSTEM-SPEC.md](docs/ECOSYSTEM-SPEC.md)。

---

## 📁 目录与架构

### 推荐平级布局

开发态与绿色便携运行态统一采用平级目录结构：

```text
StarRailHub/
├── StarRail-Toolbox/        # 统一主程序壳 / 模块商店 / 下载器 / 多标签工作台
├── StarRail-MagicData/      # 离线视觉图鉴与数据检视端
├── StarRail-Calc/           # 独立养成计算器
└── StarRailOCR/             # 背包材料与开拓力 OCR 识别工具
```

### 共享数据目录（`<dataRoot>`）

通过 `%LOCALAPPDATA%\StarRailHub\bootstrap.json`（或环境变量 `STARRAIL_HUB_HOME`）指向用户自选的数据根目录，避免占用 C 盘空间：

```text
<dataRoot>/
├── data/                    # 共享游戏底库与素材（manifest.json / data.json / assets/）
├── user/                    # 共享用户存档（inventory.json / owned.json / settings.json）
├── cache/                   # 各模块独立 WebView2 缓存与 UI 偏好设置
├── logs/                    # 统一运行与异常日志
└── services.json            # 本地活跃模块运行时服务发现表
```

---

## 🛠️ 开发与构建

### 运行测试与冒烟检查

```powershell
# 运行单元测试
pytest -v

# 无窗口本地服务冒烟验证
python scripts/toolbox_app.py --smoke-test
```

### 打包 Windows 发行版

```powershell
pip install pyinstaller

# 仅构建 --onedir 可执行产物
python scripts/build_exe.py

# 一键构建完整发行包 + 增量补丁包 + SHA256 校验文件（输出至 dist/）
python scripts/build_exe.py --release-zips
```

### 子模块接入内嵌协议要点

如需将新模块接入工具箱的多标签内嵌工作台，只需满足 3 项轻量约定（详见 [ECOSYSTEM-SPEC.md](docs/ECOSYSTEM-SPEC.md) 第 5 节）：
1. 支持 `--no-gui` 参数：仅启动本地 HTTP 服务，不弹出独立窗口；
2. 检测 `?embedded=1` 或 `window.self !== window.top` 时为 `<html>` 添加 `sr-embedded` 类并隐藏自绘标题栏；
3. 提供 `GET /api/status` 探活接口，并在 `module.json` 中声明 `"supportsEmbed": true`。

---

## ❓ 常见问题

<details>
<summary><strong>为什么启动时会弹出管理员权限（UAC）提示？</strong></summary>

生态内的截图/OCR 等工具在读取游戏窗口时需要管理员权限。工具箱统一启用 `--uac-admin` 后，由工具箱拉起的所有子模块会自动继承权限，全程只需确认一次 UAC，同时也能避免写入共享目录时触发权限拦截。
</details>

<details>
<summary><strong>为什么某些模块显示「开发态」，无法在线更新或卸载？</strong></summary>

当工具箱检测到目标模块目录内存在 `.git` 文件夹时，会判定该目录为开发者本地源码仓库，并主动禁用覆盖更新与卸载操作以防止数据丢失。如需测试在线安装，请在不含 `.git` 的干净目录中运行。
</details>

<details>
<summary><strong>如何在内嵌标签页和独立窗口之间切换？</strong></summary>

- **临时弹出**：在已打开模块标签页的右上角点击 `↗ 独立窗口`，即可将当前模块切换为独立桌面窗口。
- **修改默认行为**：进入左侧「设置」页面，可随时将默认打开模式切换为「工具箱内嵌显示」或「独立窗口打开」。
</details>

<details>
<summary><strong>国内访问 GitHub 下载缓慢或失败怎么办？</strong></summary>

工具箱内置多个国内加速镜像源，会在后台自动测速选优；若遇到单节点波动，下载器会自动切换备用源并支持断点续传。你也可以在「下载任务 / 设置」页面手动指定节点，或直接导入本地 `.zip` 包完成安装。
</details>

---

## 📄 免责声明

本项目为《崩坏：星穹铁道》玩家自制开源工具，与米哈游（miHoYo / HoYoverse）无任何官方关联。工具箱仅提供本地模块管理与离线辅助能力，不修改游戏客户端文件、内存数据或网络封包。
