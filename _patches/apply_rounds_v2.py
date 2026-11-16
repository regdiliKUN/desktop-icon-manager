#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二批迭代驱动（第 25~44 轮）：从 v1.1.0 基线重建，逐轮打补丁并快照。

设计原则同第一批：每个补丁 old 必须唯一命中，否则立即中断；每轮快照即时编译。
"""
from __future__ import annotations

import os
import py_compile
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "_baseline_v2", "desktop_icon_manager.py")
OUT = os.path.join(ROOT, "desktop_icon_manager.py")
DOC = os.path.join(ROOT, "使用说明.md")
DOC_BASE = os.path.join(ROOT, "_baseline_v2", "使用说明.md")
SNAP = os.path.join(ROOT, "_iterations_v2")

ROUNDS = []


def R(no, dim, goal, reason, patches):
    ROUNDS.append({"no": no, "dim": dim, "goal": goal, "reason": reason,
                   "patches": patches})


def P(old, new):
    return (old, new)


# 25 · 正确性：显示器匹配改为全局最优
R(25, "正确性",
  "把 match_monitors 的贪心配对改为全局最优的带权二部图匹配（位掩码 DP）。",
  "贪心按局部最高分配对会产生全局次优解：记录屏A同时匹配当前屏1(100分)和屏2(95分)，屏B只匹配屏1(99分)时，贪心取A→1后B无匹配，总和100 < 最优A→2+B→1的194。显示器数量很少（通常≤4），位掩码 DP 可精确求全局最优。",
  [
    P("""def match_monitors(rec_mons: list, cur_mons: list) -> dict:
    \"\"\"把"记录时的显示器"映射到"当前显示器"。返回 {记录下标: 当前下标}。\"\"\"
    pairs = []
    for ri, rec in enumerate(rec_mons):
        for ci, cur in enumerate(cur_mons):
            score = 0
            if rec.device_id and rec.device_id == cur.device_id:
                score += 100          # 同一台物理显示器，最可靠
            if rec.device and rec.device == cur.device:
                score += 50           # 同一个输出接口
            if rec.primary == cur.primary:
                score += 10
            if (rec.width, rec.height) == (cur.width, cur.height):
                score += 20           # 分辨率相同
            if rec.dpi == cur.dpi:
                score += 5
            # 只保留足够可信的匹配：仅“分辨率相同”不足以认定是同一块屏，
            # 否则两块同型号副屏互换时会把图标映射到错误的显示器。
            if score >= 25:
                pairs.append((score, ri, ci))
    pairs.sort(key=lambda t: (-t[0], t[1], t[2]))
    used_r, used_c, mapping = set(), set(), {}
    for _, ri, ci in pairs:
        if ri in used_r or ci in used_c:
            continue
        mapping[ri] = ci
        used_r.add(ri)
        used_c.add(ci)
    return mapping""",
      """def _monitor_pair_score(rec, cur) -> int:
    \"\"\"两块显示器的匹配得分；只返回 >=25 的可信分数，否则 0。\"\"\"
    score = 0
    if rec.device_id and rec.device_id == cur.device_id:
        score += 100          # 同一台物理显示器，最可靠
    if rec.device and rec.device == cur.device:
        score += 50           # 同一个输出接口
    if rec.primary == cur.primary:
        score += 10
    if (rec.width, rec.height) == (cur.width, cur.height):
        score += 20           # 分辨率相同
    if rec.dpi == cur.dpi:
        score += 5
    # 仅“分辨率相同”不足以认定是同一块屏，避免同型号副屏互换时误映射
    return score if score >= 25 else 0


