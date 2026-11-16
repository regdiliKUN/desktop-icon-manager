#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""迭代驱动：从基线重建源码，逐轮应用补丁并保存快照。

每轮条目：编号 / 质量维度 / 优化目标 / 改进理由 / 具体改动(old->new)。
脚本会对每个 old 做唯一性断言，确保改动精确命中预期位置。
"""
from __future__ import annotations

import os
import py_compile
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "_baseline", "desktop_icon_manager.py")
OUT = os.path.join(ROOT, "desktop_icon_manager.py")
SNAP = os.path.join(ROOT, "_iterations")

ROUNDS = []


def R(no, dim, goal, reason, patches):
    ROUNDS.append({"no": no, "dim": dim, "goal": goal, "reason": reason,
                   "patches": patches})


def P(old, new):
    return (old, new)


# ============================================================================
# 第 1 轮 · 正确性
# ============================================================================
R(1, "正确性",
  "修复 disable_auto_arrange() 的假阴性：清掉 ListView 样式位后，注册表 FFlags 的滞后值会把 view_flags() 重新判定为“自动排列已开启”。",
  "原实现用注册表交叉校验结果覆盖实时样式位，导致会话内关闭永远被报告失败，恢复流程反复弹窗。改为：样式位已 OFF 时信任实时状态，并显式记录会话标志。",
  [
    P("""        self._current_scheme_id = None

        root.title("%s v%s" % (APP_NAME, APP_VERSION))""",
      """        self._current_scheme_id = None
        # 程序在会话内关闭“自动排列图标”后，注册表 FFlags 可能仍是旧值；
        # 该标志让 view_flags() 信任实时样式位，避免被滞后数据覆盖。
        self._session_auto_off = False
        self._session_hidden = None

        root.title("%s v%s" % (APP_NAME, APP_VERSION))"""),

    P("""        self.hwnd_progman, self.hwnd_defview, self.hwnd_listview = hits[0]
        self._hproc = None
        self._pid = 0
        self._spacing = None
        self._last_count = -1

    def ensure(self) -> None:""",
      """        self.hwnd_progman, self.hwnd_defview, self.hwnd_listview = hits[0]
        self._hproc = None
        self._pid = 0
        self._spacing = None
        self._last_count = -1
        self._session_auto_off = False
        self._session_hidden = None

    def ensure(self) -> None:"""),

    P("""        auto = bool(style & LVS_AUTOARRANGE)
        snap = bool(ex & LVS_EX_SNAPTOGRID)
        # 与注册表 FFlags 交叉校验（样式位有时读不到，用注册表兜底）
        try:
            flags = read_fflags()
            if flags is not None:
                auto = auto or bool(flags & FFLAG_AUTOARRANGE)
                snap = snap or bool(flags & FFLAG_SNAPTOGRID)
        except Exception:
            pass
        return {"auto_arrange": auto, "snap_to_grid": snap,
                "icons_visible": not read_hide_icons()}""",
      """        auto_style = bool(style & LVS_AUTOARRANGE)
        snap = bool(ex & LVS_EX_SNAPTOGRID)
        # 与注册表 FFlags 交叉校验（样式位有时读不到，用注册表兜底）
        try:
            flags = read_fflags()
            if flags is not None:
                snap = snap or bool(flags & FFLAG_SNAPTOGRID)
                # 关键修正：会话内已成功清掉样式位时，注册表 FFlags 往往还是旧值。
                # 此时信任实时样式位；若用户随后手动重新开启，样式位会再次变 ON，
                # 仍能被正确检测到，不会因会话标志而漏报。
                if not (self._session_auto_off and not auto_style):
                    auto_style = auto_style or bool(flags & FFLAG_AUTOARRANGE)
        except Exception:
            pass
        auto = auto_style
        return {"auto_arrange": auto, "snap_to_grid": snap,
                "icons_visible": self._icons_visible_state()}"""),

    P("""    def disable_auto_arrange(self) -> tuple:
        \"\"\"尝试在本次会话内关闭\"自动排列图标\"。返回 (是否成功, 说明)。\"\"\"
        self.ensure()
        if not self.view_flags()["auto_arrange"]:
            return True, "自动排列图标当前已关闭。"
        style = _get_style(self.hwnd_listview) or 0
        try:
            _set_style(self.hwnd_listview, style & ~LVS_AUTOARRANGE)
            user32.InvalidateRect(self.hwnd_listview, None, True)
            user32.RedrawWindow(self.hwnd_listview, None, None,
                                RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW)
            time.sleep(0.15)
        except Exception as exc:
            return False, "关闭失败：%s" % exc
        if not self.view_flags()["auto_arrange"]:
            return True, "已在本次会话关闭自动排列图标。\\n如需永久生效，请右键桌面 → 查看 → 取消勾选“自动排列图标”。"
        return False, ("系统拒绝了样式修改。\\n\\n请手动关闭：右键桌面空白处 → 查看 → 取消勾选“自动排列图标”。")""",
      """    def _auto_arrange_by_style(self) -> bool:
        \"\"\"只读 ListView 实时样式位，避开注册表 FFlags 的滞后值。\"\"\"
        self.ensure()
        return bool((_get_style(self.hwnd_listview) or 0) & LVS_AUTOARRANGE)

    def disable_auto_arrange(self) -> tuple:
        \"\"\"尝试在本次会话内关闭\"自动排列图标\"。返回 (是否成功, 说明)。\"\"\"
        self.ensure()
        if not self.view_flags()["auto_arrange"]:
            self._session_auto_off = False
            return True, "自动排列图标当前已关闭。"
        style = _get_style(self.hwnd_listview) or 0
        try:
            _set_style(self.hwnd_listview, style & ~LVS_AUTOARRANGE)
            user32.InvalidateRect(self.hwnd_listview, None, True)
            user32.RedrawWindow(self.hwnd_listview, None, None,
                                RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW)
            time.sleep(0.15)
        except Exception as exc:
            return False, "关闭失败：%s" % exc
        # 用实时样式位验证，而不是再次调用 view_flags()——后者会被旧注册表值干扰。
        if not self._auto_arrange_by_style():
            self._session_auto_off = True
            return True, "已在本次会话关闭自动排列图标。\\n如需永久生效，请右键桌面 → 查看 → 取消勾选“自动排列图标”。"
        self._session_auto_off = False
        return False, ("系统拒绝了样式修改。\\n\\n请手动关闭：右键桌面空白处 → 查看 → 取消勾选“自动排列图标”。")"""),
  ])

# ============================================================================
# 第 2 轮 · 正确性
# ============================================================================
R(2, "正确性",
  "修复隐藏/显示状态的三级降级不一致：第三级只 ShowWindow 隐藏控件，注册表 HideIcons 不变，界面与日志仍误报“图标可见”。",
  "引入会话内可见状态覆盖，使 view_flags()/icons_visible() 反映真实状态，并在注册表追上后立即清除覆盖。",
  [
    P("""        self._force_listview_visibility(visible)
        ok = bool(user32.IsWindowVisible(self.hwnd_listview)) == bool(visible)""",
      """        self._force_listview_visibility(visible)
        ok = bool(user32.IsWindowVisible(self.hwnd_listview)) == bool(visible)"""),

    P("""    def _force_listview_visibility(self, visible: bool) -> None:
        try:
            if bool(user32.IsWindowVisible(self.hwnd_listview)) != bool(visible):
                user32.ShowWindow(self.hwnd_listview, SW_SHOW if visible else SW_HIDE)
        except Exception:
            pass

    def icons_visible(self) -> bool:
        return not read_hide_icons()""",
      """    def _force_listview_visibility(self, visible: bool) -> None:
        try:
            if bool(user32.IsWindowVisible(self.hwnd_listview)) != bool(visible):
                user32.ShowWindow(self.hwnd_listview, SW_SHOW if visible else SW_HIDE)
        except Exception:
            pass
        # 三级降级只改了控件窗口可见性，注册表 HideIcons 不会同步。
        # 记录会话内真实状态，避免界面/日志仍显示“图标可见”；
        # 一旦注册表值与目标一致（前两级成功），立即清除覆盖。
        want_hidden = not visible
        self._session_hidden = None if read_hide_icons() == want_hidden else want_hidden

    def _icons_visible_state(self) -> bool:
        \"\"\"综合注册表与会话内临时状态，返回图标当前是否可见。\"\"\"
        if self._session_hidden is not None:
            return not self._session_hidden
        return not read_hide_icons()

    def icons_visible(self) -> bool:
        return self._icons_visible_state()"""),
  ])

# ============================================================================
# 第 3 轮 · 边界情况
# ============================================================================
R(3, "边界情况",
  "加固方案持久化：相对路径保存、导出原子写、导入结构校验。",
  "原 save() 对无目录路径会崩溃；导出直接覆写目标文件，中途失败会留下半截 JSON；导入仅检查 'icons' 键，任意 JSON 都可能被当成方案。",
  [
    P("""    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp\"""",
      """    def save(self) -> None:
        # path 可能是相对文件名（dirname 为空），直接 makedirs("") 会抛异常
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        tmp = self.path + ".tmp\""""),

    P("""        with open(path, "w", encoding="utf-8") as fp:
            json.dump({"app": APP_NAME, "version": 1, "scheme": s}, fp,
                      ensure_ascii=False, indent=1)""",
      """        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump({"app": APP_NAME, "version": APP_VERSION, "scheme": s}, fp,
                      ensure_ascii=False, indent=1)
        os.replace(tmp, path)"""),

    P("""        added = 0
        for s in items:
            if not isinstance(s, dict) or "icons" not in s:
                continue
            s = dict(s)""",
      """        added = 0
        for s in items:
            if not isinstance(s, dict) or not isinstance(s.get("icons"), list):
                continue
            # 至少要有图标或显示器信息，避免把任意 JSON 误当成布局导入
            if not s.get("icons") and not s.get("monitors"):
                continue
            s = dict(s)"""),
  ])

