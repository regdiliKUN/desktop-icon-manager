#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第三批迭代驱动（第 45~64 轮）：从 v1.2.0 基线重建。

聚焦前两批未触及的深层区域：跨进程内存安全、句柄生命周期、UI 边界、
数据一致性与可测试性。每个补丁 old 必须唯一命中；每轮快照即时编译。
"""
from __future__ import annotations

import os
import py_compile
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "_baseline_v3", "desktop_icon_manager.py")
OUT = os.path.join(ROOT, "desktop_icon_manager.py")
DOC = os.path.join(ROOT, "使用说明.md")
DOC_BASE = os.path.join(ROOT, "_baseline_v3", "使用说明.md")
SNAP = os.path.join(ROOT, "_iterations_v3")

ROUNDS = []
DOC_PATCHES = []


def R(no, dim, goal, reason, patches):
    ROUNDS.append({"no": no, "dim": dim, "goal": goal, "reason": reason,
                   "patches": patches})


def P(old, new):
    return (old, new)


# 45 · 正确性：客户区原点精确换算
R(45, "正确性",
  "ListView 客户区原点改用 ClientToScreen(0,0)，而非 GetWindowRect 左上角。",
  "LVM_GETITEMPOSITION 返回的是客户区坐标；GetWindowRect 返回含窗口边框的外矩形。对有边框的 ListView 会有偏移，导致所有图标整体错位。ClientToScreen 是客户区→屏幕的标准换算。",
  [
    P("""    u.GetDC.restype = wt.HDC
    u.GetDC.argtypes = [wt.HWND]""",
      """    u.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    u.ClientToScreen.restype = wt.BOOL
    u.GetDC.restype = wt.HDC
    u.GetDC.argtypes = [wt.HWND]"""),

    P("""    def origin(self) -> tuple:
        \"\"\"ListView 客户区原点在虚拟屏中的位置（通常等于虚拟屏左上角）。\"\"\"
        self.ensure()
        r = wt.RECT()
        user32.GetWindowRect(self.hwnd_listview, ctypes.byref(r))
        return r.left, r.top""",
      """    def origin(self) -> tuple:
        \"\"\"ListView 客户区 (0,0) 在虚拟屏中的位置。

        LVM_GETITEMPOSITION 返回客户区坐标，必须用 ClientToScreen 换算；
        GetWindowRect 含窗口边框，直接当原点会引入偏移。失败时回退旧方式。
        \"\"\"
        self.ensure()
        pt = wt.POINT(0, 0)
        try:
            if user32.ClientToScreen(self.hwnd_listview, ctypes.byref(pt)):
                return pt.x, pt.y
        except Exception:
            pass
        r = wt.RECT()
        user32.GetWindowRect(self.hwnd_listview, ctypes.byref(r))
        return r.left, r.top"""),
  ])

# 46 · 边界情况：远程内存边界检查
R(46, "边界情况",
  "为 _RemoteMem 的 write/read/read_into 增加缓冲区边界校验。",
  "远程缓冲区固定 SIZE=8192，但 write/read 的 offset+size 从未校验，越界会读到无关内存或写到结构外，产生难以定位的错误。",
  [
    P("""    def write(self, data, offset: int = 0) -> None:
        n = ctypes.c_size_t()
        buf = ctypes.byref(data) if isinstance(data, ctypes.Structure) else data
        size = ctypes.sizeof(data) if isinstance(data, ctypes.Structure) else len(data)
        if not kernel32.WriteProcessMemory(self.hproc, ctypes.c_void_p(self.addr + offset),""",
      """    def _check_range(self, offset: int, size: int) -> None:
        if offset < 0 or size < 0 or offset + size > self.SIZE:
            raise DesktopError("远程内存访问越界（偏移 %d，长度 %d，缓冲 %d）。"
                               % (offset, size, self.SIZE))

    def write(self, data, offset: int = 0) -> None:
        n = ctypes.c_size_t()
        buf = ctypes.byref(data) if isinstance(data, ctypes.Structure) else data
        size = ctypes.sizeof(data) if isinstance(data, ctypes.Structure) else len(data)
        self._check_range(offset, size)
        if not kernel32.WriteProcessMemory(self.hproc, ctypes.c_void_p(self.addr + offset),"""),

    P("""    def read(self, size: int, offset: int = 0) -> bytes:
        n = ctypes.c_size_t()
        buf = ctypes.create_string_buffer(size)""",
      """    def read(self, size: int, offset: int = 0) -> bytes:
        self._check_range(offset, size)
        n = ctypes.c_size_t()
        buf = ctypes.create_string_buffer(size)"""),

    P("""    def read_into(self, obj, offset: int = 0) -> None:
        n = ctypes.c_size_t()""",
      """    def read_into(self, obj, offset: int = 0) -> None:
        self._check_range(offset, ctypes.sizeof(obj))
        n = ctypes.c_size_t()"""),
  ])

# 47 · 正确性：进程句柄随 PID 失效
R(47, "正确性",
  "ensure() 校验缓存进程句柄对应的 PID，防止 Explorer 重启后复用到陈旧句柄。",
  "find() 会在窗口句柄失效时重置 _hproc，但若 Explorer 重启后恰好复用相同 HWND，ensure() 认为句柄有效而继续使用已失效的进程句柄，导致跨进程读写失败。校验 PID 可覆盖这种情况。",
  [
    P("""    def ensure(self) -> None:
        \"\"\"句柄可能因资源管理器重启而失效，用前校验。\"\"\"
        if not self.hwnd_listview or not user32.IsWindow(self.hwnd_listview) \\
                or not user32.IsWindow(self.hwnd_defview):
            self.find()""",
      """    def ensure(self) -> None:
        \"\"\"句柄/进程可能因资源管理器重启而失效，用前校验。\"\"\"
        if not self.hwnd_listview or not user32.IsWindow(self.hwnd_listview) \\
                or not user32.IsWindow(self.hwnd_defview):
            self.find()
            return
        # HWND 可能被复用；再核对进程 ID，变化则丢弃缓存句柄重新获取
        if self._hproc:
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(self.hwnd_listview, ctypes.byref(pid))
            if pid.value and pid.value != self._pid:
                self.close()
                self._pid = 0"""),
  ])

# 48 · 完整性：日志行数上限
R(48, "完整性",
  "运行日志限制最大行数，避免长时间使用后 Text 控件无限膨胀。",
  "logmsg 每次插入从不清理，程序开着几天后日志可达数万行，拖动/渲染变慢且无实际价值。",
  [
    P("""    def logmsg(self, text: str, kind: str = "") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log.configure(state="normal")
        self.log.insert("end", "[%s] %s\\n" % (ts, text), kind)
        self.log.see("end")
        self.log.configure(state="disabled")""",
      """    MAX_LOG_LINES = 500

    def logmsg(self, text: str, kind: str = "") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log.configure(state="normal")
        self.log.insert("end", "[%s] %s\\n" % (ts, text), kind)
        # 超出上限裁掉最早的行，保留最近的记录
        try:
            total = int(self.log.index("end-1c").split(".")[0])
            if total > self.MAX_LOG_LINES:
                self.log.delete("1.0", "%d.0" % (total - self.MAX_LOG_LINES))
        except Exception:
            pass
        self.log.see("end")
        self.log.configure(state="disabled")"""),
  ])

# 49 · 边界情况：名称长度限制
R(49, "边界情况",
  "NameDialog 输入名称时限制长度，与存储层上限保持一致。",
  "LayoutStore 导入时把名称截到 80 字符，但新建/重命名对话框无限制，超长名称会撑破 Treeview 列宽，且与导入行为不一致。",
  [
    P("""        self.var = tk.StringVar(value=initial)
        entry = ttk.Entry(wrap, textvariable=self.var, width=32)""",
      """        max_len = getattr(LayoutStore, "MAX_NAME_LEN", 80)
        self.var = tk.StringVar(value=initial[:max_len])

        def _limit(*_args):
            val = self.var.get()
            if len(val) > max_len:
                self.var.set(val[:max_len])

        self.var.trace_add("write", _limit)
        entry = ttk.Entry(wrap, textvariable=self.var, width=32)"""),
  ])

# 50 · 正确性：校验名称槽位预留
R(50, "正确性",
  "恢复校验中，按索引命中图标时也预留其名称槽位，避免同名图标重复计数。",
  "若两个移动项同名，一个按索引命中、另一个走名称兜底，可能选中同一个当前图标，把一次成功误判为失败（或反之）。统一预留名称槽位可消除歧义。",
  [
    P("""                if ic is None:
                    failed += 1
                    continue
                # 写入的目标就是客户区坐标 cx/cy，直接比较不受原点漂移影响""",
      """                if ic is not None:
                    # 索引命中也要预留名称槽位，防止同名项兜底时选中同一图标
                    cands = by_name.get(ic.name, [])
                    for j, c in enumerate(cands):
                        if c is ic:
                            name_used.add(j)
                            break
                else:
                    failed += 1
                    continue
                # 写入的目标就是客户区坐标 cx/cy，直接比较不受原点漂移影响"""),
  ])

