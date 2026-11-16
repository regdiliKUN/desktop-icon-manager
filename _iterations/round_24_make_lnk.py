#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build a Windows .lnk (Shell Link) shortcut WITHOUT COM / WScript.Shell.
Pure stdlib, implements MS-SHLLINK for a file target.

Strategy: clone the "file entry" shell-item templates from a REAL working .lnk
found on the Desktop (exact bytes, no hand transcription), then swap in our
path component names and resize. This yields a full LinkTargetIDList that the
Windows shell resolves and launches. LinkInfo.LocalBasePath is the backup.
"""
import struct
import os
import winreg

# {00021401-0000-0000-C000-000000000046}
LINK_CLSID = bytes([0x01, 0x14, 0x02, 0x00,
                    0x00, 0x00, 0x00, 0x00,
                    0xC0, 0x00, 0x00, 0x00,
                    0x00, 0x00, 0x00, 0x46])

# My Computer / Desktop root namespace item
MY_COMPUTER_ITEM = bytes.fromhex("14001f50e04fd020ea3a6910a2d808002b30309d")  # 20 bytes


def _real_desktop() -> str:
    """Resolve the user's actual (possibly relocated) Desktop folder.

    The authoritative value lives in HKCU\\...\\Explorer\\User Shell Folders\\Desktop
    (this honours a Desktop that was moved to another drive). Falls back to
    %USERPROFILE%\\Desktop, then D:\\Desktop.
    """
    path = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                            r"\User Shell Folders") as k:
            path, _ = winreg.QueryValueEx(k, "Desktop")
    except OSError:
        path = None
    if path:
        path = os.path.expandvars(path)
    if not path or not os.path.isdir(path):
        cand = os.path.join(os.path.expanduser("~"), "Desktop")
        path = cand if os.path.isdir(cand) else r"D:\Desktop"
    return path


def _ascii_runs(b: bytes):
    runs = []
    i = 0
    n = len(b)
    while i < n:
        if 0x20 <= b[i] <= 0x7e:
            j = i
            while j < n and 0x20 <= b[j] <= 0x7e:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def _utf16_runs(b: bytes):
    runs = []
    i = 0
    n = len(b) - 1
    while i < n:
        if 0x20 <= b[i] <= 0x7e and b[i + 1] == 0x00:
            j = i
            while j < n and 0x20 <= b[j] <= 0x7e and b[j + 1] == 0x00:
                j += 2
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def _extract_name(item: bytes):
    """Return (ascii_name, utf16_name) for a file-entry shell item."""
    aruns = sorted(_ascii_runs(item), key=lambda r: r[1] - r[0], reverse=True)
    uruns = sorted(_utf16_runs(item), key=lambda r: r[1] - r[0], reverse=True)
    a_name = item[aruns[0][0]: aruns[0][1]].decode("ascii") if aruns else ""
    u_bytes = item[uruns[0][0]: uruns[0][1]]
    u_name = u_bytes.decode("utf-16-le") if uruns else ""
    return a_name, u_name


def _swap_name(template: bytes, new: str) -> bytes:
    a_old, u_old = _extract_name(template)
    b = template
    b = b.replace((a_old + "\x00").encode("ascii"),
                  (new + "\x00").encode("ascii"), 1)
    b = b.replace((u_old + "\x00").encode("utf-16-le"),
                  (new + "\x00").encode("utf-16-le"), 1)
    return struct.pack("<H", len(b)) + b[2:]


def _drive_item(letter: str) -> bytes:
    body = bytes([0x19, 0x00, 0x2f]) + (letter + ":\\").encode("ascii") + b"\x00"
    body = body + b"\x00" * (25 - len(body))
    return body


def _parse_idlist_items(data: bytes, idlist_off: int, idlist_size: int):
    items = []
    off = idlist_off + 2  # skip IDListSize field
    end = idlist_off + 2 + idlist_size
    while off < end - 1:
        size = struct.unpack_from("<H", data, off)[0]
        if size == 0:
            break
        items.append(data[off: off + size])
        off += size
    return items


def _load_templates():
    """Extract a directory-item and file-item template from a real .lnk."""
    desktop = _real_desktop()
    candidates = ["Adobe Illustrator 2023.lnk", "Adobe Photoshop 2023.lnk",
                  "本地AI控制台.lnk", "启动本地AI.lnk", "Oopz.lnk"]
    ref = None
    for c in candidates:
        p = os.path.join(desktop, c)
        if os.path.exists(p):
            ref = p
            break
    if ref is None:
        lnks = [f for f in os.listdir(desktop) if f.lower().endswith(".lnk")]
        if lnks:
            ref = os.path.join(desktop, lnks[0])
    if ref is None:
        raise RuntimeError("no reference .lnk found on desktop to clone templates")
    with open(ref, "rb") as f:
        data = f.read(4096)
    flags = struct.unpack_from("<I", data, 20)[0]
    assert flags & 0x01, "reference .lnk lacks LinkTargetIDList"
    idlist_size = struct.unpack_from("<H", data, 0x4C)[0]
    items = _parse_idlist_items(data, 0x4C, idlist_size)
    dir_tmpl = file_tmpl = None
    for it in items:
        if len(it) < 4:
            continue
        typ = struct.unpack_from("<H", it, 2)[0]
        if typ == 0x31 and dir_tmpl is None:
            dir_tmpl = it
        elif typ == 0x32 and file_tmpl is None:
            file_tmpl = it
    # fallback: if no 0x32, use a 0x31 as file template too
    if file_tmpl is None:
        file_tmpl = dir_tmpl
    if dir_tmpl is None:
        raise RuntimeError("could not extract shell-item templates")
    return dir_tmpl, file_tmpl


def build_idlist(target: str) -> bytes:
    t = target.replace("/", "\\")
    if len(t) < 4 or t[1] != ":" or not t[0].isalpha():
        raise ValueError("目标必须是本地绝对路径（如 I:\\app.exe），不支持 UNC 或相对路径: %s" % target)
    drive = t[0].upper()
    parts = [p for p in t[3:].split("\\") if p]  # folders..., file
    if not parts:
        raise ValueError("目标路径缺少文件名: %s" % target)
    dir_tmpl, file_tmpl = _load_templates()
    items = [MY_COMPUTER_ITEM, _drive_item(drive)]
    for p in parts[:-1]:
        items.append(_swap_name(dir_tmpl, p))
    items.append(_swap_name(file_tmpl, parts[-1]))
    blob = b"".join(items) + b"\x00\x00"
    return struct.pack("<H", len(blob)) + blob


def _str_item_unicode(s: str) -> bytes:
    data = s.encode("utf-16-le") + b"\x00\x00"
    return struct.pack("<H", len(s) + 1) + data


def build_lnk(target, workdir, name, icon_path, icon_index=0) -> bytes:
    link_flags = (0x01 | 0x02 | 0x04 | 0x10 | 0x40 | 0x80)
    header = struct.pack("<I", 0x4C)
    header += LINK_CLSID
    header += struct.pack("<I", link_flags)
    header += struct.pack("<I", 0x20)
    header += b"\x00" * 8 + b"\x00" * 8 + b"\x00" * 8
    header += struct.pack("<I", 0)
    header += struct.pack("<I", icon_index)
    header += struct.pack("<I", 1)
    header += struct.pack("<H", 0) + struct.pack("<H", 0)
    header += struct.pack("<I", 0) + struct.pack("<I", 0)
    assert len(header) == 0x4C, len(header)

    idlist = build_idlist(target)

    volume_id = struct.pack("<I", 0x10) + struct.pack("<I", 3) + \
        struct.pack("<I", 0) + struct.pack("<I", 0x10)
    # Shell Link 的 LocalBasePath 以 ANSI 写入，非 ASCII 路径无法正确解析。
    norm = target.replace("/", "\\")
    try:
        local_base_path = norm.encode("ascii") + b"\x00"
    except UnicodeEncodeError:
        raise ValueError("目标路径含非 ASCII 字符，无法写入 LocalBasePath: %s" % target)
    li_hdr = 0x1C
    vid_off = li_hdr
    lbp_off = li_hdr + len(volume_id)
    linkinfo = struct.pack("<I", 0)
    linkinfo += struct.pack("<I", li_hdr)
    linkinfo += struct.pack("<I", 0x01)
    linkinfo += struct.pack("<I", vid_off)
    linkinfo += struct.pack("<I", lbp_off)
    linkinfo += struct.pack("<I", 0)
    linkinfo += struct.pack("<I", 0)
    linkinfo += volume_id
    linkinfo += local_base_path
    linkinfo = struct.pack("<I", len(linkinfo)) + linkinfo[4:]

    body = header + idlist + linkinfo
    body += _str_item_unicode(name)
    body += _str_item_unicode(workdir)
    body += _str_item_unicode(icon_path)
    return body


def validate_lnk(data: bytes) -> None:
    assert data[:4] == struct.pack("<I", 0x4C)
    assert data[4:20] == LINK_CLSID
    flags = struct.unpack_from("<I", data, 20)[0]
    print("LinkFlags = 0x%02X" % flags)
    assert flags & 0x01 and flags & 0x02
    idlist_size = struct.unpack_from("<H", data, 0x4C)[0]
    print("IDListSize =", idlist_size)
    li_off = 0x4C + 2 + idlist_size
    li_size = struct.unpack_from("<I", data, li_off)[0]
    li_hdr = struct.unpack_from("<I", data, li_off + 4)[0]
    print("LinkInfoSize = %d, HeaderSize = %d" % (li_size, li_hdr))
    assert li_hdr == 0x1C
    lbp = data[li_off + struct.unpack_from("<I", data, li_off + 16)[0]:
              data.index(b"\x00", li_off + struct.unpack_from("<I", data, li_off + 16)[0])].decode("ascii")
    print("LocalBasePath =", lbp)
    assert lbp
    pos = li_off + li_size
    for label in ("NAME", "WORKING_DIR", "ICON_LOCATION"):
        cnt = struct.unpack_from("<H", data, pos)[0]
        s = data[pos + 2: pos + 2 + cnt * 2].decode("utf-16-le")
        print("%s = %r" % (label, s))
        pos += 2 + cnt * 2
    assert pos == len(data), "trailing %d" % (len(data) - pos)
    print("VALIDATION OK (%d bytes)" % len(data))


def main():
    project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exe = os.path.join(project, "dist", "DesktopIconManager.exe")
    assert os.path.exists(exe), exe
    desktop = _real_desktop()
    out = os.path.join(desktop, "桌面图标布局管理器.lnk")
    print("Target desktop:", desktop)
    try:
        blob = build_lnk(exe, os.path.dirname(exe), "桌面图标布局管理器", exe, 0)
    except (ValueError, UnicodeEncodeError) as exc:
        raise SystemExit("无法生成快捷方式：%s" % exc)
    validate_lnk(blob)
    with open(out, "wb") as f:
        f.write(blob)
    print("WROTE", out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
