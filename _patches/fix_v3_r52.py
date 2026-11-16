#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修正第三批驱动第 52 轮的帮助文本补丁：实际源码中"方案保存在"是字符串拼接的第二行。"""
p = "_patches/apply_rounds_v3.py"
s = open(p, encoding="utf-8").read()

old_block = r'''    P("""        add("· 方案保存在 %USERPROFILE%\\\\AppData\\\\Roaming\\\\DesktopIconLayoutManager\\\\layouts.json，"
            "可用「导出」备份。\\n", "w")""",
      """        add("· 方案保存在 %%APPDATA%%\\\\DesktopIconLayoutManager\\\\layouts.json，"
            "可用「导出」备份；命令行 `--diagnose` 可打印实际路径。\\n", "w")
        add("· 命令行 `--logic-selftest` 可运行不依赖桌面的核心算法自检。\\n", "w")"""),'''

new_block = r'''    P("""            "· 方案保存在 %USERPROFILE%\\\\AppData\\\\Roaming\\\\DesktopIconLayoutManager\\\\layouts.json，"
            "可用「导出」备份。\\n", "w")""",
      """            "· 方案保存在 %APPDATA%\\\\DesktopIconLayoutManager\\\\layouts.json，"
            "可用「导出」备份；命令行 `--diagnose` 可打印实际路径。\\n", "w")
        add("· 命令行 `--logic-selftest` 可运行不依赖桌面的核心算法自检。\\n", "w")"""),'''

assert s.count(old_block) == 1, "old block count=%d" % s.count(old_block)
s = s.replace(old_block, new_block, 1)
open(p, "w", encoding="utf-8").write(s)
print("R52_FIXED")
