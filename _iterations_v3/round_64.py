#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
桌面图标布局管理器 (Desktop Icon Layout Manager)
================================================

功能
----
1. 记录布局：扫描所有显示器上的桌面图标名称与坐标，支持多显示器、混合缩放比例。
2. 多方案备份：以命名方案保存多份布局，可查看 / 切换 / 删除 / 导入 / 导出。
3. 一键恢复：把图标一次性还原到方案记录的位置（自动适配分辨率 / 缩放 / 显示器排列变化）。
4. 一键释放：隐藏桌面全部图标，随时恢复显示。
5. 安全：破坏性操作前二次确认；每次恢复前自动备份当前布局，可一键撤销。
6. 健壮：检测"自动排列图标 / 对齐到网格"、权限不足、资源管理器重启等场景并给出可读提示。

实现原理
--------
桌面图标由 Explorer 进程中的 SysListView32 控件承载：
  记录 —— LVM_GETITEMCOUNT / LVM_GETITEMTEXTW / LVM_GETITEMPOSITION（跨进程内存读写）
  恢复 —— LVM_SETITEMPOSITION32
  隐藏 —— SHELLDLL_DefView 的 WM_COMMAND(0x7402) 切换"显示桌面图标"，并校验注册表 HideIcons

依赖：仅 Python 标准库（ctypes + tkinter），无需第三方包。
运行：python desktop_icon_manager.py
自检：python desktop_icon_manager.py --selftest
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import functools
import json
import os
import sys
import time
import uuid
import winreg
from dataclasses import dataclass
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
except ImportError:  # pragma: no cover - 精简版 Python 可能不带 tkinter
    tk = None
    ttk = messagebox = filedialog = None

APP_NAME = "桌面图标布局管理器"
APP_VERSION = "1.3.0"

IS_WINDOWS = sys.platform == "win32"

# 窗口图标（64×64 PNG，内嵌以便单文件分发）
APP_ICON_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAFKklEQVR42u3bS0xUVxgHcDBu3LAwjQtN3NUqtfT9fr+tbRGtWmsp2lCKCoXYkUcBOW1pRbBAKaKUp8ijxUbT9GEICGpTbNOdbqx15cLVDMyLe+8Mwnz9HxMTMsdh7jnTS+EOJ/nt+L5833+U3HuZm5CwcBaO1NnRHVwOqZADRcD+Z8WQC2mw0pKlM7qCSeCAS0Bz3GUogaUxL/7e8SCXCU6gecYNeZCotHx6Z3AJnASa5/ohSWr5d48FlsAFIJu4COZC2N4e4E4C2cwgLIoawDttgUwgm3LMuPy21kASOIFsyg/LIgbwdovhALK5iogBbG02LgHZ3DUQl9/yrbEcKE4kCwFsbjJSgeJEhhDAW0f1HKA4USoEsKlRL9p0RCcVu7oMajoXpL6/JiJqPh+k3B5jVnvNgAkBbDysMyBZDUNBmpgMkZkzORWi1t+Cs9IrCjGAtAadAcnI7jRMDzx98Pxew9JeJogBbPhGY0AyjgwHSeV0jgQt7WWCGEBqvcaAZPT+OaE0NK+zspcJYgBvfq0xIBm9fygOjTore5kgBvBGncaAZPQoDs3rrOxlghjA67XjDEhGzwW1/7e8zspeJogBrK8ZZ0AyuhWH5nVW9jJBDOC1Q+MMSEb3iOLQqLOylwliAOuqxxmQjK7f1YbmdVb2MkEM4NUqPwOScXggoDR0+/mApb1MEAN45aCfAcl4v3n85tWYzAmFQpRzTLO0lwliAC9X+hmQrEZ8cmYH5wN34BObjV5RiAG8dMDPgFRktWjUMhygTtycRNJ2NkC727VZ7TUDMYAXv/QxoDghBvDCFz4GFCfEAJ6v8DGgOCEG8NxnPgYUJ8QAnv3Uy4BUbKv3Uc0vOnWcC0RU96tO6Q3+qL3SvvKRo0cndsqIqKAXj7VqfaQ6L99VCOAZ5mVAsip/1Cl4w/xjrPrTRsRe+cc1Gvx7is5eDUU1dGWKCr7TSWVmvqsQwNPlXgYkY2udz/Ty00PY0egXeqVW+0wvPz2EzbV+kp2b7yoE8NR+DwOScegnXeny9eiAIfTa26VLLX/LJ30Gyc7NdxUCeLLMw4BktA0ZSgHwuvBe+38wlALgdbJz812FAJ4o9TAgGa2KAfC68F5ligHwOtm5+a5CAI+XeBiQjNYzigGgLrxX2QnFAE4YJDs331UI4LFiNwOS0TKoFgCvC+9V2qf2O4DXyc7NdxUCeLTIzYBkxBJAeK9YApCdm+8qBPBIoZsByWgeUAuA14X3KvleLQBeJzs331UI4OECNwOSEUsA4b1iCUB2br6rEMBD+8YYkIyqU5pSAI2ndaFXXoemFEBhj06yc/NdhQAedIwxIBkbD3roxqT8Y6z0Oq/Qa93nHjpzRe5KcPifKdpQ6SXZufmuQgAPfDzGgGRV41+BzGMs/ulH6pXXMX7z8tbs8oXdGqnMzHcVArh/71gxkIotVR6q/1mjpn49ogbcLW6v8Ubttb7CQw7cFBXjji+SfV34+94BL6nOC2IA9+WP5gLFiTIhgHvzRtOA4sROIYCUj0ZXAsWJlNt+UfKe3NHLQDZ3HQHc/h2CtTmuEiCbq474Vdm1e1xL797jcgPZlI4dV8z4jfHk3a48IJsqj/q+AH4occ0uVz+QzYxgt8Wm3hpZk+1KWp3tvAhkE1ex0x1S7w2t/tCZdFeWcxBonhvBLnLL3zooXrQqy+lY9YHTDzTP6FCOHRYnxHrQaNmdmc4KuAY0x12Hasy84j9/gxSNuWTIgFJgc0QZ7IQUSExYOAvH9PkXPoSLERMwcMcAAAAASUVORK5CYII="
)


# =============================================================================
# 1. 异常
# =============================================================================
class DesktopError(Exception):
    """面向用户的错误：message 可直接展示在界面上。"""


def safe_action(fn):
    """UI 回调的统一异常边界：记录日志并提示，避免异常被 Tk 静默吞掉。"""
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
    return wrapper


# =============================================================================
# 2. Win32 常量与函数原型
# =============================================================================
if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
    except OSError:  # pragma: no cover - Win7 无 shcore
        shcore = None
else:  # pragma: no cover - 仅用于非 Windows 下的语法检查
    user32 = kernel32 = shcore = None


# --- 进程访问权限 ---
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400

MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

# --- ListView 消息 ---
LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_SETITEMPOSITION = LVM_FIRST + 15
LVM_GETITEMPOSITION = LVM_FIRST + 16
LVM_SETITEMPOSITION32 = LVM_FIRST + 49
LVM_GETITEMSPACING = LVM_FIRST + 51
LVM_SETEXTENDEDLISTVIEWSTYLE = LVM_FIRST + 54
LVM_GETEXTENDEDLISTVIEWSTYLE = LVM_FIRST + 55
LVM_REDRAWITEMS = LVM_FIRST + 21
LVM_GETITEMTEXTW = LVM_FIRST + 115

LVIF_TEXT = 0x0001
LVS_AUTOARRANGE = 0x0100
LVS_EX_SNAPTOGRID = 0x00080000

# --- 窗口 ---
WM_COMMAND = 0x0111
GWL_STYLE = -16
SW_HIDE = 0
SW_SHOW = 5
RDW_INVALIDATE = 0x0001
RDW_ERASE = 0x0004
RDW_ALLCHILDREN = 0x0080
RDW_UPDATENOW = 0x0100
RDW_FRAME = 0x0400

# 资源管理器 DefView 上"显示桌面图标"的菜单命令 ID
CMD_TOGGLE_DESKTOP_ICONS = 0x7402

# --- 注册表 ---
REG_ADVANCED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
REG_BAGS_DESKTOP = r"Software\Microsoft\Windows\Shell\Bags\1\Desktop"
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
VERIFY_SNAP_MIN_PX = 8


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class LVITEMW(ctypes.Structure):
    _fields_ = [
        ("mask", wt.UINT), ("iItem", ctypes.c_int), ("iSubItem", ctypes.c_int),
        ("state", wt.UINT), ("stateMask", wt.UINT),
        ("pszText", ctypes.c_void_p), ("cchTextMax", ctypes.c_int),
        ("iImage", ctypes.c_int), ("lParam", wt.LPARAM),
        ("iIndent", ctypes.c_int), ("iGroupId", ctypes.c_int),
        ("cColumns", wt.UINT), ("puColumns", ctypes.c_void_p),
        ("piColFmt", ctypes.c_void_p), ("iGroup", ctypes.c_int),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
        ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD), ("DeviceName", wt.WCHAR * 32),
        ("DeviceString", wt.WCHAR * 128), ("StateFlags", wt.DWORD),
        ("DeviceID", wt.WCHAR * 128), ("DeviceKey", wt.WCHAR * 128),
    ]


def _bind_prototypes() -> None:
    if not IS_WINDOWS:
        return
    u, k = user32, kernel32
    u.FindWindowW.restype = wt.HWND
    u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
    u.FindWindowExW.restype = wt.HWND
    u.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
    u.SendMessageW.restype = ctypes.c_ssize_t
    u.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    u.PostMessageW.restype = wt.BOOL
    u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    u.IsWindow.argtypes = [wt.HWND]
    u.IsWindowVisible.argtypes = [wt.HWND]
    u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    u.RedrawWindow.argtypes = [wt.HWND, ctypes.c_void_p, wt.HWND, wt.UINT]
    u.InvalidateRect.argtypes = [wt.HWND, ctypes.c_void_p, wt.BOOL]
    u.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
    u.GetSystemMetrics.argtypes = [ctypes.c_int]
    u.SetProcessDpiAwarenessContext.restype = wt.BOOL
    u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    u.GetDpiForSystem.restype = wt.UINT
    u.EnumDisplayMonitors.argtypes = [wt.HDC, ctypes.c_void_p, ctypes.c_void_p, wt.LPARAM]
    u.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.c_void_p]
    u.MonitorFromPoint.restype = wt.HMONITOR
    u.EnumDisplayDevicesW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    # Win64 句柄/布尔返回值必须使用正确原型：默认 c_int 会截断 64 位 HWND/HDC
    u.IsWindow.restype = wt.BOOL
    u.IsWindowVisible.restype = wt.BOOL
    u.ShowWindow.restype = wt.BOOL
    u.RedrawWindow.restype = wt.BOOL
    u.InvalidateRect.restype = wt.BOOL
    u.EnumWindows.restype = wt.BOOL
    u.GetMonitorInfoW.restype = wt.BOOL
    u.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    u.ClientToScreen.restype = wt.BOOL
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
    # 32/64 位兼容的 GetWindowLongPtr
    global _get_style, _set_style
    if hasattr(u, "GetWindowLongPtrW"):
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
        _get_style = lambda h: u.GetWindowLongPtrW(h, GWL_STYLE)
        _set_style = lambda h, v: u.SetWindowLongPtrW(h, GWL_STYLE, v)
    else:  # pragma: no cover
        u.GetWindowLongW.restype = ctypes.c_long
        u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
        u.SetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
        _get_style = lambda h: u.GetWindowLongW(h, GWL_STYLE)
        _set_style = lambda h, v: u.SetWindowLongW(h, GWL_STYLE, v)

    k.OpenProcess.restype = wt.HANDLE
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.VirtualAllocEx.restype = ctypes.c_void_p
    k.VirtualAllocEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD, wt.DWORD]
    k.VirtualFreeEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD]
    k.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                     ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    k.CloseHandle.argtypes = [wt.HANDLE]


