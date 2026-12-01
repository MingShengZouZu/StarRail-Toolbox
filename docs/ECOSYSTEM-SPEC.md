# StarRailHub 生态架构与共享数据规范（v1.1）

> 本文档定义 `StarRailHub` 全生态（`StarRail-Toolbox`、`StarRailCore`、`StarRail-MagicData`、`StarRail-Calc`、`StarRailOCR` 及未来任意独立模块）的**模块化边界、0 号纯数据底库协议、轻 Core 机制、用户自选数据目录规范、Toolbox 内嵌宿主协议与发版契约**。可直接同步至各独立仓库作为统一开发基准。

---

## 1. 生态定位与职责边界（彻底单向解耦）

```text
               ┌──────────────────────────────────────┐
               │           StarRail-Toolbox           │  ← 唯一模块管家与可选工作台（:8730）
               │  商店 / 多源下载 / 安装卸载 / 多标签内嵌 │    负责模块治理、底库同步与统一启动
               └──────┬───────────┬───────────┬───────┘
                      │ 管理/托管  │ 管理/托管  │ 管理/托管
                      ▼           ▼           ▼
       ┌────────────────┐ ┌──────────────┐ ┌──────────────┐
       │StarRail-MagicData│ │StarRail-Calc │ │ StarRailOCR  │ ← 平等的独立子应用
       │   视觉图鉴端    │ │  养成计算器   │ │ 背包/体力OCR │   (:8731 / :8732 / :8733)
       └────────┬───────┘ └──────┬───────┘ └──────┬───────┘
                └────────────────┼────────────────┘
                                 ▼ 只读消费 / 按需拉取
               ┌──────────────────────────────────────┐
               │        0 号纯数据底库：StarRailCore     │  ← 独立纯数据仓库（无 GUI / 无常驻端口）
               │   core-meta / icons-common / art-hd  │    落盘至 <dataRoot>/data/
               └──────────────────────────────────────┘
                                 │
                                 ▼
               ┌──────────────────────────────────────┐
               │   StarRailHub Core（轻库 + 共享目录）  │
               │  bootstrap.json → <用户自选 dataRoot> │
               └──────────────────────────────────────┘
```

### 核心原则
1. **无强制中心宿主**：`StarRail-Toolbox`、`StarRail-MagicData`、`StarRail-Calc`、`StarRailOCR` 及未来新模块**全部是平等的独立应用**。用户哪怕只下载其中任意 1 个模块，也必须能 **100% 独立启动和使用**。
2. **数据与程序彻底分离（0 号底库 `StarRailCore`）**：静态游戏数据与美术素材独立拆出至纯数据仓库 `MingShengZouZu/StarRailCore`，仅随游戏版本更新发版；全生态所有模块共享 `<dataRoot>/data/` 同一份底库，全机只下载一次。
3. **MagicData 专注视觉图鉴**：`StarRail-MagicData` 剥离模块治理与底库唯一持有者负担，演进为轻量视觉图鉴与数据检视端（与 `Calc`、`OCR` 平级消费 `StarRailCore`，过渡期保留本地兜底兼容）。
4. **Toolbox 接管治理与可选工作台**：`StarRail-Toolbox` 负责注册表管理、国内多源测速下载、增量更新、开发态 `.git` 保护，以及**独立子进程隔离的标签页内嵌宿主**（支持一键切换独立窗口）。
5. **Core 极轻化（类 MAAFramework 依赖库模式）**：不要求用户单独安装 `Core.exe`；`starrail-core` 作为极轻的共享规范/库被各模块内置，配合本机共享目录实现零配置互通。

### 全生态标准端口与角色分配

| 模块 ID | 仓库名 | 角色 | 类型 | 默认本地端口 |
|---|---|---|---|---|
| `toolbox` | `MingShengZouZu/StarRail-Toolbox` | 统一模块管家 / 下载器 / 多标签工作台 | `standalone-app` | `127.0.0.1:8730` |
| `core` | `MingShengZouZu/StarRailCore` | 0 号纯数据与分层素材底库 | `data-pack` | 无（`0`） |
| `magicdata` | `MingShengZouZu/StarRail-MagicData` | 离线视觉图鉴与数据检视端 | `standalone-app` | `127.0.0.1:8731` |
| `calc` | `MingShengZouZu/StarRail-Calc` | 独立养成计算与刷取规划工作台 | `standalone-app` | `127.0.0.1:8732` |
| `ocr` | `MingShengZouZu/StarRailOCR` | 零点击背包材料与开拓力 OCR 识别工具 | `standalone-app` | `127.0.0.1:8733` |