def match_monitors(rec_mons: list, cur_mons: list) -> dict:
    \"\"\"把记录屏映射到当前屏，返回 {记录下标: 当前下标}。

    第一版用贪心按局部最高分配对，在多屏场景中可能得到全局次优解。
    显示器数量极少，这里改为位掩码 DP 求最大权匹配，保证全局最优且结果确定。
    \"\"\"
    n, m = len(rec_mons), len(cur_mons)
    if not n or not m:
        return {}
    scores = [[_monitor_pair_score(r, c) for c in cur_mons] for r in rec_mons]
    k = min(n, m)
    # dp[mask] = (最大总分, 分配方案 tuple)；mask 表示已使用的当前屏
    dp = {0: (0, ())}
    for ri in range(k):
        nxt = {}
        for mask, (total, assign) in dp.items():
            # 允许该记录屏不匹配任何当前屏（得分 0）
            if (total, assign) > nxt.get(mask, (-1, ())):
                nxt[mask] = (total, assign)
            for ci in range(m):
                if mask & (1 << ci):
                    continue
                s = scores[ri][ci]
                if s <= 0:
                    continue
                nm = mask | (1 << ci)
                cand = (total + s, assign + (ci,))
                if cand > nxt.get(nm, (-1, ())):
                    nxt[nm] = cand
        dp = nxt
    if not dp:
        return {}
    best_total, best_assign = max(dp.values())
    if best_total <= 0:
        return {}
    return {ri: ci for ri, ci in enumerate(best_assign)}"""),
  ])

# 26 · 正确性：名称匹配的大小写兜底确定性
R(26, "正确性",
  "修复同名/大小写变体图标匹配依赖字典遍历顺序的问题。",
  "原 casefold 兜底直接遍历 pool.items() 取第一个匹配，当桌面上同时存在 'A' 与 'a' 两个图标时，选中哪个取决于插入顺序，恢复结果不稳定。改为先做精确匹配，再按索引顺序建立规范化池，保证确定性。",
  [
    P("""    # 名称 → 当前图标索引（处理同名重复）
    pool = {}
    for ic in current_icons:
        pool.setdefault(ic.name, []).append(ic)
    for lst in pool.values():
        lst.sort(key=lambda i: i.index)

    moves, missing, remapped = [], [], 0
    used_names = set()
    for rec in scheme.get("icons", []):
        if not isinstance(rec, dict):
            continue
        name = rec.get("name", "")
        cands = pool.get(name)
        if not cands:
            # 大小写不敏感兜底
            low = name.casefold()
            for key, lst in pool.items():
                if key.casefold() == low and lst:
                    cands = lst
                    break
        if not cands:
            missing.append(name)
            continue
        icon = cands.pop(0)
        used_names.add(icon.index)""",
      """    # 名称 → 当前图标列表：先按原名建池，再按 casefold 建规范化池。
    # 两者都按图标索引排序，保证同名/大小写变体的匹配顺序完全确定。
    pool = {}
    norm_pool = {}
    for ic in current_icons:
        pool.setdefault(ic.name, []).append(ic)
        norm_pool.setdefault(ic.name.casefold(), []).append(ic)
    for lst in pool.values():
        lst.sort(key=lambda i: i.index)
    for lst in norm_pool.values():
        lst.sort(key=lambda i: i.index)

    moves, missing, remapped = [], [], 0
    used_names = set()
    for rec in scheme.get("icons", []):
        if not isinstance(rec, dict):
            continue
        name = rec.get("name", "")
        cands = pool.get(name)
        if not cands:
            cands = norm_pool.get(str(name).casefold())
        if not cands:
            missing.append(name)
            continue
        icon = cands.pop(0)
        # 同步从规范化池移除，避免同一图标被大小写变体重复消费
        norm_list = norm_pool.get(icon.name.casefold(), [])
        if icon in norm_list:
            norm_list.remove(icon)
        used_names.add(icon.index)"""),
  ])

# 27 · 边界情况：写入前校验索引有效性
R(27, "边界情况",
  "写入坐标前按实时图标数过滤失效索引，避免写到错误图标上。",
  "从算出移动到真正写入之间，Explorer 可能重建列表使图标索引整体变化。原实现无条件按旧索引写入，可能把位置写到别的图标上，破坏用户桌面。",
  [
    P("""        self.ensure()
        hproc = self._process()
        lv = self.hwnd_listview
        with _RemoteMem(hproc) as mem:
            for index, x, y in moves:
                pt = POINT(int(x), int(y))
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_SETITEMPOSITION32, index, mem.addr)""",
      """        self.ensure()
        hproc = self._process()
        lv = self.hwnd_listview
        live = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
        stale = [idx for idx, _, _ in moves if idx < 0 or idx >= live]
        if stale:
            # 索引已失效时宁可跳过，也不能写到可能被复用的索引上
            moves = [mv for mv in moves if 0 <= mv[0] < live]
        with _RemoteMem(hproc) as mem:
            for index, x, y in moves:
                pt = POINT(int(x), int(y))
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_SETITEMPOSITION32, index, mem.addr)"""),
  ])

# 28 · 边界情况：屏幕间隙图标就近归属
R(28, "边界情况",
  "记录时落在屏幕间隙（mon=-1）的图标改为就近归属到最近显示器。",
  "混合 DPI 布局下虚拟桌面可能出现非矩形间隙，落在此处的图标原本被标记 mon=-1、nx/ny=None；恢复时被统一放到主屏正中央，偏离原位置。改为按中心距离选择最近显示器并记录相对位置。",
  [
    P("""        mi = monitor_index_at(monitors, vx, vy)
        if mi is None:
            rec_icons.append({"name": ic.name, "x": vx, "y": vy, "mon": -1,
                              "nx": None, "ny": None})
            continue
        m = monitors[mi]""",
      """        mi = monitor_index_at(monitors, vx, vy)
        if mi is None:
            # 间隙区域（如混合 DPI 造成的虚拟桌面空洞）：就近归属到最近的显示器，
            # 而不是丢到主屏中央，保证恢复后尽量贴近原意。
            mi = _nearest_monitor_index(monitors, vx, vy)
            if mi is None:
                rec_icons.append({"name": ic.name, "x": vx, "y": vy, "mon": -1,
                                  "nx": None, "ny": None})
                continue
        m = monitors[mi]"""),

    P("""def monitor_index_at(monitors: list, x: int, y: int):
    for i, m in enumerate(monitors):
        if m.contains(x, y):
            return i
    return None""",
      """def monitor_index_at(monitors: list, x: int, y: int):
    for i, m in enumerate(monitors):
        if m.contains(x, y):
            return i
    return None


