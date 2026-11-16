# 发行包 · 桌面图标布局管理器

本目录存放 **桌面图标布局管理器** 的 Windows x64 可运行包体。

当前推荐版本：**1.3.0**。

| 版本 | 平台 | 包体路径 | 文件数 | 体积 |
| --- | --- | --- | --- | --- |
| **1.3.0** | Windows x64 | `release/1.3.0/desktop-icon-manager-1.3.0-win-x64/` | 1 | 约 8.0 MB |
| 1.0.0 | Windows x64 | `release/1.0.0/desktop-icon-manager-1.0.0-win-x64/` | 1 | 约 13.1 MB |

v1.3.0 为累计 64 轮迭代后的最终版本，包含多屏全局最优匹配、跨进程内存边界检查、客户区坐标修正、方案结构校验等改进。

## 运行方式

进入对应版本的包体目录，双击 `DesktopIconManager.exe`。

首次运行时若出现 Windows SmartScreen 提示，选择 **更多信息 → 仍要运行**。程序未做代码签名。

## 校验完整性

```bash
cd release
sha256sum -c SHA256SUMS.txt
```

Windows PowerShell：

```powershell
Get-Content release\SHA256SUMS.txt | ForEach-Object {
  $h, $p = $_ -split '  ', 2
  if ((Get-FileHash $p -Algorithm SHA256).Hash -ne $h.ToUpper()) { "MISMATCH $p" }
}
```

## 关于 桌面图标布局管理器

保存与还原 Windows 桌面图标布局，支持多显示器与混合缩放比例。详见仓库根目录的 [使用说明.md](../使用说明.md) 与 [README.md](../README.md)。

## 未纳入的内容

无（单文件发行）。