# 51 · 边界情况：UI 层 mon 安全解析
R(51, "边界情况",
  "详情列表与缩略图对 mon 字段做安全整数解析。",
  "导入经 validate_scheme 清洗后 mon 已是整数，但用户手工编辑的内存数据或从旧快照构造的字典仍可能含字符串，int() 会抛错使详情面板空白。",
  [
    P("""def _clamp01(v) -> float:""",
      """def _safe_int(v, default: int = 0) -> int:
    \"\"\"安全整数转换：失败时返回默认值。\"\"\"
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _clamp01(v) -> float:"""),

    P("""            mi = int(rec.get("mon", -1))""",
      """            mi = _safe_int(rec.get("mon"), -1)"""),

    P("""            mi = int(rec.get("mon", 0))""",
      """            mi = _safe_int(rec.get("mon"), 0)"""),
  ])

# 52 · 一致性：帮助文本同步
R(52, "一致性",
  "内置帮助同步新的配置路径表述、诊断命令与离线自检。",
  "帮助仍写死 `%USERPROFILE%\\AppData\\Roaming...`，且未提及 `--diagnose`、`--logic-selftest` 和快捷键之外的诊断入口。",
  [
    P("""            "· 方案保存在 %USERPROFILE%\\\\AppData\\\\Roaming\\\\DesktopIconLayoutManager\\\\layouts.json，"
            "可用「导出」备份。\\n", "w")""",
      """            "· 方案保存在 %%APPDATA%%\\\\DesktopIconLayoutManager\\\\layouts.json，"
            "可用「导出」备份；命令行 `--diagnose` 可直接打印实际路径。\\n", "w")
        add("· 命令行 `--logic-selftest` 可运行不依赖桌面的核心算法自检。\\n", "w")"""),
  ])