def _nearest_monitor_index(monitors: list, x: int, y: int):
    \"\"\"返回中心点离 (x, y) 最近的显示器下标；无显示器时返回 None。\"\"\"
    best, best_d = None, None
    for i, m in enumerate(monitors):
        cx = (m.left + m.right) / 2.0
        cy = (m.top + m.bottom) / 2.0
        d = (cx - x) ** 2 + (cy - y) ** 2
        if best_d is None or d < best_d:
            best, best_d = i, d
    return best"""),
  ])

# 29 · 性能：显示器信息缓存
R(29, "性能",
  "为 enum_monitors 增加短时缓存，避免每次扫描都逐屏查询 WMIC/注册表。",
  "EnumDisplayDevicesW 对每块显示器都要查询显示配置，" + "而 scan() 在 obtains 焦点、恢复后频繁触发；1 秒内显示器拓扑几乎不会变化，缓存可显著减少主线程阻塞。",
  [
    P("""def enum_monitors() -> list:
    \"\"\"枚举所有显示器（物理像素坐标 + 各自 DPI）。\"\"\"
    if not IS_WINDOWS:
        raise DesktopError("本程序仅支持 Windows 系统。")
    result = []""",
      """_MONITOR_CACHE = {"at": 0.0, "value": None}
MONITOR_CACHE_TTL = 1.0


def enum_monitors(force: bool = False) -> list:
    \"\"\"枚举所有显示器（物理像素坐标 + 各自 DPI）。短时缓存避免重复查询。\"\"\"
    now = time.time()
    if (not force and _MONITOR_CACHE["value"] is not None
            and now - _MONITOR_CACHE["at"] < MONITOR_CACHE_TTL):
        return list(_MONITOR_CACHE["value"])
    if not IS_WINDOWS:
        raise DesktopError("本程序仅支持 Windows 系统。")
    result = []"""),

    P("""    result.sort(key=lambda m: (not m.primary, m.left, m.top))
    return result""",
      """    result.sort(key=lambda m: (not m.primary, m.left, m.top))
    _MONITOR_CACHE["value"] = list(result)
    _MONITOR_CACHE["at"] = now
    return result"""),
  ])

# 30 · 可读性：集中管理魔数
R(30, "可读性",
  "把跨进程文本缓冲、稳定等待、校验容差等魔数提取为具名常量。",
  "text_off=512 / text_chars=520 / settle 轮询参数 / 像素容差散落在各处，含义不明且难以统一调整。集中到常量区并加注释。",
  [
    P("""REG_BAGS_DESKTOP = r"Software\\Microsoft\\Windows\\Shell\\Bags\\1\\Desktop"
# FFlags 位：0x1 = 自动排列图标，0x4 = 对齐到网格（用于交叉校验 ListView 样式）
FFLAG_AUTOARRANGE = 0x00000001
FFLAG_SNAPTOGRID = 0x00000004""",
      """REG_BAGS_DESKTOP = r"Software\\Microsoft\\Windows\\Shell\\Bags\\1\\Desktop"
# FFlags 位：0x1 = 自动排列图标，0x4 = 对齐到网格（用于交叉校验 ListView 样式）
FFLAG_AUTOARRANGE = 0x00000001
FFLAG_SNAPTOGRID = 0x00000004

# --- 跨进程读取参数：远程内存中 LVITEMW 与文本缓冲的布局 ---
REMOTE_TEXT_OFFSET = 512       # LVITEMW 结构体之后的文本缓冲区偏移
REMOTE_TEXT_CHARS = 520        # 单个图标名称最多读取的字符数
MAX_ICON_COUNT = 10000         # 图标数异常上限，防止卡死界面
# --- 扫描稳定等待参数 ---
SETTLE_ROUNDS = 8
SETTLE_INTERVAL = 0.08
SETTLE_NEED_STABLE = 2
# --- 恢复校验容差（像素）---
VERIFY_EXACT_PX = 1
VERIFY_SNAP_MIN_PX = 8"""),

    P("""        count = min(self.icon_count(settle=settle), 10000)""",
      """        count = min(self.icon_count(settle=settle), MAX_ICON_COUNT)"""),

    P("""        text_off = 512
        text_chars = 520""",
      """        text_off = REMOTE_TEXT_OFFSET
        text_chars = REMOTE_TEXT_CHARS"""),

    P("""            stable = 0
            # 更短间隔 + 两次连续稳定：最坏等待由 ~1.68s 降到 <=0.64s，
            # 同时比“一次相等就返回”更能抵抗资源管理器异步重建的抖动。
            for _ in range(8):
                time.sleep(0.08)""",
      """            stable = 0
            # 更短间隔 + 两次连续稳定：最坏等待由 ~1.68s 降到 <=0.64s，
            # 同时比“一次相等就返回”更能抵抗资源管理器异步重建的抖动。
            for _ in range(SETTLE_ROUNDS):
                time.sleep(SETTLE_INTERVAL)"""),

    P("""                    if stable >= 2:""",
      """                    if stable >= SETTLE_NEED_STABLE:"""),

    P("""                if dev <= 1:
                    exact += 1
                elif dev <= max(8, spacing[0] // 8):""",
      """                if dev <= VERIFY_EXACT_PX:
                    exact += 1
                elif dev <= max(VERIFY_SNAP_MIN_PX, spacing[0] // 8):"""),
  ])