_get_style = None
_set_style = None
gdi32 = None
_bind_prototypes()


# =============================================================================
# 3. DPI / 显示器
# =============================================================================
_DPI_MODE = None


def enable_dpi_awareness() -> str:
    """开启 DPI 感知，保证取到的坐标是真实物理像素。可重复调用。"""
    global _DPI_MODE
    if _DPI_MODE is not None:
        return _DPI_MODE
    if not IS_WINDOWS:
        _DPI_MODE = "none"
        return _DPI_MODE
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            _DPI_MODE = "per-monitor-v2"
            return _DPI_MODE
    except Exception:
        pass
    try:
        if shcore and shcore.SetProcessDpiAwareness(2) == 0:  # PROCESS_PER_MONITOR_DPI_AWARE
            _DPI_MODE = "per-monitor"
            return _DPI_MODE
    except Exception:
        pass
    try:
        if user32.SetProcessDPIAware():
            _DPI_MODE = "system"
            return _DPI_MODE
    except Exception:
        pass
    # 已经由清单/宿主设定过（重复设置会返回失败），此时沿用系统当前模式
    _DPI_MODE = "already-set"
    return _DPI_MODE


def system_dpi() -> int:
    """主屏 DPI（96 = 100%）。"""
    if not IS_WINDOWS:
        return 96
    try:
        dpi = user32.GetDpiForSystem()
        if dpi:
            return int(dpi)
    except Exception:
        pass
    try:
        hdc = user32.GetDC(None)
        dpi = gdi32.GetDeviceCaps(hdc, 88) if gdi32 else 0  # LOGPIXELSX
        user32.ReleaseDC(None, hdc)
        return int(dpi) or 96
    except Exception:
        return 96


@dataclass
class Monitor:
    device: str = ""          # \\.\DISPLAY1
    device_id: str = ""       # MONITOR\BNQ8039\{...}\0006（显示器硬件标识，跨重启稳定）
    name: str = ""            # 显示器友好名
    primary: bool = False
    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0
    dpi: int = 96

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def scale(self) -> float:
        return self.dpi / 96.0

    @property
    def rect(self) -> tuple:
        return (self.left, self.top, self.right, self.bottom)

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def label(self, index: int) -> str:
        tag = "主屏" if self.primary else "扩展"
        return f"显示器{index + 1}（{tag}）{self.width}×{self.height} @ {int(round(self.scale * 100))}%"

    def to_dict(self) -> dict:
        return {
            "device": self.device, "device_id": self.device_id, "name": self.name,
            "primary": self.primary, "left": self.left, "top": self.top,
            "right": self.right, "bottom": self.bottom, "dpi": self.dpi,
        }

    @staticmethod
    def from_dict(d: dict) -> "Monitor":
        return Monitor(
            device=d.get("device", ""), device_id=d.get("device_id", ""),
            name=d.get("name", ""), primary=bool(d.get("primary")),
            left=int(d.get("left", 0)), top=int(d.get("top", 0)),
            right=int(d.get("right", 0)), bottom=int(d.get("bottom", 0)),
            dpi=int(d.get("dpi", 96)),
        )


_MONITOR_CACHE = {"at": 0.0, "value": None}
MONITOR_CACHE_TTL = 1.0


def enum_monitors(force: bool = False) -> list:
    """枚举所有显示器（物理像素坐标 + 各自 DPI）。短时缓存避免重复查询。"""
    now = time.time()
    if (not force and _MONITOR_CACHE["value"] is not None
            and now - _MONITOR_CACHE["at"] < MONITOR_CACHE_TTL):
        return list(_MONITOR_CACHE["value"])
    if not IS_WINDOWS:
        raise DesktopError("本程序仅支持 Windows 系统。")
    result = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    def _cb(hmon, hdc, lprc, lparam):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return True
        dpi = 96
        if shcore is not None:
            try:
                dx, dy = wt.UINT(), wt.UINT()
                if shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
                    dpi = int(dx.value) or 96
            except Exception:
                pass
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        device_id = name = ""
        try:
            if user32.EnumDisplayDevicesW(mi.szDevice, 0, ctypes.byref(dd), 0):
                device_id, name = dd.DeviceID, dd.DeviceString
        except Exception:
            pass
        result.append(Monitor(
            device=mi.szDevice, device_id=device_id, name=name,
            primary=bool(mi.dwFlags & 1),
            left=mi.rcMonitor.left, top=mi.rcMonitor.top,
            right=mi.rcMonitor.right, bottom=mi.rcMonitor.bottom,
            dpi=dpi,
        ))
        return True

    user32.EnumDisplayMonitors(None, None, _cb, 0)
    if not result:
        raise DesktopError("未能枚举到任何显示器。")
    # 主屏排第一，其余按左、上坐标排序，保证顺序稳定
    result.sort(key=lambda m: (not m.primary, m.left, m.top))
    _MONITOR_CACHE["value"] = list(result)
    _MONITOR_CACHE["at"] = now
    return result


def primary_index(monitors: list) -> int:
    """返回主屏下标；没有主屏标记时退回第一块屏。"""
    return next((i for i, m in enumerate(monitors) if m.primary), 0)


def virtual_bounds(monitors: list) -> tuple:
    left = min(m.left for m in monitors)
    top = min(m.top for m in monitors)
    right = max(m.right for m in monitors)
    bottom = max(m.bottom for m in monitors)
    return left, top, right, bottom


def monitor_index_at(monitors: list, x: int, y: int):
    for i, m in enumerate(monitors):
        if m.contains(x, y):
            return i
    return None


def _nearest_monitor_index(monitors: list, x: int, y: int):
    """返回中心点离 (x, y) 最近的显示器下标；无显示器时返回 None。"""
    best, best_d = None, None
    for i, m in enumerate(monitors):
        cx = (m.left + m.right) / 2.0
        cy = (m.top + m.bottom) / 2.0
        d = (cx - x) ** 2 + (cy - y) ** 2
        if best_d is None or d < best_d:
            best, best_d = i, d
    return best


# =============================================================================
# 4. 桌面 ListView 访问层
# =============================================================================
@dataclass
class DesktopIcon:
    index: int
    name: str
    x: int  # ListView 客户区坐标
    y: int