# ============================================================================
# 第 4 轮 · 完整性
# ============================================================================
R(4, "完整性",
  "让“方案文件损坏已备份”的提示真正触达用户。",
  "LayoutStore.load() 在 JSON 损坏时把信息写入 self.last_error，但界面从未读取，用户不知道数据被改名备份。补齐展示链路。",
  [
    P("""    def load(self) -> None:
        try:""",
      """    @property
    def load_warning(self) -> str:
        \"\"\"加载阶段产生的可展示告警（例如损坏文件已备份）。\"\"\"
        return getattr(self, "last_error", "")

    def load(self) -> None:
        try:"""),

    P("""        self.store = LayoutStore()
        self.desktop = None""",
      """        self.store = LayoutStore()
        self._pending_log = self.store.load_warning
        self.desktop = None"""),

    P("""        self._build()
        root.update_idletasks()""",
      """        self._build()
        if self._pending_log:
            self.logmsg(self._pending_log, "warn")
        root.update_idletasks()"""),
  ])

# ============================================================================
# 第 5 轮 · 边界情况
# ============================================================================
R(5, "边界情况",
  "限制跨进程读取的图标数量与文本长度上界。",
  "异常情况下 LVM_GETITEMCOUNT 可能返回极大值导致界面长时间冻结；LVM_GETITEMTEXTW 的返回值未被上界校验，可能越界读取远程缓冲区。",
  [
    P("""        count = self.icon_count(settle=settle)
        icons = []
        if count <= 0:
            return icons""",
      """        # 上限保护：异常场景下图标数可能被读成极大值，避免长时间卡住 UI
        count = min(self.icon_count(settle=settle), 10000)
        icons = []
        if count <= 0:
            return icons"""),

    P("""                got = int(user32.SendMessageW(lv, LVM_GETITEMTEXTW, i, mem.addr + struct_size))
                name = ""
                if got > 0:
                    raw = mem.read(min(text_chars, got + 1) * 2, text_off)
                    name = raw.decode("utf-16-le", "ignore").split("\\x00")[0]""",
      """                got = int(user32.SendMessageW(lv, LVM_GETITEMTEXTW, i, mem.addr + struct_size))
                name = ""
                if 0 < got <= text_chars:
                    raw = mem.read(min(got + 1, text_chars) * 2, text_off)
                    name = raw.decode("utf-16-le", "ignore").partition("\\x00")[0]"""),
  ])

# ============================================================================
# 第 6 轮 · 正确性
# ============================================================================
R(6, "正确性",
  "提高显示器匹配的置信门槛并消除排序不确定性。",
  "原逻辑中仅“分辨率相同”即可得到 20 分并参与配对，两块同分辨率副屏互换或分辨率变更时会误映射；排序只按分数，同分时依赖遍历顺序。",
  [
    P("""            if score:
                pairs.append((score, ri, ci))
    pairs.sort(key=lambda t: -t[0])""",
      """            # 只保留足够可信的匹配：仅“分辨率相同”不足以认定是同一块屏，
            # 否则两块同型号副屏互换时会把图标映射到错误的显示器。
            if score >= 25:
                pairs.append((score, ri, ci))
    pairs.sort(key=lambda t: (-t[0], t[1], t[2]))"""),
  ])