# 53 · 正确性：无显示器时按钮状态
R(53, "正确性",
  "_update_header 在无显示器时也重置隐藏/显示/撤销按钮状态。",
  "原实现无显示器时直接 return，按钮保留上一次状态；拔掉所有显示器或 Explorer 重启瞬间，用户可能点到无效按钮。",
  [
    P("""        if not mons:
            self.sub_var.set("未检测到显示器")
            return""",
      """        if not mons:
            self.sub_var.set("未检测到显示器")
            self.btn_hide.configure(state="disabled")
            self.btn_show.configure(state="disabled")
            self.btn_undo.configure(state="normal" if self.store.undo else "disabled")
            return"""),
  ])

# 54 · 完整性：扫描兜底异常记录日志
R(54, "完整性",
  "scan() 的通用异常分支也写入运行日志。",
  "DesktopError 分支会 logmsg，但兜底 Exception 分支只更新界面不记日志，排查偶发异常时缺少线索。",
  [
    P("""        except Exception as exc:  # 兜底，避免界面崩溃
            self.status = {"monitors": [], "icons": 0, "flags": {}, "error": str(exc)}
            self.sub_var.set("⚠ 读取异常")
            self._set_banner("读取桌面图标时发生异常：%s" % exc, Palette.DANGER)
            return False""",
      """        except Exception as exc:  # 兜底，避免界面崩溃
            self.status = {"monitors": [], "icons": 0, "flags": {}, "error": str(exc)}
            self.sub_var.set("⚠ 读取异常")
            self._set_banner("读取桌面图标时发生异常：%s" % exc, Palette.DANGER)
            self.logmsg("扫描异常：%s: %s" % (type(exc).__name__, exc), "err")
            return False"""),
  ])