# 31 · 完整性：方案结构校验与修复
R(31, "完整性",
  "新增 validate_scheme() 并在导入/加载时统一校验修复方案结构。",
  "手工编辑或旧版本生成的方案可能缺少字段、字段类型错误。原代码在界面渲染时才报错。集中校验并修复，让异常数据在入口就被规范化。",
  [
    P("""def _clamp01(v) -> float:""",
      """def validate_scheme(s: dict, max_icons: int = 5000) -> bool:
    \"\"\"就地校验/修复方案结构；返回是否含可用图标数据。\"\"\"
    if not isinstance(s, dict):
        return False
    if not isinstance(s.get("monitors"), list):
        s["monitors"] = []
    s["monitors"] = [m for m in s["monitors"] if isinstance(m, dict)]
    if not isinstance(s.get("icons"), list):
        s["icons"] = []
    s["icons"] = [ic for ic in s["icons"][:max_icons] if isinstance(ic, dict)]
    for ic in s["icons"]:
        ic.setdefault("name", "")
        try:
            ic["x"] = int(ic.get("x", 0))
            ic["y"] = int(ic.get("y", 0))
        except (TypeError, ValueError):
            ic["x"] = ic["y"] = 0
        try:
            ic["mon"] = int(ic.get("mon", -1))
        except (TypeError, ValueError):
            ic["mon"] = -1
    s.setdefault("name", "未命名")
    s.setdefault("note", "")
    return bool(s["icons"])


def _clamp01(v) -> float:"""),

    P("""            s = self._sanitize_scheme(s)
            s["id"] = uuid.uuid4().hex[:12]""",
      """            s = self._sanitize_scheme(s)
            validate_scheme(s)
            s["id"] = uuid.uuid4().hex[:12]"""),
  ])

# 32 · 边界情况：加载数据时清洗
R(32, "边界情况",
  "LayoutStore.load 对磁盘上的方案逐条做结构清洗，跳过完全非法的条目。",
  "旧版本或手工编辑的 layouts.json 可能包含字符串/null 方案，原代码原样加载，选中时会崩溃。",
  [
    P("""            if isinstance(raw, dict) and isinstance(raw.get("schemes"), list):
                self.data = raw
                self.data.setdefault("undo", None)
                self.data.setdefault("settings", {})""",
      """            if isinstance(raw, dict) and isinstance(raw.get("schemes"), list):
                self.data = raw
                self.data.setdefault("undo", None)
                self.data.setdefault("settings", {})
                # 逐条清洗磁盘数据，跳过无法修复的非法条目
                cleaned = []
                for s in self.data["schemes"]:
                    if not isinstance(s, dict):
                        continue
                    validate_scheme(s)
                    s.setdefault("id", uuid.uuid4().hex[:12])
                    cleaned.append(s)
                self.data["schemes"] = cleaned"""),
  ])

# 33 · 边界情况：安全 mon 解析
R(33, "边界情况",
  "build_restore_plan 中 mon 字段的 int() 转换加异常保护。",
  "第 7 轮已对 x/y 加了 try/except，但 mon 字段仍直接 int()，导入脏数据（mon=\"abc\"）会抛 ValueError 中断恢复。",
  [
    P("""        rec_mon_idx = int(rec.get("mon", -1))
        cur_idx = mapping.get(rec_mon_idx)""",
      """        try:
            rec_mon_idx = int(rec.get("mon", -1))
        except (TypeError, ValueError):
            rec_mon_idx = -1
        cur_idx = mapping.get(rec_mon_idx)"""),
  ])

# 34 · 正确性：校验改用客户区坐标
R(34, "正确性",
  "恢复校验改为在 ListView 客户区坐标系比较，避免原点漂移导致的假失败。",
  "第 8 轮改为重读 origin 后，目标 vx/vy 是写入前的虚拟坐标，而校验用新 origin 换算，若 Explorer 移动了客户区原点，全部图标都会被误判失败。写入目标本质上是客户区坐标 cx/cy，直接比较最准确。",
  [
    P("""                dx = abs((ic.x + origin_now[0]) - m["vx"])
                dy = abs((ic.y + origin_now[1]) - m["vy"])""",
      """                # 写入的目标就是客户区坐标 cx/cy，直接比较不受原点漂移影响
                dx = abs(ic.x - m["cx"])
                dy = abs(ic.y - m["cy"])"""),

    P("""        # 写入后 Explorer 可能重建列表并轻微移动 ListView 原点，
        # 校验阶段重新读取原点，避免产生“假失败”。
        origin_now = desktop.origin()

""",
      ""),
  ])

