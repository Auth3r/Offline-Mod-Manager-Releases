# Offline MOD Manager

独立的多游戏离线 MOD 管理器客户端（不依赖 TFD 启动器即可独立运行）。

## 核心特性

- **多游戏适配器架构**（`games/*.json` + `backend/adapters/`）：
  - 首发适配 **TFD Offline**（内置 `773919` / `782063` 10-Hook PE 签名核验 + `.pak/.utoc/.ucas` 三件套冲突与槽位覆盖检测）；
  - 预留 **VD Offline** 及通用目录型游戏适配器，可独立配置主程序路径、MOD 部署目录、支持格式与前缀排序。
- **拖拽加载优先级 + 配置方案持久化**（`data/profiles/<game_id>/`）：
  - 列表左侧抓手 `⋮⋮` 支持直接指针拖拽调整优先顺序，即时保存；
  - 支持新建、克隆、切换、删除多套配置方案。
- **分类筛选 + 全窗口拖拽导入**：
  - 支持自定义分类标签；
  - 支持拖入 `.zip` / `.rar` / `.7z` 压缩包、文件夹或散装三件套（`.zip` 内置支持，`.rar`/`.7z` 自动检测本机 `7z` / `UnRAR` / `WinRAR`）。
- **纯净还原保障**：
  - 仅操作 `.mod-manager-managed.json` 登记文件，支持一键清空并还原纯净原装。
- **一键自更新（v1.1.0+）**：
  - 走 `echoworks.fun`（EdgeOne CDN）+ `GitHub Releases` 双镜像免费直连，支持 Ed25519 签名清单与 SHA-256 校验；
  - 仅下载轻量程序更新包（跳过 57 MB 内置运行时），独立工作区 `.omm-update/` 执行事务替换、锁文件自动回滚与崩溃恢复，**绝不触及 `data/` 用户数据**。

## 构建与运行

```powershell
# 编译独立桌面程序 bin\ModManager.exe 并运行 C# 宿主冒烟测试
.\build.cmd /t:Test

# 运行 Python 后端单元测试
python -B -X utf8 -m unittest discover -s tests -p "test_*.py" -v
```

## Build from Source (English)

Offline MOD Manager consists of a lightweight C# (.NET Framework 4.x + WebView2) desktop host (`ModManager.exe`) and a plain-text Python backend (`backend/`, `ui/`, `games/`). No obfuscators or executable packers (such as UPX) are used.

### Requirements
- Windows 10/11 (x64) with built-in `.NET Framework 4.x` (`%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe`)
- Python 3.11+ (stdlib only for core tests; `cryptography` for Ed25519 manifest signing/verification)

### Build & Test Steps
```powershell
# 1. Compile bin\ModManager.exe from ModManager.csproj
.\build.cmd

# 2. Run C# host smoke tests
.\build.cmd /t:Test

# 3. Run Python backend unit tests
python -B -X utf8 -m unittest discover -s tests -p "test_*.py" -v
```

### Release Packaging
The release archive (`Offline-Mod-Manager-v<version>-win-x64.zip`) bundles the compiled `ModManager.exe`, `ModManager.exe.config`, `backend/`, `ui/`, `games/`, and an official portable Python 3.14 runtime under `runtime/`. See `tools/build_release.py` for the full packaging and SHA-256 verification script.