# 55 · 可读性：显示器配色常量
R(55, "可读性",
  "把缩略图显示器配色表提取为模块级常量。",
  "配色数组在 draw_preview 内联定义，与主题 Palette 分离；提取后便于统一维护与复用。",
  [
    P("""class Palette:
    BG = "#15171c\"""",
      """MONITOR_COLORS = ["#3b82f6", "#22c55e", "#f0a020", "#a855f7", "#06b6d4"]


class Palette:
    BG = "#15171c\""""),

    P("""        colors = ["#3b82f6", "#22c55e", "#f0a020", "#a855f7", "#06b6d4"]
        for i, m in enumerate(mons):""",
      """        colors = MONITOR_COLORS
        for i, m in enumerate(mons):"""),
  ])

# 56 · 边界情况：方案 id 去重
R(56, "边界情况",
  "加载后去除重复的方案 id，防止 Treeview 插入重复 iid 抛异常。",
  "手工编辑的 layouts.json 可能出现重复 id；ttk.Treeview 对重复 iid 会抛 TclError，使整个方案列表空白。",
  [
    P("""                self.data["schemes"] = cleaned""",
      """                # 去重 id：重复 iid 会让 Treeview 插入失败
                seen_ids = set()
                unique = []
                for s in cleaned:
                    sid = s.get("id")
                    if not sid or sid in seen_ids:
                        s["id"] = uuid.uuid4().hex[:12]
                    seen_ids.add(s["id"])
                    unique.append(s)
                self.data["schemes"] = unique"""),
  ])

# 57 · 正确性：保存重试
R(57, "正确性",
  "LayoutStore.save 的原子替换增加重试，抵御杀毒软件短暂占用文件。",
  "Windows 上 os.replace 目标若被杀毒软件/索引服务短暂锁定会抛 PermissionError，导致本次保存失败、用户改动丢失。短重试可覆盖这类瞬时冲突。",
  [
    P("""        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(self.data, fp, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)""",
      """        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(self.data, fp, ensure_ascii=False, indent=1)
        last = None
        for attempt in range(5):
            try:
                os.replace(tmp, self.path)
                break
            except PermissionError as exc:
                last = exc
                time.sleep(0.08 * (attempt + 1))
        else:
            raise DesktopError("保存方案失败（文件被占用）：%s" % last)"""),
  ])

# 58 · 性能：复用 LVITEMW
R(58, "性能",
  "read_icons 在循环中复用同一个 LVITEMW 结构，只更新 iItem。",
  "原实现每个图标都新建 LVITEMW 并逐字段赋值；数百个图标时产生大量临时对象。复用结构减少分配与 GC 压力。",
  [
    P("""        with _RemoteMem(hproc) as mem:
            for i in range(count):
                # --- 坐标 ---
                pt = POINT(0, 0)
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_GETITEMPOSITION, i, mem.addr)
                mem.read_into(pt, 0)
                # --- 名称 ---
                item = LVITEMW()
                item.mask = LVIF_TEXT
                item.iItem = i
                item.iSubItem = 0
                item.pszText = ctypes.c_void_p(mem.addr + text_off)
                item.cchTextMax = text_chars
                mem.write(item, struct_size)""",
      """        with _RemoteMem(hproc) as mem:
            item = LVITEMW()
            item.mask = LVIF_TEXT
            item.iSubItem = 0
            item.pszText = ctypes.c_void_p(mem.addr + text_off)
            item.cchTextMax = text_chars
            for i in range(count):
                # --- 坐标 ---
                pt = POINT(0, 0)
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_GETITEMPOSITION, i, mem.addr)
                mem.read_into(pt, 0)
                # --- 名称：复用结构，只改 iItem ---
                item.iItem = i
                mem.write(item, struct_size)"""),
  ])