class _RemoteMem:
    """在目标进程中分配一块内存，用于跨进程传递结构体。"""

    SIZE = 8192

    def __init__(self, hproc):
        self.hproc = hproc
        self.addr = kernel32.VirtualAllocEx(
            hproc, None, self.SIZE, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        if not self.addr:
            raise DesktopError(
                "无法在资源管理器进程中分配内存（错误码 %d）。\n"
                "请尝试以管理员身份运行本程序。" % ctypes.get_last_error())

    def _check_range(self, offset: int, size: int) -> None:
        if offset < 0 or size < 0 or offset + size > self.SIZE:
            raise DesktopError("远程内存访问越界（偏移 %d，长度 %d，缓冲 %d）。"
                               % (offset, size, self.SIZE))

    def write(self, data, offset: int = 0) -> None:
        n = ctypes.c_size_t()
        buf = ctypes.byref(data) if isinstance(data, ctypes.Structure) else data
        size = ctypes.sizeof(data) if isinstance(data, ctypes.Structure) else len(data)
        self._check_range(offset, size)
        if not kernel32.WriteProcessMemory(self.hproc, ctypes.c_void_p(self.addr + offset),
                                           buf, size, ctypes.byref(n)):
            raise DesktopError("写入资源管理器进程内存失败（错误码 %d）。" % ctypes.get_last_error())

    def read(self, size: int, offset: int = 0) -> bytes:
        self._check_range(offset, size)
        n = ctypes.c_size_t()
        buf = ctypes.create_string_buffer(size)
        if not kernel32.ReadProcessMemory(self.hproc, ctypes.c_void_p(self.addr + offset),
                                          buf, size, ctypes.byref(n)):
            raise DesktopError("读取资源管理器进程内存失败（错误码 %d）。" % ctypes.get_last_error())
        return buf.raw[:n.value]

    def read_into(self, obj, offset: int = 0) -> None:
        self._check_range(offset, ctypes.sizeof(obj))
        n = ctypes.c_size_t()
        if not kernel32.ReadProcessMemory(self.hproc, ctypes.c_void_p(self.addr + offset),
                                          ctypes.byref(obj), ctypes.sizeof(obj), ctypes.byref(n)):
            raise DesktopError("读取资源管理器进程内存失败（错误码 %d）。" % ctypes.get_last_error())

    def close(self) -> None:
        try:
            kernel32.VirtualFreeEx(self.hproc, ctypes.c_void_p(self.addr), 0, MEM_RELEASE)
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class Desktop:
    """封装桌面图标窗口（SysListView32）的查找与读写。"""

    def __init__(self):
        self.hwnd_progman = None
        self.hwnd_defview = None
        self.hwnd_listview = None
        self._hproc = None
        self._pid = 0
        self._spacing = None
        self._last_count = -1
        self.find()

    # ---------- 句柄 ----------
    def find(self) -> None:
        if not IS_WINDOWS:
            raise DesktopError("本程序仅支持 Windows 系统。")
        hits = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def _cb(hwnd, lparam):
            dv = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
            if dv:
                lv = user32.FindWindowExW(dv, None, "SysListView32", None)
                if lv:
                    hits.append((hwnd, dv, lv))
            return True

        user32.EnumWindows(_cb, 0)
        if not hits:
            raise DesktopError(
                "未找到桌面图标窗口（SysListView32）。\n\n"
                "可能原因：\n"
                "  · Windows 资源管理器（explorer.exe）未运行或正在重启\n"
                "  · 系统使用了第三方桌面替代软件\n\n"
                "建议：重新启动资源管理器后再试。")
        self.hwnd_progman, self.hwnd_defview, self.hwnd_listview = hits[0]
        self._hproc = None
        self._pid = 0
        self._spacing = None
        self._last_count = -1
        self._session_auto_off = False
        self._session_hidden = None

    def ensure(self) -> None:
        """句柄/进程可能因资源管理器重启而失效，用前校验。"""
        if not self.hwnd_listview or not user32.IsWindow(self.hwnd_listview) \
                or not user32.IsWindow(self.hwnd_defview):
            self.find()
            return
        # HWND 可能被复用；再核对进程 ID，变化则丢弃缓存句柄重新获取
        if self._hproc:
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(self.hwnd_listview, ctypes.byref(pid))
            if pid.value and pid.value != self._pid:
                self.close()
                self._pid = 0

    def _process(self):
        if self._hproc:
            return self._hproc
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(self.hwnd_listview, ctypes.byref(pid))
        if not pid.value:
            raise DesktopError("无法获取资源管理器进程 ID，桌面图标窗口可能已失效。")
        access = PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION
        h = kernel32.OpenProcess(access, False, pid.value)
        if not h:
            err = ctypes.get_last_error()
            if err == 5:
                raise DesktopError(
                    "权限不足，无法访问资源管理器进程（错误码 5：拒绝访问）。\n\n"
                    "建议：右键本程序 → 以管理员身份运行后重试。")
            raise DesktopError(
                "无法访问资源管理器进程（错误码 %d）。\n"
                "请尝试以管理员身份运行本程序。" % err)
        self._hproc = h
        self._pid = pid.value
        return h

    def close(self) -> None:
        if self._hproc:
            try:
                kernel32.CloseHandle(self._hproc)
            except Exception:
                pass
            self._hproc = None

    # ---------- 基本信息 ----------
    def origin(self) -> tuple:
        """ListView 客户区 (0,0) 在虚拟屏中的位置。

        LVM_GETITEMPOSITION 返回客户区坐标，必须用 ClientToScreen 换算；
        GetWindowRect 含窗口边框，直接当原点会引入偏移。失败时回退旧方式。
        """
        self.ensure()
        pt = wt.POINT(0, 0)
        try:
            if user32.ClientToScreen(self.hwnd_listview, ctypes.byref(pt)):
                return pt.x, pt.y
        except Exception:
            pass
        r = wt.RECT()
        user32.GetWindowRect(self.hwnd_listview, ctypes.byref(r))
        return r.left, r.top

    def icon_count(self, settle: bool = False) -> int:
        """图标数量。settle=True 时，若数量正在变化（资源管理器异步重建），
        会等它稳定后再返回，避免读到半截列表。"""
        self.ensure()
        lv = self.hwnd_listview
        c = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
        if settle and c != self._last_count:
            prev = c
            stable = 0
            # 更短间隔 + 两次连续稳定：最坏等待由 ~1.68s 降到 <=0.64s，
            # 同时比“一次相等就返回”更能抵抗资源管理器异步重建的抖动。
            for _ in range(SETTLE_ROUNDS):
                time.sleep(SETTLE_INTERVAL)
                c2 = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
                if c2 == prev and c2 > 0:
                    stable += 1
                    if stable >= SETTLE_NEED_STABLE:
                        break
                else:
                    stable = 0
                prev = c2
            c = prev
        self._last_count = c
        return c

    def spacing(self) -> tuple:
        """图标网格尺寸 (cx, cy)。"""
        if self._spacing:
            return self._spacing
        self.ensure()
        v = int(user32.SendMessageW(self.hwnd_listview, LVM_GETITEMSPACING, 1, 0)) & 0xFFFFFFFF
        cx, cy = v & 0xFFFF, (v >> 16) & 0xFFFF
        if cx <= 0 or cy <= 0:
            cx, cy = 96, 96
        self._spacing = (cx, cy)
        return self._spacing

    def read_icons(self, settle: bool = False) -> list:
        """读取全部图标的名称与坐标（ListView 客户区坐标）。"""
        self.ensure()
        lv = self.hwnd_listview
        # 上限保护：异常场景下图标数可能被读成极大值，避免长时间卡住 UI
        count = min(self.icon_count(settle=settle), MAX_ICON_COUNT)
        icons = []
        if count <= 0:
            return icons
        hproc = self._process()
        struct_size = ctypes.sizeof(LVITEMW)
        text_off = REMOTE_TEXT_OFFSET
        text_chars = REMOTE_TEXT_CHARS
        with _RemoteMem(hproc) as mem:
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
                mem.write(item, struct_size)
                got = int(user32.SendMessageW(lv, LVM_GETITEMTEXTW, i, mem.addr + struct_size))
                name = ""
                if 0 < got <= text_chars:
                    raw = mem.read(min(got + 1, text_chars) * 2, text_off)
                    name = raw.decode("utf-16-le", "ignore").partition("\x00")[0]
                icons.append(DesktopIcon(index=i, name=name, x=pt.x, y=pt.y))
        return icons

    # ---------- 视图状态 ----------
    def view_flags(self) -> dict:
        """读取"自动排列 / 对齐到网格 / 图标是否可见"。"""
        self.ensure()
        style = _get_style(self.hwnd_listview) or 0
        ex = int(user32.SendMessageW(self.hwnd_listview, LVM_GETEXTENDEDLISTVIEWSTYLE, 0, 0)) & 0xFFFFFFFF
        auto_style = bool(style & LVS_AUTOARRANGE)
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
                "icons_visible": self._icons_visible_state()}

    def _auto_arrange_by_style(self) -> bool:
        """只读 ListView 实时样式位，避开注册表 FFlags 的滞后值。"""
        self.ensure()
        return bool((_get_style(self.hwnd_listview) or 0) & LVS_AUTOARRANGE)

    def disable_auto_arrange(self) -> tuple:
        """尝试在本次会话内关闭"自动排列图标"。返回 (是否成功, 说明)。"""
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
            return True, "已在本次会话关闭自动排列图标。\n如需永久生效，请右键桌面 → 查看 → 取消勾选“自动排列图标”。"
        self._session_auto_off = False
        return False, ("系统拒绝了样式修改。\n\n请手动关闭：右键桌面空白处 → 查看 → 取消勾选“自动排列图标”。")

    # ---------- 写入位置 ----------
    def apply_positions(self, moves: list) -> list:
        """moves: [(图标索引, 客户区x, 客户区y), ...]；返回实际写入的索引列表。"""
        if not moves:
            return []
        self.ensure()
        hproc = self._process()
        lv = self.hwnd_listview
        live = int(user32.SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0))
        moves = [mv for mv in moves if 0 <= mv[0] < live]
        written = []
        with _RemoteMem(hproc) as mem:
            for index, x, y in moves:
                pt = POINT(int(x), int(y))
                mem.write(pt, 0)
                user32.SendMessageW(lv, LVM_SETITEMPOSITION32, index, mem.addr)
                written.append(index)
        # RDW_INVALIDATE 已覆盖 InvalidateRect，去掉一次重复调用；
        # 等待时长随移动数量自适应，少量图标时不再固定阻塞 0.2s。
        user32.RedrawWindow(lv, None, None,
                            RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME)
        time.sleep(min(0.25, 0.04 + len(moves) * 0.001))
        return written

    # ---------- 隐藏 / 显示 ----------
    def set_icons_visible(self, visible: bool) -> tuple:
        """隐藏或显示桌面全部图标。返回 (是否成功, 说明)。"""
        self.ensure()
        result = self._set_icons_visible(visible)
        # 切换后资源管理器会异步重建图标列表，给一点稳定时间再让上层扫描
        time.sleep(0.35)
        self._last_count = -1
        return result

    def _set_icons_visible(self, visible: bool) -> tuple:
        want_hidden = not visible
        if read_hide_icons() == want_hidden:
            self._force_listview_visibility(visible)
            return True, "桌面图标已%s。" % ("显示" if visible else "隐藏")

        # 方式一：向 SHELLDLL_DefView 发送"显示桌面图标"命令（最快、最干净）
        try:
            user32.SendMessageW(self.hwnd_defview, WM_COMMAND, CMD_TOGGLE_DESKTOP_ICONS, 0)
            time.sleep(0.25)
            if read_hide_icons() == want_hidden:
                self._force_listview_visibility(visible)
                return True, "桌面图标已%s。" % ("显示" if visible else "隐藏")
        except Exception:
            pass

        # 方式二：写注册表并广播设置变更
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_ADVANCED, 0,
                                winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "HideIcons", 0, winreg.REG_DWORD, 1 if want_hidden else 0)
            user32.PostMessageW(0xFFFF, 0x001A, 0, 0)  # HWND_BROADCAST / WM_SETTINGCHANGE
            time.sleep(0.25)
            if read_hide_icons() == want_hidden:
                self._force_listview_visibility(visible)
                return True, "已通过系统设置%s桌面图标。" % ("显示" if visible else "隐藏")
        except Exception:
            pass

        # 方式三：直接隐藏控件窗口（临时方案，重启资源管理器后失效）
        self._force_listview_visibility(visible)
        ok = bool(user32.IsWindowVisible(self.hwnd_listview)) == bool(visible)
        if ok:
            return True, ("已临时%s桌面图标窗口。\n"
                          "提示：此方式在资源管理器重启后会恢复原状，"
                          "如需永久生效请在桌面右键 → 查看 中操作。"
                          % ("显示" if visible else "隐藏"))
        return False, "无法切换桌面图标显示状态，请手动在桌面右键 → 查看 → 显示桌面图标 中操作。"

    def _force_listview_visibility(self, visible: bool) -> None:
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
        """综合注册表与会话内临时状态，返回图标当前是否可见。"""
        if self._session_hidden is not None:
            return not self._session_hidden
        return not read_hide_icons()

    def icons_visible(self) -> bool:
        return self._icons_visible_state()


# =============================================================================
# 5. 注册表辅助
# =============================================================================
def read_hide_icons() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_ADVANCED) as key:
            val, _ = winreg.QueryValueEx(key, "HideIcons")
            return bool(val)
    except (FileNotFoundError, OSError):
        return False


def read_fflags():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_BAGS_DESKTOP) as key:
            val, _ = winreg.QueryValueEx(key, "FFlags")
            return int(val)
    except (FileNotFoundError, OSError):
        return None


# =============================================================================
# 6. 布局模型：记录 / 匹配 / 恢复
# =============================================================================
def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _json_depth(obj, limit: int = 32) -> int:
    """计算 JSON 结构的嵌套深度，超过 limit 提前返回以便拒绝。"""
    def walk(o, d):
        if d > limit:
            return d
        if isinstance(o, dict):
            return max([d] + [walk(v, d + 1) for v in o.values()])
        if isinstance(o, list):
            return max([d] + [walk(v, d + 1) for v in o])
        return d
    return walk(obj, 0)


def validate_scheme(s: dict, max_icons: int = 5000) -> bool:
    """就地校验/修复方案结构；返回是否含可用图标数据。"""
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


def _safe_int(v, default: int = 0) -> int:
    """安全整数转换：失败时返回默认值。"""
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _clamp01(v) -> float:
    """把归一化坐标限制在 [0, 1]，防止脏数据把图标算到屏幕外。"""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.5
    if f != f:  # NaN
        return 0.5
    return 0.0 if f < 0.0 else (1.0 if f > 1.0 else f)