# ============================================================================
# 第 7 轮 · 边界情况
# ============================================================================
R(7, "边界情况",
  "恢复计划计算防御脏数据：空显示器、非法记录项、归一化坐标越界。",
  "外部导入的 JSON 可能含非字典记录、nx/ny 为字符串或超出 [0,1]，原代码会抛 TypeError 或把图标算到屏幕外。",
  [
    P("""def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")""",
      """def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _clamp01(v) -> float:
    \"\"\"把归一化坐标限制在 [0, 1]，防止脏数据把图标算到屏幕外。\"\"\"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.5
    if f != f:  # NaN
        return 0.5
    return 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)"""),

    P("""    rec_mons = [Monitor.from_dict(d) for d in scheme.get("monitors", [])]
    mapping = match_monitors(rec_mons, monitors)""",
      """    if not monitors:
        raise DesktopError("当前未检测到任何显示器，无法计算恢复位置。")
    rec_mons = [Monitor.from_dict(d) for d in scheme.get("monitors", [])]
    mapping = match_monitors(rec_mons, monitors)"""),

    P("""    for rec in scheme.get("icons", []):
        name = rec.get("name", "")""",
      """    for rec in scheme.get("icons", []):
        if not isinstance(rec, dict):
            continue
        name = rec.get("name", "")"""),

    P("""                vx = m.left + int(nx * m.width)
                vy = m.top + int(ny * m.height)
            remapped += 1""",
      """                vx = m.left + int(_clamp01(nx) * m.width)
                vy = m.top + int(_clamp01(ny) * m.height)
            remapped += 1"""),

    P("""                vx = cur.left + int(nx * cur.width)
                vy = cur.top + int(ny * cur.height)
                remapped += 1""",
      """                vx = cur.left + int(_clamp01(nx) * cur.width)
                vy = cur.top + int(_clamp01(ny) * cur.height)
                remapped += 1"""),
  ])

# ============================================================================
# 第 8 轮 · 正确性
# ============================================================================
R(8, "正确性",
  "恢复后的校验阶段重新读取 ListView 原点，避免 Explorer 重建造成假失败。",
  "写入坐标后资源管理器可能重建列表并轻微移动客户区原点，仍用写入前的 origin 计算偏差会误判为未就位，触发无谓的 warn 与重试。",
  [
    P("""        # 校验（位置写入后系统需要短暂时间稳定，失败时重试一次）
        def _verify():
            after = {ic.index: ic for ic in desktop.read_icons()}""",
      """        # 写入后 Explorer 可能重建列表并轻微移动 ListView 原点，
        # 校验阶段重新读取原点，避免产生“假失败”。
        origin_now = desktop.origin()

        # 校验（位置写入后系统需要短暂时间稳定，失败时重试一次）
        def _verify():
            after = {ic.index: ic for ic in desktop.read_icons()}"""),

    P("""                dx = abs((ic.x + origin[0]) - m["vx"])
                dy = abs((ic.y + origin[1]) - m["vy"])""",
      """                dx = abs((ic.x + origin_now[0]) - m["vx"])
                dy = abs((ic.y + origin_now[1]) - m["vy"])"""),
  ])


# ============================================================================
# 第 9 轮 · 性能
# ============================================================================
R(9, "性能",
  "降低图标数量稳定等待与后台扫描频率。",
  "settle 逻辑最坏阻塞 1.68s，且“一次相等即返回”在 Explorer 抖动时不可靠；焦点触发的扫描过于频繁，反复跨进程读取。改为短间隔 + 两次连续稳定，并适度节流。",
  [
    P("""        if settle and c != self._last_count:
            prev = c
            for _ in range(14):
                time.sleep(0.12)
                c2 = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
                if c2 == prev and c2 > 0:
                    break
                prev = c2
            c = prev""",
      """        if settle and c != self._last_count:
            prev = c
            stable = 0
            # 更短间隔 + 两次连续稳定：最坏等待由 ~1.68s 降到 <=0.64s，
            # 同时比“一次相等就返回”更能抵抗资源管理器异步重建的抖动。
            for _ in range(8):
                time.sleep(0.08)
                c2 = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
                if c2 == prev and c2 > 0:
                    stable += 1
                    if stable >= 2:
                        break
                else:
                    stable = 0
                prev = c2
            c = prev"""),

    P("""        if not force and now - self._last_scan < 1.2:
            return True""",
      """        if not force and now - self._last_scan < 1.5:
            return True"""),

    P("""        if time.time() - self._last_scan > 2.5:
            self.scan()""",
      """        if time.time() - self._last_scan > 3.0:
            self.scan()"""),
  ])

# ============================================================================
# 第 10 轮 · 性能
# ============================================================================
R(10, "性能",
  "精简批量写入后的重绘调用，并让等待时长随移动数量自适应。",
  "RedrawWindow 的 RDW_INVALIDATE 已覆盖 InvalidateRect，重复调用造成多余开销；无论移动 1 个还是 200 个图标都固定 sleep 0.2s。",
  [
    P("""        user32.InvalidateRect(lv, None, True)
        user32.RedrawWindow(lv, None, None,
                            RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME)
        time.sleep(0.2)""",
      """        # RDW_INVALIDATE 已覆盖 InvalidateRect，去掉一次重复调用；
        # 等待时长随移动数量自适应，少量图标时不再固定阻塞 0.2s。
        user32.RedrawWindow(lv, None, None,
                            RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME)
        time.sleep(min(0.25, 0.04 + len(moves) * 0.001))"""),
  ])

# ============================================================================
# 第 11 轮 · 可读性
# ============================================================================
R(11, "可读性",
  "抽取 primary_index() 助手，消除四处重复的“找主屏”表达式，并移除未使用变量。",
  "同一段 next(...) 表达式散落在 capture_layout / build_restore_plan / _center_root / _update_header；capture_layout 中的 primary_idx 赋值后从未使用。",
  [
    P("""def virtual_bounds(monitors: list) -> tuple:""",
      """def primary_index(monitors: list) -> int:
    \"\"\"返回主屏下标；没有主屏标记时退回第一块屏。\"\"\"
    return next((i for i, m in enumerate(monitors) if m.primary), 0)


def virtual_bounds(monitors: list) -> tuple:"""),

    P("""    v_left, v_top, v_right, v_bottom = virtual_bounds(monitors)
    primary_idx = next((i for i, m in enumerate(monitors) if m.primary), 0)

    rec_icons = []""",
      """    v_left, v_top, v_right, v_bottom = virtual_bounds(monitors)

    rec_icons = []"""),

    P("""    primary_cur = next((i for i, m in enumerate(monitors) if m.primary), 0)""",
      """    primary_cur = primary_index(monitors)"""),

    P("""            prim = next((m for m in mons if m.primary), mons[0])
            x = prim.left + max(0, (prim.width - w) // 2)""",
      """            prim = mons[primary_index(mons)]
            x = prim.left + max(0, (prim.width - w) // 2)"""),

    P("""        prim = next((m for m in mons if m.primary), mons[0])""",
      """        prim = mons[primary_index(mons)]"""),
  ])

