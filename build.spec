# PyInstaller spec for yt-mp3-analyzer.  Run with:
#     pyinstaller --noconfirm build.spec
#
# On Windows we ship a single-file binary that bundles ffmpeg.exe next to
# itself so end users do not need ffmpeg in PATH.

# pylint: disable=undefined-variable
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


block_cipher = None


# ----------------------------------------------------------------- ffmpeg bundle
ffmpeg_extra_binaries = []
ffmpeg_path = os.environ.get("FFMPEG_BINARY")
if ffmpeg_path and Path(ffmpeg_path).exists():
    # The second tuple element is the destination *folder* inside the bundle.
    ffmpeg_extra_binaries.append((ffmpeg_path, "."))
    ffprobe_candidate = Path(ffmpeg_path).with_name("ffprobe.exe")
    if ffprobe_candidate.exists():
        ffmpeg_extra_binaries.append((str(ffprobe_candidate), "."))


# ----------------------------------------------------- librosa / numba data files
hiddenimports = []
hiddenimports += collect_submodules("librosa")
hiddenimports += collect_submodules("audioread")
hiddenimports += collect_submodules("soundfile")
hiddenimports += collect_submodules("yt_dlp")

datas = []
datas += collect_data_files("librosa")
datas += collect_data_files("customtkinter")


a = Analysis(
    ["app/__main__.py"],
    pathex=[os.getcwd()],
    binaries=ffmpeg_extra_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "tests"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="yt-mp3-analyzer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # GUI app — no console window on Windows
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