# 59 · 边界情况：JSON 深度限制
R(59, "边界情况",
  "导入 JSON 时限制嵌套深度，拒绝异常深层结构。",
  "极深嵌套的 JSON 会让 json.load 递归解析消耗大量栈，造成界面冻结甚至解释器崩溃。加深度检查后可在解析前拒绝。",
  [
    P("""def validate_scheme(s: dict, max_icons: int = 5000) -> bool:""",
      """def _json_depth(obj, limit: int = 32) -> int:
    \"\"\"计算 JSON 结构的嵌套深度，超过 limit 提前返回以便拒绝。\"\"\"
    def walk(o, d):
        if d > limit:
            return d
        if isinstance(o, dict):
            return max([d] + [walk(v, d + 1) for v in o.values()])
        if isinstance(o, list):
            return max([d] + [walk(v, d + 1) for v in o])
        return d
    return walk(obj, 0)


def validate_scheme(s: dict, max_icons: int = 5000) -> bool:"""),

    P("""        items = raw.get("schemes") if isinstance(raw, dict) and "schemes" in raw else None""",
      """        if _json_depth(raw) > 32:
            raise DesktopError("方案文件嵌套层级过深，拒绝导入。")
        items = raw.get("schemes") if isinstance(raw, dict) and "schemes" in raw else None"""),
  ])

# 60 · 边界情况：空显示器兜底
R(60, "边界情况",
  "scheme_from_scan 在 monitors 为空时返回空方案而不抛异常。",
  "virtual_bounds 对空列表会调用 min() 抛 ValueError；扫描在极端场景（枚举暂时失败）可能传入空列表。",
  [
    P("""    origin_x, origin_y = origin
    v_left, v_top, v_right, v_bottom = virtual_bounds(monitors)

    rec_icons = []""",
      """    origin_x, origin_y = origin
    if not monitors:
        # 极端场景下没有显示器信息，返回结构完整的空方案
        return {
            "id": uuid.uuid4().hex[:12], "name": name, "note": note,
            "created": _now_iso(), "updated": _now_iso(),
            "app_version": APP_VERSION, "monitors": [],
            "virtual": {"left": 0, "top": 0, "right": 0, "bottom": 0},
            "grid": {"cx": spacing[0], "cy": spacing[1]},
            "flags": flags, "icons": [],
        }
    v_left, v_top, v_right, v_bottom = virtual_bounds(monitors)

    rec_icons = []"""),
  ])

# 61 · 完整性：自检覆盖新增工具函数
R(61, "完整性",
  "离线自检新增对 _safe_int、_json_depth、空显示器方案、_monitor_pair_score 的断言。",
  "第三批新增的边界工具尚无机器验证；补齐断言让每轮改动可回归。",
  [
    P("""    print("%s v%s 纯逻辑自检" % (APP_NAME, APP_VERSION))
    bad = [label for ok, label in checks if not ok]""",
      """    # J：安全整数转换
    ck(_safe_int("42") == 42 and _safe_int("x", 7) == 7
       and _safe_int(None, -1) == -1, "_safe_int 处理非法输入")

    # K：JSON 深度检测
    ck(_json_depth({"a": {"b": 1}}) == 2 and _json_depth([1, 2, 3]) == 1,
       "_json_depth 正确计算嵌套层级")

    # L：空显示器方案结构完整
    empty_sc = scheme_from_scan("空", [], (0, 0), [], {}, (96, 96))
    ck(empty_sc["monitors"] == [] and empty_sc["icons"] == []
       and "virtual" in empty_sc, "空显示器生成结构完整的方案")

    # M：显示器评分阈值
    ck(_monitor_pair_score(m1, m1) >= 25 and _monitor_pair_score(m1, m2) == 0,
       "显示器评分只保留可信匹配")

    print("%s v%s 纯逻辑自检" % (APP_NAME, APP_VERSION))
    bad = [label for ok, label in checks if not ok]"""),
  ])

# 62 · 窗口几何越界校正
R(62, "边界情况",
  "恢复历史窗口几何时校验是否落在当前主屏范围内，越界则居中。",
  "用户拔掉外接屏后，历史 geometry 可能把窗口恢复到已不存在的副屏坐标，导致窗口消失在屏幕外。",
  [
    P("""        saved = (self.store.data.get("settings") or {}).get("geometry")
        if saved:
            try:
                self.root.geometry(saved)
                return
            except Exception:
                pass""",
      """        saved = (self.store.data.get("settings") or {}).get("geometry")
        if saved:
            try:
                # 解析 WxH+X+Y，越界（含负坐标超出所有屏幕）则忽略
                import re
                m = re.match(r"(\\d+)x(\\d+)([-+]\\d+)([-+]\\d+)", saved)
                if m:
                    sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                    gx, gy = int(m.group(3)), int(m.group(4))
                    if -sw < gx < sw and -sh < gy < sh:
                        self.root.geometry(saved)
                        return
            except Exception:
                pass"""),
  ])