def scheme_from_scan(name: str, monitors: list, origin: tuple, icons: list,
                     flags: dict, spacing: tuple, note: str = "") -> dict:
    """把已扫描的数据组装成方案字典，避免重复做跨进程扫描。"""
    origin_x, origin_y = origin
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

    rec_icons = []
    for ic in icons:
        vx, vy = ic.x + origin_x, ic.y + origin_y
        mi = monitor_index_at(monitors, vx, vy)
        if mi is None:
            # 间隙区域（如混合 DPI 造成的虚拟桌面空洞）：就近归属到最近的显示器，
            # 而不是丢到主屏中央，保证恢复后尽量贴近原意。
            mi = _nearest_monitor_index(monitors, vx, vy)
            if mi is None:
                rec_icons.append({"name": ic.name, "x": vx, "y": vy, "mon": -1,
                                  "nx": None, "ny": None})
                continue
        m = monitors[mi]
        rec_icons.append({
            "name": ic.name, "x": vx, "y": vy, "mon": mi,
            "nx": round((vx - m.left) / max(1, m.width), 6),
            "ny": round((vy - m.top) / max(1, m.height), 6),
        })

    return {
        "id": uuid.uuid4().hex[:12],
        "name": name,
        "note": note,
        "created": _now_iso(),
        "updated": _now_iso(),
        "app_version": APP_VERSION,
        "monitors": [m.to_dict() for m in monitors],
        "virtual": {"left": v_left, "top": v_top, "right": v_right, "bottom": v_bottom},
        "grid": {"cx": spacing[0], "cy": spacing[1]},
        "flags": flags,
        "icons": rec_icons,
    }


def capture_layout(name: str, note: str = "") -> dict:
    """抓取当前桌面布局，返回方案字典。坐标以虚拟屏像素为准。"""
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


def _monitor_pair_score(rec, cur) -> int:
    """两块显示器的匹配得分；只返回 >=25 的可信分数，否则 0。"""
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
    """把记录屏映射到当前屏，返回 {记录下标: 当前下标}。

    第一版用贪心按局部最高分配对，在多屏场景中可能得到全局次优解。
    显示器数量极少，这里改为位掩码 DP 求最大权匹配，保证全局最优且结果确定。
    """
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
    return {ri: ci for ri, ci in enumerate(best_assign)}


def build_restore_plan(scheme: dict, monitors: list, origin: tuple,
                       current_icons: list, spacing: tuple) -> dict:
    """计算恢复动作。返回 {moves, missing, extra, remapped}。"""
    if not monitors:
        raise DesktopError("当前未检测到任何显示器，无法计算恢复位置。")
    rec_mons = [Monitor.from_dict(d) for d in scheme.get("monitors", [])]
    mapping = match_monitors(rec_mons, monitors)
    primary_cur = primary_index(monitors)
    cell_w, cell_h = spacing

    # 名称 → 当前图标列表：先按原名建池，再按 casefold 建规范化池。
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
        used_names.add(icon.index)

        try:
            rec_mon_idx = int(rec.get("mon", -1))
        except (TypeError, ValueError):
            rec_mon_idx = -1
        cur_idx = mapping.get(rec_mon_idx)
        try:
            vx, vy = int(rec.get("x", 0)), int(rec.get("y", 0))
        except (TypeError, ValueError):
            vx, vy = 0, 0

        if cur_idx is None:
            # 该图标原来所在显示器已不存在 → 按相对位置放到主屏
            cur_idx = primary_cur
            m = monitors[cur_idx]
            nx, ny = rec.get("nx"), rec.get("ny")
            if nx is None or ny is None:
                vx, vy = m.left + (m.width - cell_w) // 2, m.top + (m.height - cell_h) // 2
            else:
                vx = m.left + int(_clamp01(nx) * m.width)
                vy = m.top + int(_clamp01(ny) * m.height)
            remapped += 1
        else:
            cur = monitors[cur_idx]
            rec_m = rec_mons[rec_mon_idx] if 0 <= rec_mon_idx < len(rec_mons) else None
            if rec_m is not None and rec_m.rect != cur.rect:
                # 分辨率 / 缩放 / 排列顺序变了 → 按归一化相对位置换算
                nx, ny = rec.get("nx"), rec.get("ny")
                if nx is None or ny is None:
                    nx = (vx - rec_m.left) / max(1, rec_m.width)
                    ny = (vy - rec_m.top) / max(1, rec_m.height)
                vx = cur.left + int(_clamp01(nx) * cur.width)
                vy = cur.top + int(_clamp01(ny) * cur.height)
                remapped += 1
            # 完全相同则沿用原始精确坐标

        # 仅做越界保护：正常换算结果本就在屏幕内，不做额外内缩，避免挪动贴边图标
        m = monitors[cur_idx]
        vx = max(m.left, min(vx, m.right - 1))
        vy = max(m.top, min(vy, m.bottom - 1))

        moves.append({
            "index": icon.index, "name": icon.name,
            "cx": vx - origin[0], "cy": vy - origin[1],
            "vx": vx, "vy": vy, "mon": cur_idx,
        })

    extra = [ic.name for ic in current_icons if ic.index not in used_names]
    return {"moves": moves, "missing": missing, "extra": extra, "remapped": remapped}


def execute_restore(scheme: dict, progress=None) -> dict:
    """执行恢复并校验。返回统计结果。"""
    desktop = Desktop()
    try:
        monitors = enum_monitors()
        origin = desktop.origin()
        spacing = desktop.spacing()
        current = desktop.read_icons(settle=True)
        if not current and scheme.get("icons"):
            raise DesktopError(
                "暂时读不到桌面图标（资源管理器可能正在重建图标列表）。\n"
                "请稍等 1~2 秒后重试。")
        plan = build_restore_plan(scheme, monitors, origin, current, spacing)
        if progress:
            progress("正在写入 %d 个图标位置…" % len(plan["moves"]))
        written = desktop.apply_positions(
            [(m["index"], m["cx"], m["cy"]) for m in plan["moves"]])
        plan["skipped"] = len(plan["moves"]) - len(written)

        # 校验（位置写入后系统需要短暂时间稳定，失败时重试一次）
        def _verify():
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
                if ic is not None:
                    # 索引命中也要预留名称槽位，防止同名项兜底时选中同一图标
                    cands = by_name.get(ic.name, [])
                    for j, c in enumerate(cands):
                        if c is ic:
                            name_used.add(j)
                            break
                else:
                    failed += 1
                    continue
                # 写入的目标就是客户区坐标 cx/cy，直接比较不受原点漂移影响
                dx = abs(ic.x - m["cx"])
                dy = abs(ic.y - m["cy"])
                dev = max(dx, dy)
                max_dev = max(max_dev, dev)
                if dev <= VERIFY_EXACT_PX:
                    exact += 1
                elif dev <= max(VERIFY_SNAP_MIN_PX, spacing[0] // 8):
                    snapped += 1
                else:
                    failed += 1
            return {"exact": exact, "snapped": snapped, "failed": failed, "max_dev": max_dev}

        stats = _verify()
        if stats["failed"]:
            time.sleep(0.4)
            again = _verify()
            if again["failed"] < stats["failed"]:
                stats = again
        plan.update(stats)
        plan.update({"total": len(plan["moves"]), "monitors": monitors})
        return plan
    finally:
        desktop.close()


# =============================================================================
# 7. 方案存储
# =============================================================================
def default_data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "DesktopIconLayoutManager")


class LayoutStore:
    """方案持久化（JSON）。"""

    def __init__(self, path: str = None):
        self.path = path or os.path.join(default_data_dir(), "layouts.json")
        self.data = {"version": 1, "schemes": [], "undo": None, "settings": {}}
        self.load()

    @property
    def load_warning(self) -> str:
        """加载阶段产生的可展示告警（例如损坏文件已备份）。"""
        return getattr(self, "last_error", "")

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as fp:
                raw = json.load(fp)
            if isinstance(raw, dict) and isinstance(raw.get("schemes"), list):
                self.data = raw
                self.migrate()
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
                # 去重 id：重复 iid 会让 Treeview 插入失败
                seen_ids = set()
                unique = []
                for s in cleaned:
                    sid = s.get("id")
                    if not sid or sid in seen_ids:
                        s["id"] = uuid.uuid4().hex[:12]
                    seen_ids.add(s["id"])
                    unique.append(s)
                self.data["schemes"] = unique
        except FileNotFoundError:
            pass
        except (json.JSONDecodeError, OSError) as exc:
            # 损坏时备份并重新开始，避免直接丢数据
            try:
                broken = self.path + ".broken-%d" % int(time.time())
                os.replace(self.path, broken)
                self.last_error = "方案文件损坏，已备份为 %s（%s）" % (broken, exc)
            except Exception:
                pass

    def save(self) -> None:
        # path 可能是相对文件名（dirname 为空），直接 makedirs("") 会抛异常
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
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
            raise DesktopError("保存方案失败（文件被占用）：%s" % last)

    # --- 方案 ---
    @property
    def schemes(self) -> list:
        return self.data["schemes"]

    def add(self, scheme: dict) -> dict:
        self.data["schemes"].insert(0, scheme)
        self.save()
        return scheme

    def get(self, sid: str):
        return next((s for s in self.schemes if s.get("id") == sid), None)

    def remove(self, sid: str) -> bool:
        before = len(self.schemes)
        self.data["schemes"] = [s for s in self.schemes if s.get("id") != sid]
        self.save()
        return len(self.schemes) != before

    def rename(self, sid: str, name: str) -> bool:
        s = self.get(sid)
        if not s:
            return False
        s["name"] = name
        s["updated"] = _now_iso()
        self.save()
        return True

    def update_snapshot(self, sid: str, scheme: dict) -> bool:
        old = self.get(sid)
        if not old:
            return False
        scheme["id"] = sid
        scheme["name"] = old.get("name", scheme["name"])
        scheme["created"] = old.get("created", scheme["created"])
        self.data["schemes"] = [scheme if s.get("id") == sid else s for s in self.schemes]
        self.save()
        return True

    # --- 撤销快照 ---
    @property
    def undo(self):
        return self.data.get("undo")

    def set_undo(self, scheme: dict) -> None:
        self.data["undo"] = scheme
        self.save()

    def clear_undo(self) -> None:
        """清除撤销快照并持久化。"""
        self.data["undo"] = None
        self.save()

    def migrate(self) -> None:
        """数据结构版本迁移入口：当前仅确保必需字段存在。"""
        self.data.setdefault("version", 1)
        self.data.setdefault("schemes", [])
        self.data.setdefault("undo", None)
        self.data.setdefault("settings", {})

    # --- 导入 / 导出 ---
    def export_scheme(self, sid: str, path: str) -> None:
        s = self.get(sid)
        if not s:
            raise DesktopError("方案不存在。")
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump({"app": APP_NAME, "version": APP_VERSION, "scheme": s}, fp,
                      ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    MAX_IMPORT_SCHEMES = 200
    MAX_IMPORT_ICONS = 5000
    MAX_NAME_LEN = 80

    def _sanitize_scheme(self, s: dict) -> dict:
        """清洗外部方案：限制数量/长度/类型，避免异常数据拖垮界面。"""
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
        try:
            with open(path, "r", encoding="utf-8") as fp:
                raw = json.load(fp)
        except (OSError, UnicodeDecodeError) as exc:
            raise DesktopError("无法读取方案文件（编码或权限问题）：%s" % exc)
        except json.JSONDecodeError as exc:
            raise DesktopError("方案文件不是有效的 JSON：%s" % exc)
        if _json_depth(raw) > 32:
            raise DesktopError("方案文件嵌套层级过深，拒绝导入。")
        items = raw.get("schemes") if isinstance(raw, dict) and "schemes" in raw else None
        if items is None and isinstance(raw, dict) and "scheme" in raw:
            items = [raw["scheme"]]
        if not items:
            raise DesktopError("文件中没有找到可用的布局方案。")
        added = 0
        for s in items[:self.MAX_IMPORT_SCHEMES]:
            if not isinstance(s, dict) or not isinstance(s.get("icons"), list):
                continue
            # 至少要有图标或显示器信息，避免把任意 JSON 误当成布局导入
            if not s.get("icons") and not s.get("monitors"):
                continue
            s = self._sanitize_scheme(s)
            validate_scheme(s)
            s["id"] = uuid.uuid4().hex[:12]
            s["name"] = s.get("name") or ("导入的布局 " + _now_iso())
            s["updated"] = _now_iso()
            self.data["schemes"].insert(0, s)
            added += 1
        if added:
            self.save()
        return added


# =============================================================================
# 8. 界面主题
# =============================================================================
MONITOR_COLORS = ["#3b82f6", "#22c55e", "#f0a020", "#a855f7", "#06b6d4"]


class Palette:
    BG = "#15171c"
    PANEL = "#1c1f26"
    PANEL2 = "#22262f"
    BORDER = "#2e333d"
    TEXT = "#e8eaf0"
    MUTED = "#8b93a5"
    ACCENT = "#3b82f6"
    ACCENT_DK = "#2f6dd0"
    DANGER = "#e5484d"
    DANGER_DK = "#c33a3f"
    OK = "#22c55e"
    WARN = "#f0a020"


def apply_dark_titlebar(win) -> None:
    """Win10 2004+ / Win11 的深色标题栏，让窗口与深色界面统一。"""
    if not IS_WINDOWS:
        return
    try:
        win.update_idletasks()
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        value = ctypes.c_int(1)
        dwmapi = ctypes.WinDLL("dwmapi")
        # 未声明 argtypes 时 ctypes 把 HWND 当 c_int 传入，64 位下可能被截断
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD,
                                                  ctypes.c_void_p, wt.DWORD]
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE，旧版本为 19
            if dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value),
                                            ctypes.sizeof(value)) == 0:
                break
    except Exception:
        pass