# ============================================================================
# 第 12 轮 · 完整性
# ============================================================================
R(12, "完整性",
  "新增纯逻辑离线回归自检（--logic-selftest），覆盖同几何/换分辨率/拔屏/缺失图标/脏数据五类场景。",
  "原 --selftest 依赖真实 Windows 桌面，无法在无界面或 CI 环境验证核心算法。新增不依赖任何 Win32 调用的回归用例，并可在本机直接执行验证；同时修补发现的 int() 脏数据崩溃点。",
  [
    P("""        vx, vy = int(rec.get("x", 0)), int(rec.get("y", 0))

        if cur_idx is None:""",
      """        try:
            vx, vy = int(rec.get("x", 0)), int(rec.get("y", 0))
        except (TypeError, ValueError):
            vx, vy = 0, 0

        if cur_idx is None:"""),

    P("""def selftest() -> int:
    \"\"\"无界面自检：扫描桌面图标与显示器信息。\"\"\"""",
      """def logic_selftest() -> int:
    \"\"\"纯逻辑自检：不依赖 Windows 桌面，可在任意平台运行的核心算法回归。\"\"\"
    checks = []

    def ck(cond, label):
        checks.append((bool(cond), label))

    m1 = Monitor(device=r"\\\\.\\DISPLAY1", device_id="MONITOR\\AAA\\1",
                 primary=True, left=0, top=0, right=1920, bottom=1080, dpi=96)
    m2 = Monitor(device=r"\\\\.\\DISPLAY2", device_id="MONITOR\\BBB\\1",
                 left=1920, top=0, right=3520, bottom=1080, dpi=96)
    ck(primary_index([m2, m1]) == 1, "primary_index 忽略列表顺序")
    ck(m1.contains(10, 10) and not m1.contains(1920, 0), "contains 为右/下开区间")
    ck(_clamp01(-3) == 0.0 and _clamp01(9) == 1.0 and _clamp01("x") == 0.5,
       "_clamp01 处理越界/非法值")

    # A：几何完全一致 -> 使用原始精确坐标
    scheme = {
        "monitors": [m1.to_dict()],
        "icons": [{"name": "A", "x": 100, "y": 200, "mon": 0,
                   "nx": 100 / 1920, "ny": 200 / 1080}],
    }
    plan = build_restore_plan(scheme, [m1], (0, 0),
                              [DesktopIcon(index=0, name="A", x=100, y=200)], (96, 96))
    ck(len(plan["moves"]) == 1 and plan["moves"][0]["vx"] == 100
       and plan["moves"][0]["vy"] == 200, "同几何使用原始精确坐标")
    ck(plan["remapped"] == 0, "同几何不标记为换算")

    # B：分辨率变化 -> 按归一化比例换算且落在屏幕内
    m1_new = Monitor(device=r"\\\\.\\DISPLAY1", device_id="MONITOR\\AAA\\1",
                     primary=True, left=0, top=0, right=1280, bottom=720, dpi=96)
    plan = build_restore_plan(scheme, [m1_new], (0, 0),
                              [DesktopIcon(index=0, name="A", x=50, y=50)], (96, 96))
    ck(plan["remapped"] == 1, "分辨率变化标记为换算")
    mv = plan["moves"][0]
    ck(0 <= mv["vx"] < 1280 and 0 <= mv["vy"] < 720, "换算结果在目标屏幕内")
    ck(abs(mv["vx"] - round(100 / 1920 * 1280)) <= 1, "换算使用归一化 X 比例")

    # C：记录时的显示器被拔掉 -> 图标落到主屏且不越界
    scheme2 = {
        "monitors": [m2.to_dict()],
        "icons": [{"name": "A", "x": 2000, "y": 300, "mon": 0,
                   "nx": (2000 - 1920) / 1600, "ny": 300 / 1080}],
    }
    plan = build_restore_plan(scheme2, [m1], (0, 0),
                              [DesktopIcon(index=0, name="A", x=1, y=1)], (96, 96))
    ck(plan["remapped"] >= 1 and plan["moves"][0]["mon"] == 0, "拔屏后落到主屏")
    ck(0 <= plan["moves"][0]["vx"] < 1920, "拔屏换算不越界")

    # D：缺失 / 新增图标统计
    plan = build_restore_plan({"monitors": [m1.to_dict()], "icons": [
        {"name": "GONE", "x": 1, "y": 1, "mon": 0, "nx": 0, "ny": 0},
        {"name": "HERE", "x": 2, "y": 2, "mon": 0, "nx": 0, "ny": 0},
    ]}, [m1], (0, 0), [DesktopIcon(index=0, name="HERE", x=2, y=2)], (96, 96))
    ck(plan["missing"] == ["GONE"] and plan["extra"] == [], "缺失图标被统计")

    # E：脏数据不抛异常
    dirty = {"monitors": [m1.to_dict()], "icons": [
        "not-a-dict",
        {"name": "A", "x": "oops", "y": None, "mon": 99, "nx": 99, "ny": -9},
    ]}
    try:
        plan = build_restore_plan(dirty, [m1], (0, 0),
                                  [DesktopIcon(index=0, name="A", x=0, y=0)], (96, 96))
        ck(0 <= plan["moves"][0]["vx"] < 1920, "脏数据被夹取到屏幕内")
    except Exception as exc:
        ck(False, "脏数据不应抛异常: %s" % exc)

    print("%s v%s 纯逻辑自检" % (APP_NAME, APP_VERSION))
    bad = [label for ok, label in checks if not ok]
    for ok, label in checks:
        print("  %s %s" % ("OK " if ok else "FAIL", label))
    if bad:
        print("纯逻辑自检失败：%d 项" % len(bad))
        return 1
    print("纯逻辑自检通过：%d 项" % len(checks))
    return 0


def selftest() -> int:
    \"\"\"无界面自检：扫描桌面图标与显示器信息。\"\"\""""),

    P("""    enable_dpi_awareness()
    if "--selftest" in sys.argv:
        return selftest()""",
      """    if "--logic-selftest" in sys.argv:
        return logic_selftest()
    enable_dpi_awareness()
    if "--selftest" in sys.argv:
        return selftest()"""),
  ])