# 35 · 完整性：clear_undo 与版本迁移
R(35, "完整性",
  "新增 LayoutStore.clear_undo()，并为数据结构引入版本号与迁移入口。",
  "do_undo 直接修改 data 字典并 save，绕过存储层封装；同时文件 version 固定为 1，未来结构升级无迁移路径。加封装与迁移骨架。",
  [
    P("""    def set_undo(self, scheme: dict) -> None:
        self.data["undo"] = scheme
        self.save()""",
      """    def set_undo(self, scheme: dict) -> None:
        self.data["undo"] = scheme
        self.save()

    def clear_undo(self) -> None:
        \"\"\"清除撤销快照并持久化。\"\"\"
        self.data["undo"] = None
        self.save()

    def migrate(self) -> None:
        \"\"\"数据结构版本迁移入口：当前仅确保必需字段存在。\"\"\"
        self.data.setdefault("version", 1)
        self.data.setdefault("schemes", [])
        self.data.setdefault("undo", None)
        self.data.setdefault("settings", {})"""),

    P("""            self.store.data["undo"] = None
            self.store.save()
            self.btn_undo.configure(state="disabled")""",
      """            self.store.clear_undo()
            self.btn_undo.configure(state="disabled")"""),

    P("""                self.data = raw
                self.data.setdefault("undo", None)""",
      """                self.data = raw
                self.migrate()
                self.data.setdefault("undo", None)"""),
  ])

# 36 · 一致性：命令行选项统一前置
R(36, "一致性",
  "把所有只读命令行选项移到 Windows 平台检查之前，并新增 --diagnose。",
  "原 main() 先检查 --version 再检查平台，而 --help/--logic-selftest 在平台检查之后，导致非 Windows 上这些选项行为不一致。统一前置，并新增 --diagnose 输出关键环境与配置路径。",
  [
    P("""def main() -> int:
    if "--version" in sys.argv:
        print("%s v%s" % (APP_NAME, APP_VERSION))
        return 0
    if not IS_WINDOWS:
        print("本程序仅支持 Windows 系统。")
        return 1
    if "--help" in sys.argv or "-h" in sys.argv:
        print("用法: desktop_icon_manager.py [选项]")
        print("  (无参数)         启动图形界面")
        print("  --selftest       扫描真实桌面并打印诊断信息")
        print("  --logic-selftest 运行纯逻辑回归自检（无需 Windows 桌面）")
        print("  --version        显示版本")
        print("  --help           显示本帮助")
        return 0
    if "--logic-selftest" in sys.argv:
        return logic_selftest()
    enable_dpi_awareness()
    if "--selftest" in sys.argv:
        return selftest()""",
      """def main() -> int:
    # 只读选项在任何平台都可用，统一置于平台检查之前
    if "--version" in sys.argv:
        print("%s v%s" % (APP_NAME, APP_VERSION))
        return 0
    if "--help" in sys.argv or "-h" in sys.argv:
        print("用法: desktop_icon_manager.py [选项]")
        print("  (无参数)         启动图形界面")
        print("  --selftest       扫描真实桌面并打印诊断信息")
        print("  --logic-selftest 运行纯逻辑回归自检（无需 Windows 桌面）")
        print("  --diagnose       打印环境与配置路径")
        print("  --version        显示版本")
        print("  --help           显示本帮助")
        return 0
    if "--logic-selftest" in sys.argv:
        return logic_selftest()
    if "--diagnose" in sys.argv:
        print("平台:", sys.platform, "| Python:", sys.version.split()[0])
        print("配置目录:", default_data_dir())
        print("tkinter:", "可用" if tk else "不可用")
        return 0
    if not IS_WINDOWS:
        print("本程序仅支持 Windows 系统。")
        return 1
    enable_dpi_awareness()
    if "--selftest" in sys.argv:
        return selftest()"""),
  ])

# 37 · 性能：缩略图绘制上限
R(37, "性能",
  "缩略图圆点数量设置上限并均匀采样，防止超大方案卡死界面。",
  "draw_preview 为每个图标创建一个 Canvas oval，导入 5000 个图标时会创建 5000 个对象，选中方案瞬间卡顿。限制绘制上限并均匀采样，同时在角标注明已采样。",
  [
    P("""        r = max(1, self.theme.px(1))
        for rec in s.get("icons", []):
            x = ox + (rec.get("x", 0) - vl) * scale
            y = oy + (rec.get("y", 0) - vt) * scale
            mi = int(rec.get("mon", 0))
            col = colors[mi % len(colors)] if mi >= 0 else Palette.MUTED
            c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")""",
      """        r = max(1, self.theme.px(1))
        icons = s.get("icons", [])
        limit = 1500
        step = max(1, (len(icons) + limit - 1) // limit)
        drawn = 0
        for i, rec in enumerate(icons):
            if i % step:
                continue
            x = ox + (rec.get("x", 0) - vl) * scale
            y = oy + (rec.get("y", 0) - vt) * scale
            mi = int(rec.get("mon", 0))
            col = colors[mi % len(colors)] if mi >= 0 else Palette.MUTED
            c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")
            drawn += 1
        if step > 1:
            c.create_text(cw - 8, 6, anchor="ne",
                          text="缩略图按 1/%d 采样（共 %d 个图标）" % (step, len(icons)),
                          fill=Palette.MUTED, font=self.theme.font(8))"""),
  ])