---

## 2. 统一数据与缓存目录规范（借鉴胡桃工具箱）

### 2.1 C 盘“门牌号”指针文件（唯一固定路径）
所有模块启动时，按以下固定优先级定位生态总数据目录 `<dataRoot>`：

1. **环境变量**：`STARRAIL_HUB_HOME`（若存在且非空，最高优先级，便于开发/测试隔离）
2. **门牌号指针文件**：`%LOCALAPPDATA%\StarRailHub\bootstrap.json`
   ```json
   {
     "schema": "starrail-hub-bootstrap-v1",
     "dataRoot": "D:\\StarRailHubData"
   }
   ```
3. **首次引导回退**：若未配置 `bootstrap.json`，首次启动引导用户选择目录（默认建议非 C 盘目录），确认后写入 `bootstrap.json`。

> **设计收益**：
> - 无论各模块解压在哪个盘或文件夹，只需读取 ~100 字节的 `bootstrap.json` 即可瞬间共享同一份底库与用户存档。
> - **首次引导全局只弹一次**：谁先启动谁引导，后续模块静默读取。
> - **不污染 C 盘**：99.9% 的体积（底库素材、WebView2 缓存、存档、日志）全部落在 `<dataRoot>`；C 盘仅留 `bootstrap.json` 及必要时的 `pythonnet_rt`（~500 KB，仅程序路径含中文时生成）。

### 2.2 `<dataRoot>` 内部标准目录树
```text
<dataRoot>/                          # 例如 D:\StarRailHubData
├── data/                            # 0 号共享底库（由 StarRailCore 分包落盘）
│   ├── manifest.json                # 底库版本清单与各分包校验元数据（starrail-core-v1）
│   ├── data.json                    # 全量角色/光锥/材料/遗器/行迹/配装/曲线
│   ├── data.js                      # 兼容前端直接脚本加载（可选）
│   ├── srdata.js                    # 兼容工具辅助层（可选）
│   └── assets/                      # 共享图标与立绘素材
│       ├── icons/                   # icons-common.zip（64px/128px 材料/头像/小图标）
│       └── art/                     # art-hd.zip（高清角色立绘/光锥卡面/背景图，按需下载）
├── user/                            # 共享用户动态存档（独立于任何模块本体，卸载重装不丢数据）
│   ├── inventory.json               # 背包材料库存 + 体力（Calc / OCR / 未来模块共享）
│   ├── owned.json                   # 已拥有角色与练度配置
│   └── settings.json                # 生态级偏好设置
├── cache/                           # 各模块独立运行缓存与本地 UI 偏好（互不锁文件）
│   ├── toolbox/                     # Toolbox 的 WebView2 profile 与 settings.json
│   ├── magicdata/                   # MagicData 的 WebView2 profile
│   ├── calc/                        # Calc 的 WebView2 profile
│   └── ocr/                         # OCR 的 WebView2 profile 与临时截图缓存
├── logs/                            # 统一运行与崩溃日志
│   ├── toolbox.log
│   ├── magicdata.log
│   ├── calc.log
│   └── ocr.log
└── services.json                    # 运行时服务发现表（记录活跃模块端口/PID/版本）
```

> 若通过 `StarRail-Toolbox` 下载安装模块，模块程序本体可默认存放在平级目录或 `<dataRoot>/apps/<dirName>/`。

---

## 3. 0 号纯数据底库规范（`StarRailCore`）

仓库地址：`MingShengZouZu/StarRailCore`（取代早期规划名 `StarRail-DataHub`）。

### 3.1 三层按需分包模型
为避免轻量工具（如 `Calc`、`OCR`）被迫下载数百 MB 高清立绘，底库按体积与消费场景拆为 3 个独立 Release 压缩包，均落盘并合并至 `<dataRoot>/data/`：