# ============================================================================
# 第 13 轮 · 正确性
# ============================================================================
R(13, "正确性",
  "修复“当前方案”标记在同名图标场景下的错误匹配。",
  "原代码用 {name: pos} 字典去重，同名图标只保留最后一个位置，多个记录会同时匹配到同一图标，导致错误的“● 当前”标记。",
  [
    P("""            cur = {ic.name: (ic.x + ox, ic.y + oy) for ic in self._scan_cache}
            best = None
            for s in self.store.schemes:
                icons = s.get("icons", [])
                if len(icons) != len(self._scan_cache):
                    continue
                ok = True
                for rec in icons:
                    pos = cur.get(rec.get("name"))
                    if pos is None or abs(pos[0] - rec.get("x", 0)) > 3 \\
                            or abs(pos[1] - rec.get("y", 0)) > 3:
                        ok = False
                        break
                if ok:
                    best = s["id"]
                    break""",
      """            cur = {}
            for ic in self._scan_cache:
                cur.setdefault(ic.name, []).append((ic.x + ox, ic.y + oy))
            best = None
            for s in self.store.schemes:
                icons = s.get("icons", [])
                if len(icons) != len(self._scan_cache):
                    continue
                ok = True
                # 同名图标必须按位置一一配对，不能都指向同一个当前图标
                used = set()
                for rec in icons:
                    positions = cur.get(rec.get("name"), [])
                    hit = next((j for j, p in enumerate(positions)
                                if j not in used
                                and abs(p[0] - rec.get("x", 0)) <= 3
                                and abs(p[1] - rec.get("y", 0)) <= 3), None)
                    if hit is None:
                        ok = False
                        break
                    used.add(hit)
                if ok:
                    best = s["id"]
                    break"""),
  ])

# ============================================================================
# 第 14 轮 · 边界情况
# ============================================================================
R(14, "边界情况",
  "为所有 UI 操作回调增加统一异常边界。",
  "Tk 回调中的异常经常被静默吞掉，用户只看到按钮无反应。统一装饰器记录日志并弹出可读错误，同时不中断程序。",
  [
    P("""import ctypes.wintypes as wt
import json""",
      """import ctypes.wintypes as wt
import functools
import json"""),

    P("""class DesktopError(Exception):
    \"\"\"面向用户的错误：message 可直接展示在界面上。\"\"\"""",
      """class DesktopError(Exception):
    \"\"\"面向用户的错误：message 可直接展示在界面上。\"\"\"


def safe_action(fn):
    \"\"\"UI 回调的统一异常边界：记录日志并提示，避免异常被 Tk 静默吞掉。\"\"\"
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except Exception as exc:
            msg = "%s 出错：%s" % (fn.__name__, exc)
            try:
                self.logmsg(msg, "err")
            except Exception:
                pass
            try:
                if messagebox is not None:
                    messagebox.showerror("操作出错", msg, parent=self.root)
            except Exception:
                pass
            return None
    return wrapper"""),

    P("""    def do_capture(self):""", """    @safe_action
    def do_capture(self):"""),
    P("""    def do_update(self):""", """    @safe_action
    def do_update(self):"""),
    P("""    def do_rename(self):""", """    @safe_action
    def do_rename(self):"""),
    P("""    def do_delete(self):""", """    @safe_action
    def do_delete(self):"""),
    P("""    def do_export(self):""", """    @safe_action
    def do_export(self):"""),
    P("""    def do_import(self):""", """    @safe_action
    def do_import(self):"""),
    P("""    def do_restore(self, scheme=None):""", """    @safe_action
    def do_restore(self, scheme=None):"""),
    P("""    def do_undo(self):""", """    @safe_action
    def do_undo(self):"""),
    P("""    def do_hide_icons(self):""", """    @safe_action
    def do_hide_icons(self):"""),
    P("""    def do_show_icons(self):""", """    @safe_action
    def do_show_icons(self):"""),
    P("""    def show_help(self):""", """    @safe_action
    def show_help(self):"""),
  ])

# ============================================================================
# 第 15 轮 · 完整性
# ============================================================================
R(15, "完整性",
  "补齐键盘快捷键（F5 / Ctrl+N / Ctrl+Z / Delete）并同步内置帮助。",
  "高频操作仅能通过鼠标完成；帮助窗口也未提示任何快捷方式。增加快捷键并在输入框内让位给原生编辑行为。",
  [
    P("""        root.bind("<FocusIn>", self._on_focus)
        root.bind("<Configure>", self._on_root_configure)""",
      """        root.bind("<FocusIn>", self._on_focus)
        root.bind("<Configure>", self._on_root_configure)

        # 常用操作快捷键；输入框内不拦截，保留 Ctrl+Z 等原生编辑行为
        def _shortcut(action):
            def _handler(event):
                if isinstance(event.widget, (tk.Entry, tk.Text)):
                    return
                action()
                return "break"
            return _handler
        root.bind("<F5>", _shortcut(lambda: self.scan(force=True)))
        root.bind("<Control-n>", _shortcut(self.do_capture))
        root.bind("<Control-z>", _shortcut(self.do_undo))
        root.bind("<Delete>", _shortcut(self.do_delete))"""),

    P("""        add("基本用法\\n", "h")""",
      """        add("快捷键\\n", "h")
        add("F5 刷新扫描 · Ctrl+N 记录当前布局 · Ctrl+Z 撤销上次恢复 · Delete 删除选中方案\\n\\n")
        add("基本用法\\n", "h")"""),
  ])

# ============================================================================
# 第 16 轮 · 完整性
# ============================================================================
R(16, "完整性",
  "利用已存在但一直闲置的 settings 字段持久化窗口几何与选中方案。",
  "LayoutStore 的数据结构预留了 settings，却从未写入；每次启动窗口位置、上次选中的方案都会丢失。",
  [
    P("""    def _center_root(self):
        \"\"\"在主屏工作区内居中（多屏时避免窗口跑到副屏）。\"\"\"
        t = self.theme
        w, h = t.px(1080), t.px(700)""",
      """    def _center_root(self):
        \"\"\"有历史几何时恢复之；否则在主屏工作区内居中（多屏时避免跑到副屏）。\"\"\"
        t = self.theme
        saved = (self.store.data.get("settings") or {}).get("geometry")
        if saved:
            try:
                self.root.geometry(saved)
                return
            except Exception:
                pass
        w, h = t.px(1080), t.px(700)"""),

    P("""        children = self.tree.get_children()
        if children and not self.tree.selection():
            self.tree.selection_set(children[0])""",
      """        children = self.tree.get_children()
        saved_id = (self.store.data.get("settings") or {}).get("selected")
        if saved_id and self.tree.exists(saved_id):
            self.tree.selection_set(saved_id)
        elif children and not self.tree.selection():
            self.tree.selection_set(children[0])"""),

    P("""    def on_close(self):
        try:
            if self.desktop:
                self.desktop.close()
        except Exception:
            pass
        self.root.destroy()""",
      """    def on_close(self):
        try:
            settings = self.store.data.setdefault("settings", {})
            settings["geometry"] = self.root.geometry()
            sel = self.tree.selection()
            settings["selected"] = sel[0] if sel else None
            self.store.save()
        except Exception:
            pass
        try:
            if self.desktop:
                self.desktop.close()
        except Exception:
            pass
        self.root.destroy()"""),
  ])