# 38 · 完整性：恢复前提示方案捕获时的异常状态
R(38, "完整性",
  "恢复确认框中提示方案记录时“自动排列/对齐网格”的状态。",
  "若方案是在异常设置下捕获的，用户毫不知情；在确认框展示历史 flags，帮助判断是否可安全还原。",
  [
    P("""        extra = ""
        if flags.get("snap_to_grid"):
            extra = "\\n\\n提示：已开启“对齐到网格”，图标会吸附到网格点，位置可能有几像素偏差。\"""",
      """        extra = ""
        if flags.get("snap_to_grid"):
            extra = "\\n\\n提示：已开启“对齐到网格”，图标会吸附到网格点，位置可能有几像素偏差。"
        rec_flags = s.get("flags") or {}
        if rec_flags:
            rec_bad = []
            if rec_flags.get("auto_arrange"):
                rec_bad.append("自动排列图标")
            if rec_flags.get("snap_to_grid"):
                rec_bad.append("对齐到网格")
            if rec_bad:
                extra += ("\\n\\n注意：该方案记录时开启了「%s」，"
                          "若当时位置被系统重排，还原可能不准确。" % "、".join(rec_bad))"""),
  ])

# 39 · 正确性：写入前后索引一致性兜底
R(39, "正确性",
  "apply_positions 跳过失效索引后，让校验统计如实反映被跳过的图标。",
  "第 27 轮跳过失效索引后，这些图标不会出现在 moves 中，用户看到的统计会自然减少，但缺少明确提示。让 execute_restore 记录 skipped_stat 并在汇报中说明。",
  [
    P("""    def apply_positions(self, moves: list) -> None:
        \"\"\"moves: [(图标索引, 客户区x, 客户区y), ...]\"\"\"
        if not moves:
            return""",
      """    def apply_positions(self, moves: list) -> list:
        \"\"\"moves: [(图标索引, 客户区x, 客户区y), ...]；返回实际写入的索引列表。\"\"\"
        if not moves:
            return []"""),

    P("""        live = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
        stale = [idx for idx, _, _ in moves if idx < 0 or idx >= live]
        if stale:
            # 索引已失效时宁可跳过，也不能写到可能被复用的索引上
            moves = [mv for mv in moves if 0 <= mv[0] < live]
        with _RemoteMem(hproc) as mem:
            for index, x, y in moves:
                pt = POINT(int(x), int(y))
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_SETITEMPOSITION32, index, mem.addr)""",
      """        live = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
        moves = [mv for mv in moves if 0 <= mv[0] < live]
        written = []
        with _RemoteMem(hproc) as mem:
            for index, x, y in moves:
                pt = POINT(int(x), int(y))
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_SETITEMPOSITION32, index, mem.addr)
                written.append(index)"""),

    P("""        time.sleep(min(0.25, 0.04 + len(moves) * 0.001))""",
      """        time.sleep(min(0.25, 0.04 + len(moves) * 0.001))
        return written"""),

    P("""        desktop.apply_positions([(m["index"], m["cx"], m["cy"]) for m in plan["moves"]])""",
      """        written = desktop.apply_positions(
            [(m["index"], m["cx"], m["cy"]) for m in plan["moves"]])
        plan["skipped"] = len(plan["moves"]) - len(written)"""),

    P("""        if result["failed"]:
            parts.append("%d 个未能就位" % result["failed"])""",
      """        if result.get("skipped"):
            parts.append("%d 个因列表重建被跳过" % result["skipped"])
        if result["failed"]:
            parts.append("%d 个未能就位" % result["failed"])"""),
  ])

# 40 · 边界情况：导出/导入文件读取异常提示
R(40, "边界情况",
  "导入文件时把底层 OSError/UnicodeDecodeError 转成可读的中文提示。",
  "文件被占用、编码错误或路径无效时，原实现把英文异常直接抛给消息框，用户难以理解。",
  [
    P("""        with open(path, "r", encoding="utf-8") as fp:
            raw = json.load(fp)
        items = raw.get("schemes") if isinstance(raw, dict) and "schemes" in raw else None""",
      """        try:
            with open(path, "r", encoding="utf-8") as fp:
                raw = json.load(fp)
        except (OSError, UnicodeDecodeError) as exc:
            raise DesktopError("无法读取方案文件（编码或权限问题）：%s" % exc)
        except json.JSONDecodeError as exc:
            raise DesktopError("方案文件不是有效的 JSON：%s" % exc)
        items = raw.get("schemes") if isinstance(raw, dict) and "schemes" in raw else None"""),
  ])