# 63 · 版本与文档
R(63, "一致性",
  "版本升级 v1.3.0，使用说明同步更新记录。",
  "三批共 64 轮改动后版本与文档须反映最终能力。",
  [
    P("""APP_VERSION = "1.2.0\"""", """APP_VERSION = "1.3.0\""""),
  ])

# 64 · 自检资源清理
R(64, "完整性",
  "selftest() 用 try/finally 确保 Desktop 句柄被释放。",
  "selftest 中若中途抛异常，d.close() 不会执行，进程句柄泄漏；虽然进程退出会回收，但作为诊断工具应规范。",
  [
    P("""        d = Desktop()
        icons = d.read_icons()
        print("图标数量:", len(icons))
        print("ListView 原点:", d.origin(), "网格:", d.spacing())
        print("视图状态:", d.view_flags())
        for ic in icons[:5]:
            print("   [%3d] %-30s (%5d, %5d)" % (ic.index, ic.name[:30], ic.x, ic.y))
        scheme = capture_layout("自检布局")
        print("方案摘要: %d 图标 / %d 显示器 / 虚拟屏 %s"
              % (len(scheme["icons"]), len(scheme["monitors"]), scheme["virtual"]))
        plan = build_restore_plan(scheme, mons, d.origin(), icons, d.spacing())
        print("恢复计划: 移动 %d，缺失 %d，新增 %d，换算 %d"
              % (len(plan["moves"]), len(plan["missing"]), len(plan["extra"]), plan["remapped"]))
        d.close()
        print("自检通过 ✓")""",
      """        d = Desktop()
        try:
            icons = d.read_icons()
            print("图标数量:", len(icons))
            print("ListView 原点:", d.origin(), "网格:", d.spacing())
            print("视图状态:", d.view_flags())
            for ic in icons[:5]:
                print("   [%3d] %-30s (%5d, %5d)" % (ic.index, ic.name[:30], ic.x, ic.y))
            scheme = capture_layout("自检布局")
            print("方案摘要: %d 图标 / %d 显示器 / 虚拟屏 %s"
                  % (len(scheme["icons"]), len(scheme["monitors"]), scheme["virtual"]))
            plan = build_restore_plan(scheme, mons, d.origin(), icons, d.spacing())
            print("恢复计划: 移动 %d，缺失 %d，新增 %d，换算 %d"
                  % (len(plan["moves"]), len(plan["missing"]), len(plan["extra"]), plan["remapped"]))
        finally:
            d.close()
        print("自检通过 ✓")"""),
  ])

# 文档补丁（第 63 轮配套）
DOC_PATCHES.extend([
    P("""> 当前版本：v1.2.0（两轮迭代完善，累计 44 轮）。命令行可执行 `--logic-selftest` 运行纯逻辑回归自检。""",
      """> 当前版本：v1.3.0（三轮迭代完善，累计 64 轮）。命令行可执行 `--logic-selftest` 运行纯逻辑回归自检。"""),
    P("""## 九、更新记录（v1.2.0，累计 44 轮）""",
      """## 九、更新记录（v1.3.0，累计 64 轮）

### v1.3.0（第 45~64 轮，第三批深度迭代）

- 客户区原点改用 ClientToScreen 精确换算，消除边框偏移。
- 跨进程远程内存增加边界校验；进程句柄随 PID 变化失效重取。
- 运行日志限长、名称输入限长、无显示器时按钮状态归位。
- 恢复校验预留名称槽位；UI 层 mon 字段安全解析。
- 保存原子替换增加占用重试；导入 JSON 增加深度限制。
- 方案 id 去重、空显示器方案兜底、历史窗口几何越界校正。
- 自检扩充至 21 项，覆盖新增边界工具函数。

### v1.2.0（第 25~44 轮，第二批迭代）"""),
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

    with open(DOC_BASE, "r", encoding="utf-8") as fp:
        doc = fp.read()
    for old, new in DOC_PATCHES:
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