# ============================================================================
# 第 17 轮 · 正确性
# ============================================================================
R(17, "正确性",
  "补齐 Win64 函数原型绑定，避免 64 位 HWND/HDC 被默认 c_int 截断。",
  "GetDC/GetParent/DwmSetWindowAttribute/SetProcessDpiAware 等未声明 argtypes/restype；ctypes 默认按 32 位整数处理返回值与参数，在 64 位 Windows 上可能截断句柄，导致深色标题栏与 DPI 回退静默失效。",
  [
    P("""    u.EnumDisplayDevicesW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    # 32/64 位兼容的 GetWindowLongPtr""",
      """    u.EnumDisplayDevicesW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    # Win64 句柄/布尔返回值必须使用正确原型：默认 c_int 会截断 64 位 HWND/HDC
    u.IsWindow.restype = wt.BOOL
    u.IsWindowVisible.restype = wt.BOOL
    u.ShowWindow.restype = wt.BOOL
    u.RedrawWindow.restype = wt.BOOL
    u.InvalidateRect.restype = wt.BOOL
    u.EnumWindows.restype = wt.BOOL
    u.GetMonitorInfoW.restype = wt.BOOL
    u.GetDC.restype = wt.HDC
    u.GetDC.argtypes = [wt.HWND]
    u.ReleaseDC.restype = ctypes.c_int
    u.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    u.GetParent.restype = wt.HWND
    u.GetParent.argtypes = [wt.HWND]
    # Win32 正确导出名是 SetProcessDPIAware（DPI 大写），与调用处保持一致。
    try:
        u.SetProcessDPIAware.restype = wt.BOOL
        u.SetProcessDPIAware.argtypes = []
    except AttributeError:  # 极老系统无此 API，交给后续分支降级
        pass
    global gdi32
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    gdi32.GetDeviceCaps.restype = ctypes.c_int
    gdi32.GetDeviceCaps.argtypes = [wt.HDC, ctypes.c_int]
    # 32/64 位兼容的 GetWindowLongPtr"""),

    P("""_get_style = None
_set_style = None
_bind_prototypes()""",
      """_get_style = None
_set_style = None
gdi32 = None
_bind_prototypes()"""),

    P("""        hdc = user32.GetDC(None)
        dpi = ctypes.WinDLL("gdi32").GetDeviceCaps(hdc, 88)  # LOGPIXELSX
        user32.ReleaseDC(None, hdc)""",
      """        hdc = user32.GetDC(None)
        dpi = gdi32.GetDeviceCaps(hdc, 88) if gdi32 else 0  # LOGPIXELSX
        user32.ReleaseDC(None, hdc)"""),

    P("""        dwmapi = ctypes.WinDLL("dwmapi")
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE，旧版本为 19""",
      """        dwmapi = ctypes.WinDLL("dwmapi")
        # 未声明 argtypes 时 ctypes 把 HWND 当 c_int 传入，64 位下可能被截断
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD,
                                                  ctypes.c_void_p, wt.DWORD]
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE，旧版本为 19"""),
  ])

# ============================================================================
# 第 18 轮 · 正确性
# ============================================================================
R(18, "正确性",
  "恢复校验阶段在索引失效时按图标名称兜底匹配。",
  "写入坐标后 Explorer 若重建 ListView，图标索引会整体偏移，原校验只按 index 查找，会把成功就位的图标误判为 failed。",
  [
    P("""        def _verify():
            after = {ic.index: ic for ic in desktop.read_icons()}
            exact = snapped = failed = 0
            max_dev = 0
            for m in plan["moves"]:
                ic = after.get(m["index"])
                if ic is None:
                    failed += 1
                    continue""",
      """        def _verify():
            after_icons = desktop.read_icons()
            after = {ic.index: ic for ic in after_icons}
            by_name = {}
            for ic in after_icons:
                by_name.setdefault(ic.name, []).append(ic)
            name_used = set()
            exact = snapped = failed = 0
            max_dev = 0
            for m in plan["moves"]:
                ic = after.get(m["index"])
                # Explorer 重建列表后索引可能整体偏移，按名称兜底再找一次
                if ic is None:
                    cands = by_name.get(m["name"], [])
                    pick = next((j for j, c in enumerate(cands)
                                 if j not in name_used), None)
                    if pick is not None:
                        ic = cands[pick]
                        name_used.add(pick)
                if ic is None:
                    failed += 1
                    continue"""),
  ])

# ============================================================================
# 第 19 轮 · 性能
# ============================================================================
R(19, "性能",
  "撤销备份复用本轮已扫描的数据，减少一次完整的跨进程扫描。",
  "do_restore 先 scan()，再 capture_layout()（内部又建 Desktop 全量扫描），最后 execute_restore() 第三次扫描。三份数据在几百毫秒内依次取得，既慢又可能因桌面变化而不一致。抽出纯函数 scheme_from_scan 复用已有快照。",
  [
    P("""def capture_layout(name: str, note: str = "") -> dict:
    \"\"\"抓取当前桌面布局，返回方案字典。坐标以虚拟屏像素为准。\"\"\"
    desktop = Desktop()
    try:
        monitors = enum_monitors()
        origin_x, origin_y = desktop.origin()
        icons = desktop.read_icons(settle=True)
        flags = desktop.view_flags()
        spacing = desktop.spacing()
    finally:
        desktop.close()

    v_left, v_top, v_right, v_bottom = virtual_bounds(monitors)""",
      """def scheme_from_scan(name: str, monitors: list, origin: tuple, icons: list,
                     flags: dict, spacing: tuple, note: str = "") -> dict:
    \"\"\"把已扫描的数据组装成方案字典，避免重复做跨进程扫描。\"\"\"
    origin_x, origin_y = origin
    v_left, v_top, v_right, v_bottom = virtual_bounds(monitors)"""),

    P("""        "flags": flags,
        "icons": rec_icons,
    }


def match_monitors(rec_mons: list, cur_mons: list) -> dict:""",
      """        "flags": flags,
        "icons": rec_icons,
    }


def capture_layout(name: str, note: str = "") -> dict:
    \"\"\"抓取当前桌面布局，返回方案字典。坐标以虚拟屏像素为准。\"\"\"
    desktop = Desktop()
    try:
        monitors = enum_monitors()
        origin = desktop.origin()
        icons = desktop.read_icons(settle=True)
        flags = desktop.view_flags()
        spacing = desktop.spacing()
    finally:
        desktop.close()
    return scheme_from_scan(name, monitors, origin, icons, flags, spacing, note)


def match_monitors(rec_mons: list, cur_mons: list) -> dict:"""),

    P("""        try:
            self.store.set_undo(capture_layout("恢复前的布局", note="自动备份"))
        except Exception as exc:""",
      """        try:
            # 复用本轮 do_restore 已扫描的数据，少一次完整跨进程扫描
            backup = scheme_from_scan(
                "恢复前的布局", self.status["monitors"], self._scan_origin,
                self._scan_cache, self.status["flags"],
                self.desktop.spacing() if self.desktop else (96, 96),
                note="自动备份")
            self.store.set_undo(backup)
        except Exception as exc:"""),
  ])