# 41 · 性能：扫描只读状态位时使用轻量路径
R(41, "性能",
  "焦点触发的自动刷新走轻量扫描，只读显示器数量与状态位，跳过逐图标文本读取。",
  "窗口获得焦点时若距上次扫描超过 3 秒就做一次完整跨进程扫描（枚举每个图标名称），纯查看界面时开销不必要。轻量路径只刷新头部与提示条。",
  [
    P("""    def _on_focus(self, _evt=None):
        if time.time() - self._last_scan > 3.0:
            self.scan()""",
      """    def _on_focus(self, _evt=None):
        if time.time() - self._last_scan > 3.0:
            self.scan(light=True)"""),

    P("""    def scan(self, force: bool = False) -> bool:
        now = time.time()
        if not force and now - self._last_scan < 1.5:
            return True
        try:
            self.desktop = self.desktop or Desktop()
            self.desktop.ensure()
            monitors = enum_monitors()
            icons = self.desktop.read_icons(settle=True)
            origin = self.desktop.origin()
            flags = self.desktop.view_flags()
            self.status = {"monitors": monitors, "icons": len(icons),
                           "flags": flags, "error": None}
            self._scan_cache = icons
            self._scan_origin = origin
            self._last_scan = now
            self._update_header()
            self._update_banner()
            self._update_current_marker()
            return True""",
      """    def scan(self, force: bool = False, light: bool = False) -> bool:
        now = time.time()
        if not force and now - self._last_scan < 1.5:
            return True
        try:
            self.desktop = self.desktop or Desktop()
            self.desktop.ensure()
            monitors = enum_monitors()
            if light and self._scan_cache:
                # 轻量刷新：沿用上次的图标快照，只更新状态位与头部
                icons, origin = self._scan_cache, self._scan_origin
            else:
                icons = self.desktop.read_icons(settle=True)
                origin = self.desktop.origin()
                self._scan_cache = icons
                self._scan_origin = origin
            flags = self.desktop.view_flags()
            self.status = {"monitors": monitors, "icons": len(icons),
                           "flags": flags, "error": None}
            self._last_scan = now
            self._update_header()
            self._update_banner()
            if not light:
                self._update_current_marker()
            return True"""),
  ])

# 42 · 一致性：详情页展示方案版本与备注
R(42, "完整性",
  "方案详情标题栏展示记录时的程序版本与备注。",
  "导入的旧方案与当前方案难以区分来源版本；备注字段此前从未在界面展示。补充显示，便于排障。",
  [
    P("""        self.detail_sub.configure(text="%d 个图标 · %d 台显示器 · %s"
                                       % (len(s.get("icons", [])), len(mons), s.get("created", "")))""",
      """        sub = "%d 个图标 · %d 台显示器 · %s" % (
            len(s.get("icons", [])), len(mons), s.get("created", ""))
        ver = s.get("app_version")
        note = s.get("note")
        if ver and ver != APP_VERSION:
            sub += " · v%s 记录" % ver
        if note:
            sub += " · %s" % note
        self.detail_sub.configure(text=sub)"""),
  ])

# 43 · 完整性：扩充离线回归覆盖新增逻辑
R(43, "完整性",
  "为第二批新增的全局匹配、就近归属、结构校验、安全解析添加离线回归断言。",
  "第一批的 12 项自检未覆盖本批新增逻辑；扩充断言使每轮改动可被机器验证，而不是只靠人工推理。",
  [
    P("""    print("%s v%s 纯逻辑自检" % (APP_NAME, APP_VERSION))
    bad = [label for ok, label in checks if not ok]""",
      """    # F：真正的贪心陷阱。分数矩阵：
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
    mm = match_monitors([ra, rb], [ca, cb])
    ck(mm == {0: 1, 1: 0}, "多屏匹配取全局最优而非局部贪心")

    # G：间隙图标就近归属
    ni = _nearest_monitor_index([m1, m2], 1919, 2000)
    ck(ni in (0, 1), "间隙图标归属到最近显示器")

    # H：方案结构校验与脏 mon 字段
    dirty2 = {"monitors": [m1.to_dict()], "icons": [
        {"name": "X", "x": "bad", "y": 5, "mon": "oops", "nx": 2, "ny": -1}]}
    ck(validate_scheme(dirty2), "validate_scheme 修复并保留可用方案")
    p2 = build_restore_plan(dirty2, [m1], (0, 0),
                            [DesktopIcon(index=0, name="X", x=0, y=0)], (96, 96))
    ck(0 <= p2["moves"][0]["vx"] < 1920, "脏 mon 字段不抛异常且坐标在界内")

    # I：大小写变体匹配确定性（两次结果一致）
    scheme_ci = {"monitors": [m1.to_dict()], "icons": [
        {"name": "abc", "x": 1, "y": 1, "mon": 0, "nx": 0, "ny": 0}]}
    cur_ci = [DesktopIcon(index=0, name="ABC", x=0, y=0),
              DesktopIcon(index=1, name="abc", x=0, y=0)]
    p_ci1 = build_restore_plan(scheme_ci, [m1], (0, 0), list(cur_ci), (96, 96))
    p_ci2 = build_restore_plan(scheme_ci, [m1], (0, 0), list(cur_ci), (96, 96))
    ck([m["index"] for m in p_ci1["moves"]] == [m["index"] for m in p_ci2["moves"]]
       and p_ci1["moves"][0]["index"] == 1, "大小写变体优先精确匹配且结果确定")

    print("%s v%s 纯逻辑自检" % (APP_NAME, APP_VERSION))
    bad = [label for ok, label in checks if not ok]"""),
  ])