| 分包标识 | Release 资产名 | 内容 | 典型体积 | 主要消费模块 |
|---|---|---|---|---|
| `core-meta` | `core-meta.zip` | `manifest.json`、`data.json`、`data.js`、`srdata.js` | 数 MB（必选） | 全生态所有模块 |
| `icons-common` | `icons-common.zip` | 64px / 128px 材料图标、角色头像、光锥/遗器小图标 | 中等 | `Calc`、`OCR`、`MagicData` |
| `art-hd` | `art-hd.zip` | 高清角色立绘、光锥卡面、背景与装饰大图 | 较大（按需） | `MagicData` 等视觉模块 |

> 每个分包发版时**必须同步上传对应的 `.sha256` 校验文件**（如 `core-meta.zip.sha256`），解压采用临时目录校验 + 原子替换，禁止在校验失败时污染现有底库。

### 3.2 `<dataRoot>/data/manifest.json` 清单格式
```json
{
  "schema": "starrail-core-v1",
  "version": "3.2.0-20261201",
  "gameVersion": "3.2",
  "updatedAt": "2026-12-01T08:00:00Z",
  "packs": {
    "core-meta": {
      "version": "3.2.0-20261201",
      "asset": "core-meta.zip",
      "sha256": "<64-char-hex>",
      "size": 3145728
    },
    "icons-common": {
      "version": "3.2.0-20261201",
      "asset": "icons-common.zip",
      "sha256": "<64-char-hex>",
      "size": 41943040
    },
    "art-hd": {
      "version": "3.2.0-20261201",
      "asset": "art-hd.zip",
      "sha256": "<64-char-hex>",
      "size": 262144000
    }
  }
}
```
- **增量更新判定**：更新器比对远端 `manifest.json` 与本地 `<dataRoot>/data/manifest.json` 中各 `packs[name]` 的 `version` 与 `sha256`，仅重新下载发生变更且用户已订阅的分包。
- **模块按需声明**：各业务模块可在 `module.json` 或注册表中通过 `"dataPacks": ["core-meta", "icons-common"]` 声明所需分包，Toolbox 安装模块时自动补齐缺失分包。

---

## 4. 轻 Core（`starrail-core`）规范

`starrail-core` 是各模块共同遵循的轻量公共能力层，严禁塞入重型业务依赖（如 OCR 推理引擎、UI 框架）。

### 4.1 必须包含的 4 项基础能力
1. **目录定位器（Bootstrap Resolver）**
   - 读取 `STARRAIL_HUB_HOME` → `%LOCALAPPDATA%\StarRailHub\bootstrap.json`。
   - 提供 `get_data_root()`、`get_data_dir()`、`get_user_dir()`、`get_cache_dir(app_id)`、`get_log_path(app_id)`。
2. **多级兜底数据加载链（保障单模块 100% 独立可用）**
   任意业务模块读取 `data.json` 与共享图标时按以下优先级：
   1. 环境变量 `STARRAIL_DATA_DIR`（显式覆盖，开发/调试优先）
   2. 共享底库目录 `<dataRoot>/data/`（`StarRailCore` 标准落盘位置，**首选权威源**）
   3. 本机运行中的 `MagicData` HTTP 服务（查 `services.json`，过渡期兼容）
   4. 同级目录 `../StarRail-MagicData/web/`（兼容旧开发布局）
   5. 模块自带最小兜底数据，或一键从 `StarRailCore` Release 拉取 `core-meta.zip` 写入 `<dataRoot>/data/`
3. **共享用户存档读写（带乐观锁版本号 `rev`）**
   - `inventory.json` 统一结构：
     ```json
     {
       "schema": "starrail-inventory-v1",
       "rev": 12,
       "updatedAt": "2026-12-01T08:00:00Z",
       "source": "calc",
       "items": { "110111": 45 },
       "stamina": { "current": 180, "max": 240, "reserve": 1200 }
     }
     ```
   - 写入必须采用「写临时文件 + 原子 `os.replace`」，避免多模块并发读写损坏文件。