# ============================================================================
# 第 20 轮 · 边界情况
# ============================================================================
R(20, "边界情况",
  "导入方案深度清洗：文件大小、方案数、图标数、字段类型与名称长度上限。",
  "恶意或误操作的超大 JSON 可能让界面卡死或列表控件异常；字段类型不规范会在详情渲染时抛错。增加显式上限与逐字段清洗。",
  [
    P("""    def import_file(self, path: str) -> int:
        with open(path, "r", encoding="utf-8") as fp:
            raw = json.load(fp)""",
      """    MAX_IMPORT_SCHEMES = 200
    MAX_IMPORT_ICONS = 5000
    MAX_NAME_LEN = 80

    def _sanitize_scheme(self, s: dict) -> dict:
        \"\"\"清洗外部方案：限制数量/长度/类型，避免异常数据拖垮界面。\"\"\"
        s = dict(s)
        s["name"] = str(s.get("name") or "导入的布局")[:self.MAX_NAME_LEN]
        if not isinstance(s.get("icons"), list):
            s["icons"] = []
        s["icons"] = [ic for ic in s["icons"][:self.MAX_IMPORT_ICONS]
                      if isinstance(ic, dict)]
        if not isinstance(s.get("monitors"), list):
            s["monitors"] = []
        s["monitors"] = [m for m in s["monitors"][:16] if isinstance(m, dict)]
        return s

    def import_file(self, path: str) -> int:
        if os.path.getsize(path) > 32 * 1024 * 1024:
            raise DesktopError("方案文件超过 32 MB，拒绝导入。")
        with open(path, "r", encoding="utf-8") as fp:
            raw = json.load(fp)"""),

    P("""        for s in items:
            if not isinstance(s, dict) or not isinstance(s.get("icons"), list):
                continue
            # 至少要有图标或显示器信息，避免把任意 JSON 误当成布局导入
            if not s.get("icons") and not s.get("monitors"):
                continue
            s = dict(s)""",
      """        for s in items[:self.MAX_IMPORT_SCHEMES]:
            if not isinstance(s, dict) or not isinstance(s.get("icons"), list):
                continue
            # 至少要有图标或显示器信息，避免把任意 JSON 误当成布局导入
            if not s.get("icons") and not s.get("monitors"):
                continue
            s = self._sanitize_scheme(s)"""),
  ])

# ============================================================================
# 第 21 轮 · 一致性
# ============================================================================
R(21, "一致性",
  "版本号升级至 v1.1.0，并补齐 --version / --help 命令行入口。",
  "源码仍标注 1.0.0，与迭代后的实际能力不符；命令行仅有 --selftest，缺少标准版本与帮助选项。",
  [
    P("""APP_VERSION = "1.0.0\"""", """APP_VERSION = "1.1.0\""""),

    P("""def main() -> int:
    if not IS_WINDOWS:""",
      """def main() -> int:
    if "--version" in sys.argv:
        print("%s v%s" % (APP_NAME, APP_VERSION))
        return 0
    if not IS_WINDOWS:"""),

    P("""    if "--logic-selftest" in sys.argv:
        return logic_selftest()""",
      """    if "--help" in sys.argv or "-h" in sys.argv:
        print("用法: desktop_icon_manager.py [选项]")
        print("  (无参数)         启动图形界面")
        print("  --selftest       扫描真实桌面并打印诊断信息")
        print("  --logic-selftest 运行纯逻辑回归自检（无需 Windows 桌面）")
        print("  --version        显示版本")
        print("  --help           显示本帮助")
        return 0
    if "--logic-selftest" in sys.argv:
        return logic_selftest()"""),
  ])

# ============================================================================
# 第 22 轮 · 可读性
# ============================================================================
R(22, "可读性",
  "消除回归自检固件中的 SyntaxWarning，统一使用原始字符串。",
  "测试固件里 device_id=\"MONITOR\\AAA\\1\" 中的 \\A、\\B 是无效转义，每次导入模块都会产生 SyntaxWarning，干扰用户并掩盖真正的告警。",
  [
    P("""    m1 = Monitor(device=r"\\\\.\\DISPLAY1", device_id="MONITOR\\AAA\\1",""",
      """    m1 = Monitor(device=r"\\\\.\\DISPLAY1", device_id=r"MONITOR\\AAA\\1","""),
    P("""    m2 = Monitor(device=r"\\\\.\\DISPLAY2", device_id="MONITOR\\BBB\\1",""",
      """    m2 = Monitor(device=r"\\\\.\\DISPLAY2", device_id=r"MONITOR\\BBB\\1","""),
    P("""    m1_new = Monitor(device=r"\\\\.\\DISPLAY1", device_id="MONITOR\\AAA\\1",""",
      """    m1_new = Monitor(device=r"\\\\.\\DISPLAY1", device_id=r"MONITOR\\AAA\\1","""),
  ])


# 附加文件轮次（不影响主程序结构，但属于交付物的一部分）
AUX = []


def A(no, dim, goal, reason, path, patches):
    AUX.append({"no": no, "dim": dim, "goal": goal, "reason": reason,
                "path": path, "patches": patches})