class Theme:
    def __init__(self, root):
        import tkinter.font as tkfont
        self.root = root
        families = set(tkfont.families())
        self.family = "Segoe UI"
        for f in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"):
            if f in families:
                self.family = f
                break
        self.dpi = system_dpi()
        self.px_ratio = self.dpi / 96.0
        try:
            root.tk.call("tk", "scaling", self.dpi / 72.0)
        except Exception:
            pass
        self.style = ttk.Style(root)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass

    def px(self, n) -> int:
        return int(round(n * self.px_ratio))

    def font(self, size=10, bold=False):
        return (self.family, size, "bold" if bold else "normal")

    def apply(self):
        s, P = self.style, Palette
        self.root.configure(bg=P.BG)
        s.configure(".", background=P.BG, foreground=P.TEXT, font=self.font(10),
                    borderwidth=0, focuscolor=P.BG)
        s.configure("TFrame", background=P.BG)
        s.configure("Panel.TFrame", background=P.PANEL)
        s.configure("Panel2.TFrame", background=P.PANEL2)
        s.configure("TLabel", background=P.BG, foreground=P.TEXT)
        s.configure("Panel.TLabel", background=P.PANEL, foreground=P.TEXT)
        s.configure("Muted.TLabel", background=P.PANEL, foreground=P.MUTED, font=self.font(9))
        s.configure("Title.TLabel", background=P.BG, foreground=P.TEXT, font=self.font(15, True))
        s.configure("Sub.TLabel", background=P.BG, foreground=P.MUTED, font=self.font(9))
        s.configure("Section.TLabel", background=P.PANEL, foreground=P.MUTED,
                    font=self.font(9, True))
        s.configure("Warn.TLabel", background=P.BG, foreground=P.WARN, font=self.font(9))
        s.configure("Ok.TLabel", background=P.BG, foreground=P.OK, font=self.font(9))

        pad = (self.px(12), self.px(7))
        for name, bg, fg, hover in (
            ("Primary.TButton", P.ACCENT, "#ffffff", P.ACCENT_DK),
            ("Ghost.TButton", P.PANEL2, P.TEXT, "#2b3038"),
            ("Danger.TButton", P.DANGER, "#ffffff", P.DANGER_DK),
            ("Success.TButton", "#1f7a45", "#ffffff", "#1a6a3b"),
        ):
            s.configure(name, background=bg, foreground=fg, borderwidth=0,
                        focusthickness=0, padding=pad, font=self.font(10))
            s.map(name, background=[("disabled", P.PANEL2), ("pressed", hover), ("active", hover)],
                  foreground=[("disabled", P.MUTED)])

        s.configure("Small.TButton", background=P.PANEL2, foreground=P.TEXT,
                    borderwidth=0, padding=(self.px(9), self.px(5)), font=self.font(9))
        s.map("Small.TButton", background=[("active", "#2b3038"), ("disabled", P.PANEL)])

        s.configure("TEntry", fieldbackground=P.PANEL2, foreground=P.TEXT,
                    insertcolor=P.TEXT, bordercolor=P.BORDER, lightcolor=P.BORDER,
                    darkcolor=P.BORDER, padding=self.px(7))
        s.configure("TSeparator", background=P.BORDER)

        rh = self.px(26)
        s.configure("Treeview", background=P.PANEL, fieldbackground=P.PANEL,
                    foreground=P.TEXT, borderwidth=0, rowheight=rh, font=self.font(10))
        s.configure("Treeview.Heading", background=P.PANEL2, foreground=P.MUTED,
                    borderwidth=0, relief="flat", font=self.font(9, True),
                    padding=(self.px(6), self.px(5)))
        s.map("Treeview.Heading", background=[("active", P.PANEL2)])
        s.map("Treeview", background=[("selected", P.ACCENT)], foreground=[("selected", "#ffffff")])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        s.configure("TScrollbar", background=P.PANEL2, troughcolor=P.BG,
                    bordercolor=P.BG, arrowcolor=P.MUTED, borderwidth=0)
        s.map("TScrollbar", background=[("active", "#39404c")])