4. **运行时服务发现（`services.json`）**
   - 模块启动本地 HTTP 服务后注册到 `<dataRoot>/services.json`，退出时注销；读取方须结合 PID 或 `/api/status` 探活：
     ```json
     {
       "toolbox": { "url": "http://127.0.0.1:8730", "pid": 10001, "version": "0.1.0" },
       "magicdata": { "url": "http://127.0.0.1:8731", "pid": 12345, "version": "1.4.0" },
       "calc": { "url": "http://127.0.0.1:8732", "pid": 23456, "version": "1.1.1" },
       "ocr": { "url": "http://127.0.0.1:8733", "pid": 34567, "version": "1.0.0" }
     }
     ```

### 4.2 Windows 本地探活与冷启动性能约定
1. **先查内核监听表，禁止盲连未开启端口**：Windows 对未监听的 `127.0.0.1` 端口发起 TCP 连接会产生 0.5s~2s 的 SYN 重试阻塞。批量探活前**必须**通过 `iphlpapi.GetTcpTable` 一次性获取本机 `LISTEN` 端口集合（耗时 < 1 ms），仅对确已监听的端口发起 HTTP 请求（若受限沙箱返回非 0 错误码，再平滑降级为直接探测）。
2. **本地回环请求强制绕过系统代理**：访问 `127.0.0.1` / `localhost` 必须显式使用 `ProxyHandler({})`（不读 Windows 注册表代理），避免 Clash/v2ray 等本地代理造成额外延迟或 502 劫持。
3. **单实例毫秒级唤醒**：优先通过 Win32 `FindWindowW` 按窗口标题前置已有实例，其次查 `services.json` 校验 PID，避免启动阶段执行阻塞式全端口扫描。
4. **首屏非阻塞渲染**：桌面前端严禁将远端网络请求（如镜像测速、GitHub Release 查询）阻塞在首屏初始化链路中，必须先渲染本地状态，后台延迟异步刷新。

### 4.3 Windows 桌面打包公共底座
所有使用 `PyInstaller + pywebview` 的独立模块统一遵循：
1. **打包模式**：优先 `--onedir`（零解压秒开），配合同级 `<exe>.config` 开启 `<loadFromRemoteSources enabled="true"/>`，防止低完整性目录或浏览器下载解压后的 `Zone.Identifier` 触发 `.NET 0x80131515` 异常。
2. **中文路径兼容**：初始化 `pywebview` 前将 `pythonnet/runtime` 镜像至纯 ASCII 路径（`%LOCALAPPDATA%\StarRailHub\pythonnet_rt`）。
3. **统一提权策略（`--uac-admin`）**：桌面版打包统一启用 `--uac-admin`，避免共享目录写入与游戏窗口截图/OCR 权限受限；由管理员权限的 `StarRail-Toolbox` 拉起子模块时自动继承权限，全程仅需一次 UAC 确认。

---

## 5. Toolbox 内嵌宿主与模块图标协议

### 5.1 独立子进程隔离 + 多标签页内嵌协议
`StarRail-Toolbox` 支持两种打开模式（由用户在「设置」中配置 `defaultOpenMode: "embedded" | "window"`，存于 `<dataRoot>/cache/toolbox/settings.json`）：
- **内嵌标签模式（默认）**：Toolbox 以无窗口模式（`--no-gui`）拉起目标模块的**独立子进程**，待其本地 HTTP 服务就绪后，在 Toolbox 主窗口顶部资源管理器式多标签栏中创建标签页，以 `<iframe src="http://127.0.0.1:<port>/?embedded=1">` 渲染。进程与内存完全隔离，崩溃互不影响；工具栏提供刷新（`↻`）与一键弹出为独立窗口（`↗ 独立窗口`），退出 Toolbox 时自动回收由其托管启动的无窗口子进程。
- **独立窗口模式**：直接拉起目标模块自带的 `pywebview` 独立窗口。

**支持内嵌的子模块须满足以下 3 项约定**：
1. **支持 `--no-gui` 启动参数**：仅启动本地 HTTP 服务并注册 `services.json`，不创建原生窗口，收到终止信号（`SIGTERM` / `terminate`）时优雅退出。
2. **嵌入态隐藏自定义标题栏**：前端启动时检测 `new URLSearchParams(location.search).get('embedded') === '1' || window.self !== window.top`，若为真则给 `document.documentElement` 添加 `sr-embedded` 类，通过 CSS 隐藏自身顶栏标题与最小化/最大化/关闭按钮，避免与 Toolbox 标签栏出现双重标题栏。
3. **注册声明**：在 `module.json` 或 Toolbox 注册表中声明 `"supportsEmbed": true`。

