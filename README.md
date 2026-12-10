**简体中文** | [English](README.en.md) | [日本語](README.ja.md)

# 桌面图标布局管理器

一个纯本地运行的 Windows 桌面图标布局备份与还原工具。它可以记录所有显示器上的图标位置，随时一键还原，也支持一键隐藏/显示桌面图标。

> 当前版本：**v1.3.0**（累计 64 轮迭代完善）

![界面预览](screenshot.png)

## 特性

- 支持 Windows 10 / 11，支持多显示器与混合缩放比例（100% / 125% / 150% / 200% …）
- 保存、重命名、更新、删除、导入、导出多份布局方案
- 一键恢复布局，并在恢复前自动备份，支持撤销
- 一键隐藏/显示桌面图标，不删除、不移动任何文件
- 显示器缩略图与图标明细，按显示器区分颜色
- 纯本地运行，不联网，无遥测
- 绿色免安装，提供单文件 EXE

## 快速开始

### 使用预编译包（推荐）

下载或克隆本仓库后，运行：

```text
release/1.3.0/desktop-icon-manager-1.3.0-win-x64/DesktopIconManager.exe
```

首次运行时若出现 Windows SmartScreen 提示，选择 **更多信息 → 仍要运行**。程序未做代码签名。

### 使用源码运行

需要 Python 3.9+（官方安装包自带 tkinter）：

```bash
python desktop_icon_manager.py
```

命令行选项：

```bash
python desktop_icon_manager.py --version
python desktop_icon_manager.py --help
python desktop_icon_manager.py --diagnose
python desktop_icon_manager.py --selftest
python desktop_icon_manager.py --logic-selftest
```

`--logic-selftest` 不依赖真实桌面环境，可离线运行 21 项核心逻辑回归。

### 快捷键

| 快捷键 | 功能 |
| --- | --- |
| `F5` | 刷新扫描 |
| `Ctrl+N` | 记录当前布局 |
| `Ctrl+Z` | 撤销上次恢复 |
| `Delete` | 删除选中方案 |

在输入框内不拦截快捷键，保留系统原生编辑行为。

## 文档

- [使用说明.md](使用说明.md) — 完整使用说明与多屏处理机制
- [迭代记录.md](迭代记录.md) — 第 1~24 轮
- [迭代记录_第二批.md](迭代记录_第二批.md) — 第 25~44 轮
- [迭代记录_第三批.md](迭代记录_第三批.md) — 第 45~64 轮
- [release/README.md](release/README.md) — 发行包目录与校验方式

## 项目结构

```text
desktop_icon_manager.py     # 主程序 v1.3.0
dev/make_lnk.py             # 桌面快捷方式生成脚本
使用说明.md                  # 使用文档
迭代记录*.md                 # 三批共 64 轮逐轮迭代记录
_baseline*/                  # 各批次迭代基线
_iterations*/                # 逐轮源码快照
_patches/                    # 可复现补丁驱动
release/                     # Windows x64 发行包与校验清单
```

`dist/` 为本地 PyInstaller 构建输出目录，已加入 `.gitignore`；公开发布包统一放在 `release/`。

## v1.3.0 相对初始版本的主要提升

- **正确性**：修复自动排列状态误判、隐藏图标状态不一致、客户区坐标原点错误、多屏匹配局部最优、Explorer 重建列表导致索引失效等问题
- **完整性**：补齐方案结构校验、JSON 深度/大小/重复 id 检查、文件占用重试、ASCII/UNC 路径校验
- **边界情况**：图标数上限、远程内存边界检查、PID 校验、空显示器处理、间隙图标归属、无显示器 UI 状态刷新
- **性能**：轻量扫描、缓存复用、去重重绘、自适应等待、撤销备份快照复用
- **可维护性**：抽出 `safe_action`、`primary_index`、`scheme_from_scan`、`match_monitors` 等统一入口
- **可复现性**：三批均保留基线、唯一命中补丁驱动和逐轮快照，可从基线一键重建

## 许可

GNU AGPL-3.0 License，详见 [LICENSE](LICENSE)。