A(23, "一致性",
  "让使用说明与最终实现保持一致：版本、快捷键、降级行为、文件清单与更新记录。",
  "文档仍写着 v1.0 时代的行为（如“程序不写注册表”的绝对表述、无快捷键、缺少 dev 目录说明），与最终实现不符，会误导使用者。",
  "使用说明.md",
  [
    P("""# 桌面图标布局管理器 · 使用说明

一个 Windows 桌面图标布局的备份与还原工具：""",
      """# 桌面图标布局管理器 · 使用说明

> 当前版本：v1.1.0（迭代完善版）。命令行可执行 `--logic-selftest` 运行纯逻辑回归自检。

一个 Windows 桌面图标布局的备份与还原工具："""),

    P("""python desktop_icon_manager.py --selftest
```

---

## 二、界面说明""",
      """python desktop_icon_manager.py --selftest
```

其他命令行选项：`--logic-selftest`（不依赖真实桌面的核心算法回归）、`--version`、`--help`。

### 快捷键

`F5` 刷新扫描 · `Ctrl+N` 记录当前布局 · `Ctrl+Z` 撤销上次恢复 · `Delete` 删除选中方案。
在输入框内不拦截，保留系统原生编辑行为。

---

## 二、界面说明"""),

    P("""程序不写注册表（仅读取 `HideIcons` 判断图标可见状态，切换时由资源管理器自身写入），
不安装服务，不产生开机启动项。""",
      """程序不安装服务、不产生开机启动项。显示/隐藏图标时优先通过资源管理器菜单命令完成；
仅当命令无效时才回退写入 `HideIcons` 并广播设置变更（随后由资源管理器接管持久化）。
会话内关闭“自动排列图标”只改 ListView 样式位，不会改写注册表，重启资源管理器后自然恢复。

---

## 九、更新记录（v1.1.0）

- 修正会话内关闭“自动排列图标”后被注册表旧值误判的问题。
- 修正隐藏图标三级降级后的状态显示不一致。
- 显示器匹配增加置信门槛，避免同分辨率屏幕互换时误映射。
- 恢复校验重读原点并按名称兜底匹配，消除假失败。
- 导入/导出增加原子写、结构校验与数量上限；损坏文件告警可见。
- 写入等待与扫描频率自适应，缩短大批量操作耗时。
- 同名图标的“当前方案”标记改为一一配对。
- 统一 UI 回调异常边界；新增快捷键、窗口几何与选中方案记忆。
- 补齐 Win64 句柄原型绑定，修正 64 位下 HWND/HDC 截断隐患。
- 新增 `--logic-selftest` 纯逻辑回归自检（12 项）。"""),

    P("""├─ desktop_icon_manager.py       完整源码（单文件，仅用标准库 ctypes + tkinter）
├─ app.ico                       程序图标
├─ run.bat                       启动脚本
├─ build_exe.bat                 重新打包脚本（需 pyinstaller）
├─ screenshot.png                界面截图
└─ 使用说明.md                    本文档""",
      """├─ desktop_icon_manager.py       完整源码（单文件，仅用标准库 ctypes + tkinter）
├─ app.ico                       程序图标
├─ run.bat                       启动脚本
├─ build_exe.bat                 重新打包脚本（需 pyinstaller）
├─ screenshot.png                界面截图
├─ dev\\make_lnk.py               纯标准库快捷方式生成器
├─ _baseline\\                    初始版本基线（用于迭代对照）
├─ _iterations\\                  逐轮快照（round_01.py … round_24.py）
├─ _patches\\apply_rounds.py      可重复执行的迭代补丁驱动
└─ 使用说明.md / 迭代记录.md       本文档 / 逐轮迭代记录"""),
  ])

A(24, "可读性",
  "清理快捷方式生成器中的死代码与目标路径校验，避免生成无效 .lnk。",
  "make_lnk.py 中存在引用未定义变量 t 的 if False 死分支；UNC/相对路径会在 struct 打包阶段抛出难以理解的错误。增加明确校验与错误信息。",
  "dev/make_lnk.py",
  [
    P("""    local_base_path = t.encode("ascii") + b"\\x00" if False else target.replace("/", "\\\\").encode("ascii") + b"\\x00\"""",
      """    # Shell Link 的 LocalBasePath 以 ANSI 写入，非 ASCII 路径无法正确解析。
    norm = target.replace("/", "\\\\")
    try:
        local_base_path = norm.encode("ascii") + b"\\x00"
    except UnicodeEncodeError:
        raise ValueError("目标路径含非 ASCII 字符，无法写入 LocalBasePath: %s" % target)"""),

    P("""def build_idlist(target: str) -> bytes:
    t = target.replace("/", "\\\\")
    drive = t[0]
    parts = t[3:].split("\\\\")  # folders..., file""",
      """def build_idlist(target: str) -> bytes:
    t = target.replace("/", "\\\\")
    if len(t) < 4 or t[1] != ":" or not t[0].isalpha():
        raise ValueError("目标必须是本地绝对路径（如 I:\\\\app.exe），不支持 UNC 或相对路径: %s" % target)
    drive = t[0].upper()
    parts = [p for p in t[3:].split("\\\\") if p]  # folders..., file
    if not parts:
        raise ValueError("目标路径缺少文件名: %s" % target)"""),

    P("""    blob = build_lnk(exe, os.path.dirname(exe), "桌面图标布局管理器", exe, 0)""",
      """    try:
        blob = build_lnk(exe, os.path.dirname(exe), "桌面图标布局管理器", exe, 0)
    except (ValueError, UnicodeEncodeError) as exc:
        raise SystemExit("无法生成快捷方式：%s" % exc)"""),
  ])


def apply_all(verbose=True):
    with open(BASE, "r", encoding="utf-8") as fp:
        src = fp.read()
    os.makedirs(SNAP, exist_ok=True)
    for rnd in ROUNDS:
        before = src
        for i, (old, new) in enumerate(rnd["patches"]):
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

    # AUX 轮次：每个文件都从其基线重建，保证整套迭代可重复执行（幂等）
    for rnd in AUX:
        base_name = os.path.basename(rnd["path"])
        aux_base = os.path.join(ROOT, "_baseline", base_name)
        work_path = os.path.join(ROOT, rnd["path"])
        if os.path.exists(aux_base):
            with open(aux_base, "r", encoding="utf-8") as fp:
                text = fp.read()
        else:
            with open(work_path, "r", encoding="utf-8") as fp:
                text = fp.read()
            with open(aux_base, "w", encoding="utf-8") as fp:
                fp.write(text)
        for i, (old, new) in enumerate(rnd["patches"]):
            cnt = text.count(old)
            if cnt != 1:
                raise RuntimeError("Aux round %d patch %d: expected 1 match, got %d\n---\n%s"
                                   % (rnd["no"], i + 1, cnt, old[:300]))
            text = text.replace(old, new, 1)
        with open(work_path, "w", encoding="utf-8") as fp:
            fp.write(text)
        snap_path = os.path.join(SNAP, "round_%02d_%s" % (rnd["no"], base_name))
        with open(snap_path, "w", encoding="utf-8") as fp:
            fp.write(text)
        if work_path.endswith(".py"):
            py_compile.compile(work_path, doraise=True)
        if verbose:
            print("R%02d OK  [%s]  %s" % (rnd["no"], rnd["dim"], rnd["goal"][:46]))
    print("APPLIED %d rounds (%d main + %d aux) -> %s (%d chars)"
          % (len(ROUNDS) + len(AUX), len(ROUNDS), len(AUX), OUT, len(src)))


if __name__ == "__main__":
    try:
        apply_all()
    except Exception as exc:
        print("PATCH FAILED:", exc)
        sys.exit(1)