### 5.2 模块应用图标发现规范
Toolbox 的「我的模块」大图标启动台与「模块商店」列表直接展示已安装模块的真实图标（由 `/api/modules/<id>/icon` 提供），按以下优先级自动发现：
1. `module.json` 中显式声明的 `"icon"` 相对路径（如 `"web/assets/app.svg"`）
2. 模块目录内标准约定路径（优先矢量 `svg`，其次 `png`、`ico`）：
   - `web/assets/app.{svg,png,ico}`
   - `assets/app.{svg,png,ico}`
   - `_internal/web/assets/app.{svg,png,ico}`
   - `web/app.{svg,png,ico}`
   - `app.{svg,png,ico}`
3. 若均不存在，由 Toolbox 回退至内置分类 SVG 图标。

---

## 6. 子模块对外稳定 HTTP 契约（示例：`StarRail-MagicData`）

各独立子应用对外暴露统一风格的本地 HTTP 探活与业务接口。以 `StarRail-MagicData`（`http://127.0.0.1:8731`）为例，仅保留数据与图鉴相关稳定端点（不包含任何 `/api/modules*` 路由）：

| 端点 | 方法 | 用途 |
|---|---|---|
| `/api/status` | `GET` | **全生态通用**服务存活探针、软件版本与数据元信息 |
| `/data.json` | `GET` | 全量游戏核心数据（带 `ETag`，过渡期兼容） |
| `/assets/*` | `GET` | 本地化图标与角色立绘素材（`ETag` + `Cache-Control: max-age=604800`） |
| `/api/inventory` | `GET` / `POST` | 共享背包材料与体力读写接口 |
| `/api/inventory/clear` | `POST` | 清空共享库存 |
| `/api/update*` | `GET` / `POST` | 游戏数据拉取更新与进度查询 |
| `/api/app/*` | `GET` / `POST` | 模块本体版本检查、更新与回滚 |

> **通用约定**：所有支持 Toolbox 探活的桌面子模块均须实现 `GET /api/status` 并返回 JSON（至少包含 `ok` 或 `status` 与 `version` 字段）。

---

## 7. `StarRail-Toolbox` 模块注册表规范（v2）

`StarRail-Toolbox` 使用声明式注册表 `config/registry.json`（支持远端热更新），标准结构如下：

```json
{
  "schema": "starrail-toolbox-registry-v2",
  "updatedAt": "2026-12-01T08:00:00Z",
  "remoteUrl": "https://raw.githubusercontent.com/MingShengZouZu/StarRail-Toolbox/main/config/registry.json",
  "modules": [
    {
      "id": "magicdata",
      "dirName": "StarRail-MagicData",
      "aliases": ["StarRail MagicData"],
      "name": "崩铁图鉴与数据底库",
      "category": "app",
      "repo": "MingShengZouZu/StarRail-MagicData",
      "type": "standalone-app",
      "supportsEmbed": true,
      "port": 8731,
      "defaultExe": "StarRail-MagicData.exe",
      "defaultLauncher": "scripts/desktop.py",
      "detectFiles": ["web/data.json", "scripts/desktop.py"],
      "dataPacks": ["core-meta", "icons-common", "art-hd"],
      "assetPattern": "StarRailData-*-release.zip",
      "patchPattern": "StarRailData-*-app-patch.zip",
      "checksumPattern": "*.sha256",
      "maxSizeMB": 300
    },
    {
      "id": "calc",
      "dirName": "StarRail-Calc",
      "name": "养成计算器",
      "category": "app",
      "repo": "MingShengZouZu/StarRail-Calc",
      "type": "standalone-app",
      "supportsEmbed": true,
      "port": 8732,
      "defaultExe": "StarRail-Calc.exe",
      "defaultLauncher": "calc_app.py",
      "detectFiles": ["module.json", "calc_app.py"],
      "requires": ["core-data"],
      "optional": ["inventory.scan", "stamina.scan"],
      "dataPacks": ["core-meta", "icons-common"],
      "assetPattern": "StarRail-Calc-*-release.zip",
      "patchPattern": "StarRail-Calc-*-app-patch.zip",
      "checksumPattern": "*.sha256",
      "maxSizeMB": 120
    },
    {
      "id": "ocr",
      "dirName": "StarRailOCR",
      "aliases": ["StarRail-OCR"],
      "name": "背包与开拓力 OCR",
      "category": "tool",
      "repo": "MingShengZouZu/StarRailOCR",
      "type": "standalone-app",
      "supportsEmbed": true,
      "port": 8733,
      "defaultExe": "StarRail-OCR.exe",
      "defaultLauncher": "ocr_app.py",
      "detectFiles": ["module.json", "ocr_app.py"],
      "provides": ["inventory.scan", "stamina.scan"],
      "dataPacks": ["core-meta", "icons-common"],
      "assetPattern": "StarRailOCR-*-release.zip",
      "patchPattern": "StarRailOCR-*-app-patch.zip",
      "checksumPattern": "*.sha256",
      "maxSizeMB": 500
    }
  ]
}
```

