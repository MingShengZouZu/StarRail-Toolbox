# StarRail-Toolbox（崩铁统一工具箱）

《崩坏：星穹铁道》生态微内核统一工具箱：将独立开发、独立发版的平级工具模块统一收口为「**模块商店 + 国内多源测速下载器 + 共享底库管理 + 一键启动台**」，数据底库全机只下载一次，全生态共享。

## 核心特性

- **微内核与平级生态管理**：自动扫描平级目录中的独立模块（`StarRail-MagicData`、`StarRail-Calc`、`StarRailOCR` 以及未来规划的 `StarRail-DataHub`），支持依赖关系（`requires` / `optional`）检查与跨进程运行状态探活。
- **开发态 `.git` 防误操作保护**：检测到目标模块目录包含 `.git` 时自动标记「开发态」，后端强制禁止在线更新覆盖与卸载删除，保护开发者源码。
- **国内多源并发测速 + 可靠下载**：
  - `config/mirrors.json` 支持多加速源与热更新（GHFast、GHProxy、预留 CDN、GitHub 直连兜底）；
  - 并发 `HEAD` / `Range` 测速选优，支持手动锁定或自动路由；
  - 支持 `Range` 断点续传（`.part`）、失败自动切源、SHA256 完整性校验与原子解压回滚。
- **统一共享底库面板**：集中诊断 `STARRAIL_DATA_DIR` / 平级底库 / `%LOCALAPPDATA%\StarRailHub\data\` 以及 `inventory.json` 背包与开拓力联动状态。
- **轻量星穹桌面体验**：基于 Python 3.12 + `pywebview` (Edge WebView2)，无边框居中窗口、单实例前置、深色星穹视觉与 `StarRail-Calc` / `StarRail-MagicData` 保持一致。

## 推荐目录结构

开发态与用户运行态统一采用平级目录结构：

```text
StarRailHub/
├── StarRail-Toolbox/        # 本仓库：统一主程序壳 / 模块中心 / 下载器 / 启动台（127.0.0.1:8730）
├── StarRail-MagicData/      # 离线视觉图鉴与数据底库（127.0.0.1:8731）
├── StarRail-Calc/           # 独立养成计算器（127.0.0.1:8732）
├── StarRailOCR/             # 零点击背包材料与开拓力 OCR 识别
├── StarRail-DataHub/        # 规划中：0 号纯数据与分包素材底库
└── data/                    # 共享运行数据（兼容 %LOCALAPPDATA%\StarRailHub\data\）
```

## 快速开始

### 1. 安装依赖并运行

```powershell
pip install -r requirements.txt
python scripts/toolbox_app.py
```

### 2. 运行单元测试与冒烟验证

```powershell
pytest -v
python scripts/toolbox_app.py --smoke-test
```

### 3. 打包 Windows 单文件可执行程序

```powershell
pip install pyinstaller
python scripts/build_exe.py
```

产物输出至 `dist/StarRail-Toolbox.exe`。

## 关联生态仓库

- [MingShengZouZu/StarRail-MagicData](https://github.com/MingShengZouZu/StarRail-MagicData) — 离线图鉴与游戏数据底库
- [MingShengZouZu/StarRail-Calc](https://github.com/MingShengZouZu/StarRail-Calc) — 独立养成计算器
- [MingShengZouZu/StarRailOCR](https://github.com/MingShengZouZu/StarRailOCR) — 零点击背包材料与开拓力 OCR 识别工具