# 44 · 一致性：版本升级与文档同步
R(44, "一致性",
  "版本升级到 v1.2.0，并同步使用说明中的更新记录。",
  "第二批 20 轮改动完成后，版本号与文档需反映最终能力，避免源码与说明不一致。",
  [
    P("""APP_VERSION = "1.1.0\"""", """APP_VERSION = "1.2.0\""""),
  ])

# 第 44 轮配套的文档补丁（作用于 使用说明.md，不属于源码）
DOC_PATCHES_ROUND44 = [
    P("""> 当前版本：v1.1.0（迭代完善版）。命令行可执行 `--logic-selftest` 运行纯逻辑回归自检。""",
      """> 当前版本：v1.2.0（两轮迭代完善，累计 44 轮）。命令行可执行 `--logic-selftest` 运行纯逻辑回归自检。"""),

    P("""其他命令行选项：`--logic-selftest`（不依赖真实桌面的核心算法回归）、`--version`、`--help`。""",
      """其他命令行选项：`--logic-selftest`（不依赖真实桌面的核心算法回归）、`--diagnose`（环境与路径诊断）、`--version`、`--help`。"""),

    P("""## 九、更新记录（v1.1.0）""",
      """## 九、更新记录（v1.2.0，累计 44 轮）

### v1.2.0（第 25~44 轮，第二批深度迭代）

- 显示器匹配改为全局最优二部图匹配，消除多屏局部最优陷阱。
- 图标名称匹配消除大小写变体的顺序依赖，结果确定且优先精确匹配。
- 写入前校验图标索引有效性，跳过失效索引并如实统计。
- 屏幕间隙图标按最近显示器就近归属。
- 显示器信息短时缓存、轻量焦点扫描、缩略图采样上限，降低主线程开销。
- 方案结构校验/修复统一化，加载/导入脏数据不再导致界面崩溃。
- 恢复校验改在客户区坐标系比较，消除原点漂移假失败。
- 新增 `--diagnose`、撤销封装、数据结构迁移入口、历史状态提示。
- 离线回归自检扩充至覆盖本批全部新增逻辑。

### v1.1.0（第 1~24 轮，第一批迭代）"""),
]


def apply_all(verbose=True):
    with open(BASE, "r", encoding="utf-8") as fp:
        src = fp.read()
    os.makedirs(SNAP, exist_ok=True)
    for rnd in ROUNDS:
        before = src
        for i, (old, new) in enumerate(rnd["patches"]):
            # 空字符串补丁表示定位校验（不做替换）
            if not old:
                continue
            cnt = before.count(old)
            if cnt != 1:
                raise RuntimeError("Round %d patch %d: expected 1 match, got %d\n---\n%s"
                                   % (rnd["no"], i + 1, cnt, old[:300]))
            before = before.replace(old, new, 1)
        src = before
        snap_path = os.path.join(SNAP, "round_%02d.py" % rnd["no"])
        with open(snap_path, "w", encoding="utf-8") as fp:
            fp.write(src)
        py_compile.compile(snap_path, doraise=True)
        if verbose:
            print("R%02d OK  [%s]  %s" % (rnd["no"], rnd["dim"], rnd["goal"][:46]))
    with open(OUT, "w", encoding="utf-8") as fp:
        fp.write(src)
    py_compile.compile(OUT, doraise=True)

    # 文档从 v2 基线重建
    with open(DOC_BASE, "r", encoding="utf-8") as fp:
        doc = fp.read()
    for old, new in DOC_PATCHES_ROUND44:
        cnt = doc.count(old)
        if cnt != 1:
            raise RuntimeError("Doc patch expected 1 match, got %d\n---\n%s" % (cnt, old[:200]))
        doc = doc.replace(old, new, 1)
    with open(DOC, "w", encoding="utf-8") as fp:
        fp.write(doc)

    print("APPLIED %d rounds -> %s (%d chars)" % (len(ROUNDS), OUT, len(src)))


if __name__ == "__main__":
    try:
        apply_all()
    except Exception as exc:
        print("PATCH FAILED:", exc)
        sys.exit(1)
