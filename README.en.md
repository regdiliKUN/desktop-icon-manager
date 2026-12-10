[简体中文](README.md) | **English** | [日本語](README.ja.md)

# Desktop Icon Layout Manager

A Windows tool, running purely locally, that backs up and restores your desktop icon layout. It records icon positions on every monitor and restores them in one click at any time; it can also hide/show desktop icons in one click.

> **Note:** the program's interface is currently in **Chinese**.

> Current version: **v1.3.0** (refined over 64 iterations)

![Screenshot](screenshot.png)

## Features

- Supports Windows 10 / 11, multiple monitors and mixed scaling (100% / 125% / 150% / 200% …)
- Save, rename, update, delete, import and export multiple layout schemes
- Restore a layout in one click, with an automatic backup before restoring and undo support
- Hide/show desktop icons in one click, without deleting or moving any files
- Monitor thumbnails and icon details, colour-coded per monitor
- Runs purely locally: no network, no telemetry
- Portable, no installation; a single-file EXE is provided

## Quick start

### Use the prebuilt package (recommended)

After downloading or cloning this repository, run:

```text
release/1.3.0/desktop-icon-manager-1.3.0-win-x64/DesktopIconManager.exe
```

If Windows SmartScreen appears on first run, choose **More info → Run anyway**. The program is not code-signed.

### Run from source

Requires Python 3.9+ (the official installer includes tkinter):

```bash
python desktop_icon_manager.py
```

Command-line options:

```bash
python desktop_icon_manager.py --version
python desktop_icon_manager.py --help
python desktop_icon_manager.py --diagnose
python desktop_icon_manager.py --selftest
python desktop_icon_manager.py --logic-selftest
```

`--logic-selftest` doesn't depend on a real desktop environment and runs 21 core-logic regression checks offline.

### Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `F5` | Rescan |
| `Ctrl+N` | Record current layout |
| `Ctrl+Z` | Undo last restore |
| `Delete` | Delete selected scheme |

Shortcuts are not intercepted inside text boxes, so native editing behaviour is kept.

## Documentation (Chinese)

- [使用说明.md](使用说明.md) — full user guide and how multiple monitors are handled
- [迭代记录.md](迭代记录.md) — rounds 1–24
- [迭代记录_第二批.md](迭代记录_第二批.md) — rounds 25–44
- [迭代记录_第三批.md](迭代记录_第三批.md) — rounds 45–64
- [release/README.md](release/README.md) — release package layout and verification

## Project structure

```text
desktop_icon_manager.py     # main program v1.3.0
dev/make_lnk.py             # desktop shortcut generator script
使用说明.md                  # user guide
迭代记录*.md                 # round-by-round iteration records, 64 rounds in three batches
_baseline*/                  # iteration baselines for each batch
_iterations*/                # per-round source snapshots
_patches/                    # reproducible patch drivers
release/                     # Windows x64 release package and checksum list
```

`dist/` is the local PyInstaller build output and is in `.gitignore`; public release packages go in `release/`.

## Main improvements in v1.3.0 over the initial version

- **Correctness**: fixed misdetection of auto-arrange state, inconsistent hidden-icon state, wrong client-area coordinate origin, locally optimal multi-monitor matching, and index invalidation when Explorer rebuilds its list
- **Completeness**: added scheme structure validation, JSON depth/size/duplicate-id checks, retries for locked files, ASCII/UNC path validation
- **Edge cases**: icon count limits, remote memory bounds checks, PID validation, empty-monitor handling, ownership of icons in gaps, UI state refresh with no monitors
- **Performance**: lightweight scans, cache reuse, de-duplicated redraws, adaptive waits, reused undo backup snapshots
- **Maintainability**: extracted unified entry points such as `safe_action`, `primary_index`, `scheme_from_scan`, `match_monitors`
- **Reproducibility**: all three batches keep baselines, unique-hit patch drivers and per-round snapshots, so everything can be rebuilt from the baseline in one step

## License

GNU AGPL-3.0 License, see [LICENSE](LICENSE).