# =============================================================================
# 9. 主界面
# =============================================================================
class NameDialog(tk.Toplevel if tk else object):
    """简洁的命名输入框。"""

    def __init__(self, parent, theme, title, prompt, initial=""):
        super().__init__(parent)
        self.theme = theme
        self.result = None
        self.title(title)
        self.configure(bg=Palette.PANEL)
        self.resizable(False, False)
        self.transient(parent)
        t = theme

        wrap = ttk.Frame(self, style="Panel.TFrame", padding=t.px(18))
        wrap.pack(fill="both", expand=True)
        ttk.Label(wrap, text=prompt, style="Panel.TLabel",
                  font=t.font(10)).pack(anchor="w")
        max_len = getattr(LayoutStore, "MAX_NAME_LEN", 80)
        self.var = tk.StringVar(value=initial[:max_len])

        def _limit(*_args):
            val = self.var.get()
            if len(val) > max_len:
                self.var.set(val[:max_len])

        self.var.trace_add("write", _limit)
        entry = ttk.Entry(wrap, textvariable=self.var, width=32)
        entry.pack(fill="x", pady=(t.px(8), t.px(14)))
        entry.focus_set()
        entry.select_range(0, "end")

        row = ttk.Frame(wrap, style="Panel.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="取消", style="Ghost.TButton",
                   command=self._cancel).pack(side="right")
        ttk.Button(row, text="确定", style="Primary.TButton",
                   command=self._ok).pack(side="right", padx=(0, t.px(8)))
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())
        self.update_idletasks()
        self._center(parent)
        apply_dark_titlebar(self)
        self.grab_set()

    def _center(self, parent):
        w, h = self.winfo_width(), self.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        self.geometry("+%d+%d" % (px + (pw - w) // 2, py + (ph - h) // 3))

    def _ok(self):
        val = self.var.get().strip()
        if not val:
            messagebox.showwarning("名称不能为空", "请输入方案名称。", parent=self)
            return
        self.result = val
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()


class App:
    COLUMNS = ("name", "state", "count", "mons", "time")

    def __init__(self, root):
        self.root = root
        self.theme = Theme(root)
        self.theme.apply()
        self.store = LayoutStore()
        self._pending_log = self.store.load_warning
        self.desktop = None
        self.status = {"monitors": [], "icons": 0, "flags": {}, "error": None}
        self._last_scan = 0.0
        self._scan_cache = []
        self._scan_origin = (0, 0)
        self._current_scheme_id = None
        # 程序在会话内关闭“自动排列图标”后，注册表 FFlags 可能仍是旧值；
        # 该标志让 view_flags() 信任实时样式位，避免被滞后数据覆盖。
        self._session_auto_off = False
        self._session_hidden = None

        root.title("%s v%s" % (APP_NAME, APP_VERSION))
        root.configure(bg=Palette.BG)
        try:
            self._icon_img = tk.PhotoImage(data=APP_ICON_B64)
            root.iconphoto(True, self._icon_img)
        except Exception:
            self._icon_img = None
        self._build()
        if self._pending_log:
            self.logmsg(self._pending_log, "warn")
        root.update_idletasks()
        self._center_root()
        apply_dark_titlebar(root)
        self.scan(force=True)
        self.reload_schemes()
        root.bind("<FocusIn>", self._on_focus)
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
        root.bind("<Delete>", _shortcut(self.do_delete))
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------------- 布局构建 ----------------
    def _build(self):
        t, P = self.theme, Palette
        root = self.root
        pad = t.px(14)

        # 顶部标题栏
        head = ttk.Frame(root, style="TFrame", padding=(pad, t.px(12), pad, t.px(6)))
        head.pack(fill="x")
        left = ttk.Frame(head, style="TFrame")
        left.pack(side="left", fill="x", expand=True)
        ttk.Label(left, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        self.sub_var = tk.StringVar(value="正在读取系统信息…")
        ttk.Label(left, textvariable=self.sub_var, style="Sub.TLabel").pack(anchor="w", pady=(t.px(2), 0))
        right = ttk.Frame(head, style="TFrame")
        right.pack(side="right")
        ttk.Button(right, text="刷新", style="Small.TButton",
                   command=lambda: self.scan(force=True)).pack(side="right")
        ttk.Button(right, text="使用说明", style="Small.TButton",
                   command=self.show_help).pack(side="right", padx=(0, t.px(6)))

        # 提示条（自动排列 / 对齐网格 / 隐藏状态）
        self.banner = tk.Frame(root, bg=P.BG)
        self.banner.pack(fill="x", padx=pad)
        self.banner_var = tk.StringVar(value="")
        self.banner_lbl = tk.Label(self.banner, textvariable=self.banner_var, bg=P.BG,
                                   fg=P.WARN, font=t.font(9), anchor="w", justify="left",
                                   wraplength=t.px(1040))
        self.banner_lbl.pack(fill="x")

        body = ttk.Frame(root, style="TFrame", padding=(pad, t.px(8), pad, t.px(6)))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="c")
        body.columnconfigure(1, weight=4, uniform="c")
        body.rowconfigure(0, weight=1)

        # ---- 左：方案列表 ----
        lp = tk.Frame(body, bg=P.PANEL, highlightbackground=P.BORDER, highlightthickness=1)
        lp.grid(row=0, column=0, sticky="nsew", padx=(0, t.px(10)))
        lh = tk.Frame(lp, bg=P.PANEL)
        lh.pack(fill="x", padx=t.px(12), pady=(t.px(10), t.px(6)))
        tk.Label(lh, text="备份方案", bg=P.PANEL, fg=P.TEXT,
                 font=t.font(11, True)).pack(side="left")
        self.count_lbl = tk.Label(lh, text="0 个", bg=P.PANEL, fg=P.MUTED, font=t.font(9))
        self.count_lbl.pack(side="right")

        tw = tk.Frame(lp, bg=P.PANEL)
        tw.pack(fill="both", expand=True, padx=t.px(8), pady=(0, t.px(8)))
        self.tree = ttk.Treeview(tw, columns=self.COLUMNS, show="headings", selectmode="browse")
        for col, text, width, anchor in (
            ("name", "方案名称", 132, "w"),
            ("state", "状态", 56, "center"),
            ("count", "图标", 44, "center"),
            ("mons", "屏幕", 42, "center"),
            ("time", "记录时间", 132, "w"),
        ):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=t.px(width), anchor=anchor,
                             stretch=(col == "name"))
        vs = ttk.Scrollbar(tw, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select_scheme)
        self.tree.bind("<Double-1>", lambda e: self.do_restore())

        lb = tk.Frame(lp, bg=P.PANEL)
        lb.pack(fill="x", padx=t.px(12), pady=(0, t.px(12)))
        ttk.Button(lb, text="＋ 记录当前布局", style="Primary.TButton",
                   command=self.do_capture).pack(fill="x", pady=(0, t.px(6)))
        r2 = tk.Frame(lb, bg=P.PANEL)
        r2.pack(fill="x")
        for text, cmd in (("更新", self.do_update), ("重命名", self.do_rename),
                          ("删除", self.do_delete)):
            ttk.Button(r2, text=text, style="Ghost.TButton",
                       command=cmd).pack(side="left", expand=True, fill="x",
                                         padx=(0, t.px(4)))
        r3 = tk.Frame(lb, bg=P.PANEL)
        r3.pack(fill="x", pady=(t.px(6), 0))
        ttk.Button(r3, text="导出", style="Ghost.TButton",
                   command=self.do_export).pack(side="left", expand=True, fill="x",
                                               padx=(0, t.px(4)))
        ttk.Button(r3, text="导入", style="Ghost.TButton",
                   command=self.do_import).pack(side="left", expand=True, fill="x")

        # ---- 右：详情 + 操作 ----
        rp = tk.Frame(body, bg=P.PANEL, highlightbackground=P.BORDER, highlightthickness=1)
        rp.grid(row=0, column=1, sticky="nsew")

        rh = tk.Frame(rp, bg=P.PANEL)
        rh.pack(fill="x", padx=t.px(12), pady=(t.px(10), t.px(4)))
        self.detail_title = tk.Label(rh, text="方案详情", bg=P.PANEL, fg=P.TEXT,
                                     font=t.font(11, True), anchor="w")
        self.detail_title.pack(side="left")
        self.detail_sub = tk.Label(rh, text="", bg=P.PANEL, fg=P.MUTED, font=t.font(9),
                                   anchor="e")
        self.detail_sub.pack(side="right")

        # 显示器缩略图
        self.canvas = tk.Canvas(rp, bg=P.PANEL2, height=t.px(120),
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="x", padx=t.px(12), pady=(t.px(4), t.px(8)))
        self.canvas.bind("<Configure>", lambda e: self.draw_preview())

        # 图标列表
        iw = tk.Frame(rp, bg=P.PANEL)
        iw.pack(fill="both", expand=True, padx=t.px(8))
        self.itree = ttk.Treeview(iw, columns=("name", "x", "y", "mon"),
                                  show="headings", selectmode="browse")
        for col, text, width, anchor in (
            ("name", "图标名称", 240, "w"),
            ("x", "X", 62, "e"),
            ("y", "Y", 62, "e"),
            ("mon", "显示器", 74, "center"),
        ):
            self.itree.heading(col, text=text)
            self.itree.column(col, width=t.px(width), anchor=anchor, stretch=(col == "name"))
        ivs = ttk.Scrollbar(iw, orient="vertical", command=self.itree.yview)
        self.itree.configure(yscrollcommand=ivs.set)
        self.itree.pack(side="left", fill="both", expand=True)
        ivs.pack(side="right", fill="y")

        # 操作区
        act = tk.Frame(rp, bg=P.PANEL)
        act.pack(fill="x", padx=t.px(12), pady=(t.px(10), t.px(12)))
        ttk.Button(act, text="一键恢复此方案", style="Primary.TButton",
                   command=self.do_restore).pack(fill="x", pady=(0, t.px(6)))
        row = tk.Frame(act, bg=P.PANEL)
        row.pack(fill="x")
        self.btn_hide = ttk.Button(row, text="一键隐藏图标", style="Ghost.TButton",
                                   command=self.do_hide_icons)
        self.btn_hide.pack(side="left", expand=True, fill="x", padx=(0, t.px(4)))
        self.btn_show = ttk.Button(row, text="恢复显示图标", style="Ghost.TButton",
                                   command=self.do_show_icons)
        self.btn_show.pack(side="left", expand=True, fill="x")
        self.btn_undo = ttk.Button(act, text="撤销上次恢复", style="Ghost.TButton",
                                   command=self.do_undo, state="disabled")
        self.btn_undo.pack(fill="x", pady=(t.px(6), 0))

        # 日志
        lf = tk.Frame(root, bg=P.PANEL, highlightbackground=P.BORDER, highlightthickness=1)
        lf.pack(fill="x", padx=pad, pady=(0, t.px(10)))
        self.log = tk.Text(lf, height=3, bg=P.PANEL, fg=P.MUTED, bd=0,
                           font=t.font(9), padx=t.px(10), pady=t.px(6),
                           wrap="word", state="disabled", highlightthickness=0)
        self.log.pack(fill="x")
        self.log.tag_configure("ok", foreground=Palette.OK)
        self.log.tag_configure("err", foreground=Palette.DANGER)
        self.log.tag_configure("warn", foreground=Palette.WARN)

    def _center_root(self):
        """有历史几何时恢复之；否则在主屏工作区内居中（多屏时避免跑到副屏）。"""
        t = self.theme
        saved = (self.store.data.get("settings") or {}).get("geometry")
        if saved:
            try:
                # 解析 WxH+X+Y，越界（含负坐标超出所有屏幕）则忽略
                import re
                m = re.match(r"(\d+)x(\d+)([-+]\d+)([-+]\d+)", saved)
                if m:
                    sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                    gx, gy = int(m.group(3)), int(m.group(4))
                    if -sw < gx < sw and -sh < gy < sh:
                        self.root.geometry(saved)
                        return
            except Exception:
                pass
        w, h = t.px(1080), t.px(700)
        try:
            mons = enum_monitors()
            prim = mons[primary_index(mons)]
            x = prim.left + max(0, (prim.width - w) // 2)
            y = prim.top + max(0, (prim.height - h) // 2 - t.px(20))
        except Exception:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            x, y = max(0, (sw - w) // 2), max(0, (sh - h) // 2)
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.root.minsize(t.px(880), t.px(600))

    # ---------------- 日志 ----------------
    MAX_LOG_LINES = 500

    def logmsg(self, text: str, kind: str = "") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log.configure(state="normal")
        self.log.insert("end", "[%s] %s\n" % (ts, text), kind)
        # 超出上限裁掉最早的行，保留最近的记录
        try:
            total = int(self.log.index("end-1c").split(".")[0])
            if total > self.MAX_LOG_LINES:
                self.log.delete("1.0", "%d.0" % (total - self.MAX_LOG_LINES))
        except Exception:
            pass
        self.log.see("end")
        self.log.configure(state="disabled")

    # ---------------- 扫描 ----------------
    def scan(self, force: bool = False, light: bool = False) -> bool:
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
            return True
        except DesktopError as exc:
            self.status = {"monitors": [], "icons": 0, "flags": {}, "error": str(exc)}
            self.sub_var.set("⚠ 无法读取桌面图标")
            self._set_banner(str(exc).split("\n")[0], Palette.DANGER)
            self.logmsg("扫描失败：%s" % str(exc).replace("\n", " "), "err")
            return False
        except Exception as exc:  # 兜底，避免界面崩溃
            self.status = {"monitors": [], "icons": 0, "flags": {}, "error": str(exc)}
            self.sub_var.set("⚠ 读取异常")
            self._set_banner("读取桌面图标时发生异常：%s" % exc, Palette.DANGER)
            self.logmsg("扫描异常：%s: %s" % (type(exc).__name__, exc), "err")
            return False

    def _update_header(self):
        mons = self.status["monitors"]
        flags = self.status["flags"]
        if not mons:
            self.sub_var.set("未检测到显示器")
            self.btn_hide.configure(state="disabled")
            self.btn_show.configure(state="disabled")
            self.btn_undo.configure(state="normal" if self.store.undo else "disabled")
            return
        prim = mons[primary_index(mons)]
        parts = ["%d 台显示器" % len(mons), "%d 个桌面图标" % self.status["icons"],
                 "主屏 %d×%d" % (prim.width, prim.height),
                 "缩放 %d%%" % int(round(prim.scale * 100))]
        if not flags.get("icons_visible", True):
            parts.append("图标已隐藏")
        self.sub_var.set("  ·  ".join(parts))
        self.btn_hide.configure(state="normal" if flags.get("icons_visible", True) else "disabled")
        self.btn_show.configure(state="normal" if not flags.get("icons_visible", True) else "disabled")
        self.btn_undo.configure(state="normal" if self.store.undo else "disabled")

    def _update_banner(self):
        flags = self.status["flags"]
        msgs = []
        if flags.get("auto_arrange"):
            msgs.append("⚠ “自动排列图标”已开启：恢复位置会被系统忽略，请在桌面右键 → 查看 → 取消勾选“自动排列图标”。")
        elif flags.get("snap_to_grid"):
            msgs.append("提示：“对齐到网格”已开启，图标会吸附到网格点，恢复后可能有几像素偏差（不影响整体布局）。")
        self._set_banner("　".join(msgs), Palette.WARN)

    def _set_banner(self, text, color):
        self.banner_var.set(text)
        self.banner_lbl.configure(fg=color)
        if text:
            if not self.banner_lbl.winfo_manager():
                self.banner_lbl.pack(fill="x")
        else:
            self.banner_lbl.pack_forget()

    def _on_root_configure(self, evt):
        if evt.widget is self.root:
            w = max(self.theme.px(400), self.root.winfo_width() - self.theme.px(40))
            if abs(int(self.banner_lbl.cget("wraplength")) - w) > self.theme.px(8):
                self.banner_lbl.configure(wraplength=w)

    def _on_focus(self, _evt=None):
        if time.time() - self._last_scan > 3.0:
            self.scan(light=True)

    # ---------------- 方案列表 ----------------
    def reload_schemes(self):
        self.tree.delete(*self.tree.get_children())
        for s in self.store.schemes:
            self.tree.insert("", "end", iid=s["id"], values=self._scheme_row(s))
        self.count_lbl.configure(text="%d 个" % len(self.store.schemes))
        self._update_current_marker()
        children = self.tree.get_children()
        saved_id = (self.store.data.get("settings") or {}).get("selected")
        if saved_id and self.tree.exists(saved_id):
            self.tree.selection_set(saved_id)
        elif children and not self.tree.selection():
            self.tree.selection_set(children[0])

    def _scheme_row(self, s):
        mons = s.get("monitors", [])
        return (
            s.get("name", "未命名"),
            "● 当前" if s.get("id") == self._current_scheme_id else "",
            len(s.get("icons", [])),
            len(mons),
            s.get("created", "")[:16],
        )

    def _refresh_row(self, sid):
        s = self.store.get(sid)
        if s and self.tree.exists(sid):
            self.tree.item(sid, values=self._scheme_row(s))

    def _update_current_marker(self):
        """标记与当前桌面完全一致的方案。"""
        if not self._scan_cache:
            self._current_scheme_id = None
        else:
            ox, oy = self._scan_origin
            cur = {}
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
                    break
            self._current_scheme_id = best
        for s in self.store.schemes:
            self._refresh_row(s["id"])

    def selected_scheme(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return self.store.get(sel[0])

    def _on_select_scheme(self, _evt=None):
        s = self.selected_scheme()
        if not s:
            self.detail_title.configure(text="方案详情")
            self.detail_sub.configure(text="")
            self.itree.delete(*self.itree.get_children())
            self.draw_preview()
            return
        mons = s.get("monitors", [])
        self.detail_title.configure(text=s.get("name", ""))
        sub = "%d 个图标 · %d 台显示器 · %s" % (
            len(s.get("icons", [])), len(mons), s.get("created", ""))
        ver = s.get("app_version")
        note = s.get("note")
        if ver and ver != APP_VERSION:
            sub += " · v%s 记录" % ver
        if note:
            sub += " · %s" % note
        self.detail_sub.configure(text=sub)
        self.itree.delete(*self.itree.get_children())
        for rec in s.get("icons", [])[:2000]:
            mi = _safe_int(rec.get("mon"), -1)
            if 0 <= mi < len(mons):
                mon = mons[mi]
                rx = int(rec.get("x", 0)) - int(mon.get("left", 0))
                ry = int(rec.get("y", 0)) - int(mon.get("top", 0))
                mlabel = "屏 %d" % (mi + 1)
            else:
                rx, ry, mlabel = rec.get("x"), rec.get("y"), "屏外"
            self.itree.insert("", "end",
                              values=(rec.get("name", ""), rx, ry, mlabel))
        self.draw_preview()

    # ---------------- 缩略图 ----------------
    def draw_preview(self):
        c = self.canvas
        c.delete("all")
        s = self.selected_scheme()
        if not s:
            c.create_text(c.winfo_width() // 2, c.winfo_height() // 2,
                          text="选择一个方案查看缩略图", fill=Palette.MUTED,
                          font=self.theme.font(9))
            return
        mons = [Monitor.from_dict(d) for d in s.get("monitors", [])]
        if not mons:
            return
        v = s.get("virtual") or {}
        vl = v.get("left", min(m.left for m in mons))
        vt = v.get("top", min(m.top for m in mons))
        vr = v.get("right", max(m.right for m in mons))
        vb = v.get("bottom", max(m.bottom for m in mons))
        vw, vh = max(1, vr - vl), max(1, vb - vt)

        cw, ch = c.winfo_width(), c.winfo_height()
        if cw < 10:
            return
        pad = self.theme.px(8)
        scale = min((cw - pad * 2) / vw, (ch - pad * 2) / vh)
        ox = pad + ((cw - pad * 2) - vw * scale) / 2
        oy = pad + ((ch - pad * 2) - vh * scale) / 2

        colors = MONITOR_COLORS
        for i, m in enumerate(mons):
            x0 = ox + (m.left - vl) * scale
            y0 = oy + (m.top - vt) * scale
            x1 = ox + (m.right - vl) * scale
            y1 = oy + (m.bottom - vt) * scale
            c.create_rectangle(x0, y0, x1, y1, outline=colors[i % len(colors)],
                               width=max(1, self.theme.px(1)), fill="#20242c")
            c.create_text((x0 + x1) / 2, y1 - self.theme.px(8),
                          text="屏%d  %d%%" % (i + 1, int(round(m.scale * 100))),
                          fill=colors[i % len(colors)], font=self.theme.font(8))

        r = max(1, self.theme.px(1))
        icons = s.get("icons", [])
        limit = 1500
        step = max(1, (len(icons) + limit - 1) // limit)
        drawn = 0
        for i, rec in enumerate(icons):
            if i % step:
                continue
            x = ox + (rec.get("x", 0) - vl) * scale
            y = oy + (rec.get("y", 0) - vt) * scale
            mi = _safe_int(rec.get("mon"), 0)
            col = colors[mi % len(colors)] if mi >= 0 else Palette.MUTED
            c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")
            drawn += 1
        if step > 1:
            c.create_text(cw - 8, 6, anchor="ne",
                          text="缩略图按 1/%d 采样（共 %d 个图标）" % (step, len(icons)),
                          fill=Palette.MUTED, font=self.theme.font(8))

    # ---------------- 操作：记录 ----------------
    @safe_action
    def do_capture(self):
        if not self.scan(force=True):
            messagebox.showerror("无法读取桌面",
                                 self.status.get("error") or "读取桌面图标失败。", parent=self.root)
            return
        default = "布局 %s" % datetime.now().strftime("%m-%d %H:%M")
        if self.status["icons"] == 0:
            if not messagebox.askyesno("桌面上没有图标",
                                       "当前没有扫描到任何桌面图标（可能已被隐藏或列表正在重建）。\n"
                                       "仍要保存一份空布局吗？", parent=self.root):
                return
        dlg = NameDialog(self.root, self.theme, "记录当前布局",
                         "为这份布局起个名字（例如：工作、游戏、双屏办公）", default)
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        try:
            scheme = capture_layout(dlg.result)
            self.store.add(scheme)
            self.reload_schemes()
            self.tree.selection_set(scheme["id"])
            self.logmsg("已保存方案「%s」，共 %d 个图标 / %d 台显示器。"
                        % (scheme["name"], len(scheme["icons"]), len(scheme["monitors"])), "ok")
        except DesktopError as exc:
            messagebox.showerror("记录失败", str(exc), parent=self.root)
            self.logmsg("记录失败：%s" % str(exc).replace("\n", " "), "err")

    @safe_action
    def do_update(self):
        s = self.selected_scheme()
        if not s:
            messagebox.showinfo("未选择方案", "请先在左侧选择一个方案。", parent=self.root)
            return
        if not messagebox.askyesno("更新方案",
                                   "用当前桌面布局覆盖方案「%s」？\n此操作会替换该方案已记录的位置。"
                                   % s.get("name"), parent=self.root):
            return
        try:
            fresh = capture_layout(s.get("name"))
            self.store.update_snapshot(s["id"], fresh)
            self.reload_schemes()
            self.tree.selection_set(s["id"])
            self.logmsg("方案「%s」已更新为当前布局。" % s.get("name"), "ok")
        except DesktopError as exc:
            messagebox.showerror("更新失败", str(exc), parent=self.root)

    @safe_action
    def do_rename(self):
        s = self.selected_scheme()
        if not s:
            messagebox.showinfo("未选择方案", "请先在左侧选择一个方案。", parent=self.root)
            return
        dlg = NameDialog(self.root, self.theme, "重命名方案", "新的方案名称", s.get("name", ""))
        self.root.wait_window(dlg)
        if dlg.result:
            self.store.rename(s["id"], dlg.result)
            self.reload_schemes()
            self.tree.selection_set(s["id"])
            self.logmsg("方案已重命名为「%s」。" % dlg.result)

    @safe_action
    def do_delete(self):
        s = self.selected_scheme()
        if not s:
            messagebox.showinfo("未选择方案", "请先在左侧选择一个方案。", parent=self.root)
            return
        if not messagebox.askyesno("删除方案",
                                   "确定删除方案「%s」吗？\n\n此操作不可撤销（不影响桌面图标本身）。"
                                   % s.get("name"), icon="warning", parent=self.root):
            return
        self.store.remove(s["id"])
        self.reload_schemes()
        self._on_select_scheme()
        self.logmsg("已删除方案「%s」。" % s.get("name"), "warn")

    @safe_action
    def do_export(self):
        s = self.selected_scheme()
        if not s:
            messagebox.showinfo("未选择方案", "请先在左侧选择一个方案。", parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title="导出方案", defaultextension=".json",
            initialfile="%s.json" % s.get("name", "layout"),
            filetypes=[("布局方案", "*.json"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            self.store.export_scheme(s["id"], path)
            self.logmsg("已导出到 %s" % path, "ok")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc), parent=self.root)

    @safe_action
    def do_import(self):
        path = filedialog.askopenfilename(parent=self.root, title="导入方案",
                                          filetypes=[("布局方案", "*.json"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            n = self.store.import_file(path)
            self.reload_schemes()
            self.logmsg("已导入 %d 个方案。" % n, "ok")
            if n == 0:
                messagebox.showwarning("没有导入内容", "文件中未找到有效方案。", parent=self.root)
        except Exception as exc:
            messagebox.showerror("导入失败", "无法解析该文件：\n%s" % exc, parent=self.root)

    # ---------------- 操作：恢复 ----------------
    @safe_action
    def do_restore(self, scheme=None):
        s = scheme or self.selected_scheme()
        if not s:
            messagebox.showinfo("未选择方案", "请先在左侧选择一个方案。", parent=self.root)
            return
        if not self.scan(force=True):
            messagebox.showerror("无法读取桌面",
                                 self.status.get("error") or "读取桌面图标失败。", parent=self.root)
            return
        flags = self.status["flags"]
        if not flags.get("icons_visible", True):
            messagebox.showinfo("桌面图标已隐藏",
                                "当前桌面图标处于隐藏状态，无法还原位置。\n"
                                "请先点击「恢复显示图标」再重试。", parent=self.root)
            return

        if flags.get("auto_arrange"):
            ans = messagebox.askyesnocancel(
                "自动排列图标已开启",
                "系统当前开启了“自动排列图标”，它会强制重排图标，导致恢复无效。\n\n"
                "是：尝试自动关闭（仅本次会话）后继续\n"
                "否：仍然尝试恢复（可能失败）\n"
                "取消：放弃本次操作",
                icon="warning", parent=self.root)
            if ans is None:
                return
            if ans:
                ok, msg = self.desktop.disable_auto_arrange()
                self.logmsg(msg.replace("\n", " "), "ok" if ok else "err")
                if not ok:
                    messagebox.showwarning("无法自动关闭", msg, parent=self.root)
                    return
                self.scan(force=True)

        extra = ""
        if flags.get("snap_to_grid"):
            extra = "\n\n提示：已开启“对齐到网格”，图标会吸附到网格点，位置可能有几像素偏差。"
        rec_flags = s.get("flags") or {}
        if rec_flags:
            rec_bad = []
            if rec_flags.get("auto_arrange"):
                rec_bad.append("自动排列图标")
            if rec_flags.get("snap_to_grid"):
                rec_bad.append("对齐到网格")
            if rec_bad:
                extra += ("\n\n注意：该方案记录时开启了「%s」，"
                          "若当时位置被系统重排，还原可能不准确。" % "、".join(rec_bad))
        if not messagebox.askyesno(
                "恢复布局",
                "将把桌面图标按方案「%s」重新排列（共 %d 个图标）。\n\n"
                "当前布局会先自动备份，可用「撤销上次恢复」回退。%s\n\n确定继续吗？"
                % (s.get("name"), len(s.get("icons", [])), extra), parent=self.root):
            return

        # 1) 备份当前布局
        try:
            # 复用本轮 do_restore 已扫描的数据，少一次完整跨进程扫描
            backup = scheme_from_scan(
                "恢复前的布局", self.status["monitors"], self._scan_origin,
                self._scan_cache, self.status["flags"],
                self.desktop.spacing() if self.desktop else (96, 96),
                note="自动备份")
            self.store.set_undo(backup)
        except Exception as exc:
            if not messagebox.askyesno("备份失败",
                                       "无法备份当前布局（%s）。\n仍要继续恢复吗？" % exc,
                                       icon="warning", parent=self.root):
                return

        # 2) 执行
        try:
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
            result = execute_restore(s, progress=lambda m: self.logmsg(m))
        except DesktopError as exc:
            self.root.configure(cursor="")
            messagebox.showerror("恢复失败", str(exc), parent=self.root)
            self.logmsg("恢复失败：%s" % str(exc).replace("\n", " "), "err")
            return
        except Exception as exc:
            self.root.configure(cursor="")
            messagebox.showerror("恢复失败", "发生未预期的错误：\n%s" % exc, parent=self.root)
            return
        finally:
            self.root.configure(cursor="")

        # 3) 汇报
        parts = ["已还原 %d/%d 个图标" % (result["exact"] + result["snapped"], result["total"])]
        if result["snapped"]:
            parts.append("%d 个吸附到网格（最大偏差 %dpx）" % (result["snapped"], result["max_dev"]))
        if result.get("skipped"):
            parts.append("%d 个因列表重建被跳过" % result["skipped"])
        if result["failed"]:
            parts.append("%d 个未能就位" % result["failed"])
        if result["remapped"]:
            parts.append("%d 个按新屏幕参数换算" % result["remapped"])
        if result["missing"]:
            parts.append("%d 个图标已不存在" % len(result["missing"]))
        if result["extra"]:
            parts.append("%d 个新增图标保持原位" % len(result["extra"]))
        summary = "；".join(parts)
        self.logmsg(summary, "ok" if not result["failed"] else "warn")
        self._last_scan = 0
        self.scan(force=True)
        self.btn_undo.configure(state="normal")

        if result["failed"]:
            messagebox.showwarning(
                "部分图标未能还原",
                "%s\n\n可能原因：\n"
                "  · “自动排列图标”处于开启状态\n"
                "  · 有图标正在被拖动或资源管理器繁忙\n\n"
                "建议关闭“自动排列图标”后重试。" % summary, parent=self.root)
        elif result["missing"]:
            messagebox.showinfo("恢复完成", "%s\n\n以下图标在桌面上已找不到，已跳过：\n%s"
                                % (summary, "、".join(result["missing"][:8])
                                   + ("…" if len(result["missing"]) > 8 else "")),
                                parent=self.root)
        else:
            self._toast("恢复完成：" + summary)

    @safe_action
    def do_undo(self):
        snap = self.store.undo
        if not snap:
            messagebox.showinfo("无可撤销内容", "还没有可撤销的恢复操作。", parent=self.root)
            return
        if not messagebox.askyesno("撤销上次恢复",
                                   "将把桌面图标还原到上一次恢复之前的位置。\n继续吗？",
                                   parent=self.root):
            return
        try:
            result = execute_restore(snap)
            self.logmsg("已撤销：还原 %d 个图标。"
                        % (result["exact"] + result["snapped"]), "ok")
            self.store.clear_undo()
            self.btn_undo.configure(state="disabled")
            self._last_scan = 0
            self.scan(force=True)
            self._toast("已撤销上次恢复")
        except Exception as exc:
            messagebox.showerror("撤销失败", str(exc), parent=self.root)

    # ---------------- 操作：隐藏 / 显示 ----------------
    @safe_action
    def do_hide_icons(self):
        if not messagebox.askyesno(
                "隐藏桌面图标",
                "将隐藏桌面上的全部图标，桌面会变得干净。\n\n"
                "图标不会被删除，随时可以点击「恢复显示图标」还原。\n\n确定继续吗？",
                parent=self.root):
            return
        self._toggle_icons(False)

    @safe_action
    def do_show_icons(self):
        self._toggle_icons(True)

    def _toggle_icons(self, visible: bool):
        try:
            self.desktop = self.desktop or Desktop()
            ok, msg = self.desktop.set_icons_visible(visible)
        except DesktopError as exc:
            messagebox.showerror("操作失败", str(exc), parent=self.root)
            self.logmsg("切换图标显示失败：%s" % str(exc).replace("\n", " "), "err")
            return
        except Exception as exc:
            messagebox.showerror("操作失败", "发生未预期的错误：\n%s" % exc, parent=self.root)
            return
        self.logmsg(msg.replace("\n", " "), "ok" if ok else "err")
        if not ok:
            messagebox.showwarning("操作未生效", msg, parent=self.root)
        self._last_scan = 0
        self.scan(force=True)

    # ---------------- 帮助 ----------------
    @safe_action
    def show_help(self):
        t = self.theme
        win = tk.Toplevel(self.root)
        win.title("使用说明")
        win.configure(bg=Palette.PANEL)
        win.transient(self.root)
        txt = tk.Text(win, bg=Palette.PANEL, fg=Palette.TEXT, bd=0, wrap="word",
                      padx=t.px(18), pady=t.px(16), font=t.font(10), width=62, height=20,
                      highlightthickness=0)
        txt.pack(fill="both", expand=True)
        txt.tag_configure("h", foreground=Palette.ACCENT, font=t.font(11, True),
                          spacing1=t.px(8), spacing3=t.px(4))
        txt.tag_configure("b", font=t.font(10, True))
        txt.tag_configure("w", foreground=Palette.WARN)

        def add(text, tag=None):
            txt.insert("end", text, tag or ())

        add("快捷键\n", "h")
        add("F5 刷新扫描 · Ctrl+N 记录当前布局 · Ctrl+Z 撤销上次恢复 · Delete 删除选中方案\n\n")
        add("基本用法\n", "h")
        add("1. 摆好桌面图标后，点「＋ 记录当前布局」并命名，即生成一份备份。\n"
            "2. 需要还原时，在左侧选中方案，点「一键恢复此方案」。\n"
            "3. 「一键隐藏图标」让桌面瞬间干净，「恢复显示图标」随时还原。\n"
            "4. 每次恢复前会自动备份当前布局，误操作可点「撤销上次恢复」。\n")
        add("多显示器与缩放\n", "h")
        add("程序会记录每台显示器的硬件标识、分辨率与缩放比例，并按“相对位置”换算。\n"
            "· 分辨率 / 缩放 / 显示器排列顺序变化后，图标仍会落到各自屏幕的相对位置。\n"
            "· 某台显示器被拔掉时，它上面的图标会按相对位置转移到主屏，不会跑到屏幕外。\n")
        add("常见问题\n", "h")
        add("· 恢复后位置没变化：检查是否开启了“自动排列图标”（右键桌面 → 查看）。\n"
            "· 位置有几像素偏差：这是“对齐到网格”造成的，属正常现象。\n"
            "· 提示权限不足：右键程序 → 以管理员身份运行。\n"
            "· 图标名带“- 快捷方式”：这是系统显示名，程序按名称匹配，重名图标按顺序处理。\n", None)
        add("注意\n", "h")
        add("· 本程序只读写图标位置，不会删除、移动任何文件。\n"
            "· 方案保存在 %%APPDATA%%\\DesktopIconLayoutManager\\layouts.json，"
            "可用「导出」备份；命令行 `--diagnose` 可直接打印实际路径。\n", "w")
        add("· 命令行 `--logic-selftest` 可运行不依赖桌面的核心算法自检。\n", "w")
        txt.configure(state="disabled")
        ttk.Button(win, text="关闭", style="Ghost.TButton",
                   command=win.destroy).pack(pady=(0, t.px(14)), padx=t.px(18), fill="x")
        win.update_idletasks()
        w, h = t.px(620), t.px(490)
        px = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 3
        win.geometry("%dx%d+%d+%d" % (w, h, max(0, px), max(0, py)))
        apply_dark_titlebar(win)

    def _toast(self, text: str):
        """在标题下方闪一条绿色提示。"""
        self.banner_var.set("✓ " + text)
        self.banner_lbl.configure(fg=Palette.OK)

    def on_close(self):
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
        self.root.destroy()


# =============================================================================
# 10. 入口
# =============================================================================
def logic_selftest() -> int:
    """纯逻辑自检：不依赖 Windows 桌面，可在任意平台运行的核心算法回归。"""
    checks = []

    def ck(cond, label):
        checks.append((bool(cond), label))

    m1 = Monitor(device=r"\\.\DISPLAY1", device_id=r"MONITOR\AAA\1",
                 primary=True, left=0, top=0, right=1920, bottom=1080, dpi=96)
    m2 = Monitor(device=r"\\.\DISPLAY2", device_id=r"MONITOR\BBB\1",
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
    m1_new = Monitor(device=r"\\.\DISPLAY1", device_id=r"MONITOR\AAA\1",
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

    # F：真正的贪心陷阱。分数矩阵：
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

    # J：安全整数转换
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
    bad = [label for ok, label in checks if not ok]
    for ok, label in checks:
        print("  %s %s" % ("OK " if ok else "FAIL", label))
    if bad:
        print("纯逻辑自检失败：%d 项" % len(bad))
        return 1
    print("纯逻辑自检通过：%d 项" % len(checks))
    return 0


def selftest() -> int:
    """无界面自检：扫描桌面图标与显示器信息。"""
    print("%s v%s 自检" % (APP_NAME, APP_VERSION))
    print("DPI 感知模式:", enable_dpi_awareness())
    print("系统 DPI:", system_dpi())
    try:
        mons = enum_monitors()
        for i, m in enumerate(mons):
            print("  显示器%d: %s | %s | %dx%d | %d dpi | %s"
                  % (i + 1, m.device, "主屏" if m.primary else "扩展",
                     m.width, m.height, m.dpi, m.device_id))
        d = Desktop()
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
        print("自检通过 ✓")
        return 0
    except DesktopError as exc:
        print("自检失败:", exc)
        return 1


def main() -> int:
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
        return selftest()
    if tk is None:
        print("当前 Python 缺少 tkinter 组件，无法显示界面。\n"
              "请安装完整版 Python（python.org 官方安装包默认包含 tkinter）。")
        return 1
    try:
        root = tk.Tk()
    except Exception as exc:
        print("无法创建窗口：%s" % exc)
        return 1
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
