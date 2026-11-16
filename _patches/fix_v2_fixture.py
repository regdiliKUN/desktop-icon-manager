#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修正 v2 驱动第 43 轮的显示器匹配测试固件，构造真正的贪心陷阱。"""
p = "_patches/apply_rounds_v2.py"
s = open(p, encoding="utf-8").read()

old = r'''    # F：全局最优显示器匹配（贪心会选 A→1 得 100，最优是 A→2 + B→1 得 194）
    ra = Monitor(device="D1", device_id=r"MON\\A", primary=True,
                 left=0, top=0, right=100, bottom=100, dpi=96)
    rb = Monitor(device="D2", device_id=r"MON\\B", left=100, top=0,
                 right=200, bottom=100, dpi=96)
    ca = Monitor(device="D2", device_id=r"MON\\A", primary=True,
                 left=0, top=0, right=100, bottom=100, dpi=96)
    cb = Monitor(device="D1", device_id=r"MON\\B", left=100, top=0,
                 right=200, bottom=100, dpi=96)
    mm = match_monitors([ra, rb], [ca, cb])'''

new = r'''    # F：真正的贪心陷阱。分数矩阵：
    #   A-1=135(id匹配), A-2=60, B-1=85, B-2=10(<25不合格)
    #   贪心取 A-1(最高) 后 B 无可用屏，总分135；
    #   最优取 A-2+B-1=145，映射 {0:1, 1:0}。
    ra = Monitor(device="X", device_id="IDA", primary=False,
                 left=0, top=0, right=100, bottom=100, dpi=96)
    rb = Monitor(device="Y", device_id="IDB", primary=False,
                 left=0, top=0, right=100, bottom=100, dpi=96)
    ca = Monitor(device="Y", device_id="IDA", primary=False,
                 left=0, top=0, right=100, bottom=100, dpi=96)
    cb = Monitor(device="X", device_id="IDZ", primary=False,
                 left=0, top=0, right=200, bottom=200, dpi=120)
    mm = match_monitors([ra, rb], [ca, cb])'''

assert s.count(old) == 1, "old fixture not found uniquely: %d" % s.count(old)
s = s.replace(old, new, 1)
open(p, "w", encoding="utf-8").write(s)
print("FIXTURE_FIXED")