**关键保护规则（Toolbox 强制执行）**：
- 安装/覆盖/卸载目标目录前，若检测到目录内存在 `.git`（开发态源码仓库），**必须拒绝操作并返回明确提示**，防止误覆盖或误删开发者本地仓库。
- 下载安装必须支持多源镜像回退、`Range` 断点续传、SHA256 校验与原子替换回滚。

---

## 8. 发版资产规范

### 8.1 桌面应用仓库：双包齐发 + SHA256
生态内所有桌面应用仓库发布正式 GitHub Release（如 `v0.1.0`）时，**必须同时构建并上传两类压缩包及对应的 `.sha256` 校验文件**：

1. **完整绿色发行包（`*-<ver>-release.zip` + `.sha256`）**
   - 面向**新用户**与 **`StarRail-Toolbox` 首次安装**。
   - 必须包含完整的 `--onedir` 运行产物（`<App>.exe`、`_internal/`、`<App>.exe.config`）以及开箱即用所需的本地静态资源。
2. **轻量增量补丁包（`*-<ver>-app-patch.zip` + `.sha256`）**
   - 面向**老用户软件内一键升级**（或 Toolbox 增量更新）。
   - 仅包含源码/前端/脚本等轻量程序本体文件（通常 < 1 MB），覆盖升级时绝不覆盖用户本地数据、存档与已缓存素材。

> **小补丁例外**：仅当明确发布极小热修且不涉及 EXE/运行时变动时，仍建议同时补齐完整包，以保证 GitHub Release 的 `Latest` 标签下始终可被新用户与 Toolbox 直接安装。

### 8.2 0 号纯数据仓库（`StarRailCore`）：分包发布 + SHA256
`StarRailCore` 不打包可执行程序，每次游戏数据更新发布 GitHub Release 时，上传：
- `manifest.json`（清单文件，便于客户端轻量先拉取做版本/哈希比对）
- `core-meta.zip` + `core-meta.zip.sha256`
- `icons-common.zip` + `icons-common.zip.sha256`
- `art-hd.zip` + `art-hd.zip.sha256`

---

## 修订记录

- **v1.1（2026-12-01）**：
  - 正式确立 0 号纯数据底库仓库 **`MingShengZouZu/StarRailCore`**、三层按需分包模型（`core-meta` / `icons-common` / `art-hd`）与 `manifest.json`（`starrail-core-v1`）规范。
  - 新增全生态标准端口分配表，正式纳入 `StarRail-Toolbox`（`:8730`）与独立桌面化后的 `StarRailOCR`（`:8733`）。
  - 新增第 5 节 **Toolbox 内嵌宿主协议**（独立子进程 `--no-gui` + `?embedded=1` / `sr-embedded` 标题栏自隐藏 + 一键弹出独立窗口）与 **模块应用图标发现规范**。
  - 新增第 4.2 节 **Windows 本地探活与冷启动性能约定**（`GetTcpTable` 监听表预检、`ProxyHandler({})` 绕过本地代理、`FindWindowW` 单实例唤醒）。
  - 注册表规范升级至 `starrail-toolbox-registry-v2`，发版资产规范补全 `.sha256` 强制校验与 `StarRailCore` 分包发版约定。
- **v1.0（2026-11-28）**：初始版本，确立单向解耦架构、`bootstrap.json` 共享目录规范、轻 Core 机制与双包发版约定。
