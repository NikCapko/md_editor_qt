#!/usr/bin/env python3
"""Сборка автономных бинарников Markdown Editor через PyInstaller.

Скрипт собирает приложение под текущую ОС:
  macOS   — dist/MDEditor.app
  Windows — dist/MDEditor/MDEditor.exe
  Linux   — dist/MDEditor/MDEditor

Примеры:
    python build.py              # сборка (onedir)
    python build.py --onefile    # один исполняемый файл
    python build.py --no-clean   # не очищать кэш PyInstaller

Перед сборкой установите зависимости:
    python -m pip install -r requirements.txt -r requirements-build.txt
"""

from __future__ import annotations

import argparse
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
APP_NAME = "MDEditor"
BUNDLE_ID = "com.paralline.mdeditor"
ICON_PNG = ROOT / "icon" / "mdeditor.png"


def _fail(message: str) -> None:
    print(f"Ошибка: {message}", file=sys.stderr)
    raise SystemExit(1)


def _check_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        _fail(
            "PyInstaller не установлен. Установите зависимости для сборки:\n"
            f"  {sys.executable} -m pip install -r requirements-build.txt"
        )


def _make_macos_icon() -> Path | None:
    """Сгенерировать .icns из icon/mdeditor.png (sips + iconutil)."""
    existing = ROOT / "icon" / f"{APP_NAME}.icns"
    if existing.exists():
        return existing

    if not ICON_PNG.exists():
        return None
    if shutil.which("sips") is None or shutil.which("iconutil") is None:
        print("Предупреждение: sips/iconutil не найдены, иконка не будет встроена.")
        return None

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    iconset = BUILD_DIR / f"{APP_NAME}.iconset"
    if iconset.exists():
        shutil.rmtree(iconset)
    iconset.mkdir()

    # iconutil ожидает имена вида icon_<N>x<N>[@2x].png
    for base in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            side = base * scale
            out = iconset / f"icon_{base}x{base}{suffix}.png"
            subprocess.run(
                ["sips", "-z", str(side), str(side), str(ICON_PNG), "--out", str(out)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    icns = BUILD_DIR / f"{APP_NAME}.icns"
    subprocess.run(
        ["iconutil", "-c", "icns", str(iconset), "-o", str(icns)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    shutil.rmtree(iconset, ignore_errors=True)
    return icns


def _configure_macos_bundle(app_path: Path) -> None:
    """Прописать ассоциацию .md в Info.plist и обновить подпись."""
    plist_path = app_path / "Contents" / "Info.plist"
    if not plist_path.exists():
        return

    with plist_path.open("rb") as f:
        info = plistlib.load(f)

    info["CFBundleDocumentTypes"] = [
        {
            "CFBundleTypeName": "Markdown document",
            "CFBundleTypeRole": "Editor",
            "LSHandlerRank": "Alternate",
            "CFBundleTypeExtensions": ["md", "markdown"],
            "LSItemContentTypes": ["net.daringfireball.markdown"],
        }
    ]

    with plist_path.open("wb") as f:
        plistlib.dump(info, f)

    if shutil.which("codesign") is None:
        return
    result = subprocess.run(
        ["codesign", "--force", "--deep", "--sign", "-", str(app_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode == 0:
        print("Info.plist обновлён, приложение подписано (ad-hoc).")
    else:
        print("Предупреждение: не удалось повторно подписать приложение.")


def _pyinstaller_command(onefile: bool, clean: bool) -> list[str]:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name",
        APP_NAME,
    ]
    if clean:
        cmd.append("--clean")
    if onefile:
        cmd.append("--onefile")

    if sys.platform == "darwin":
        icon = _make_macos_icon()
        if icon is not None:
            cmd += ["--icon", str(icon)]
        cmd += ["--osx-bundle-identifier", BUNDLE_ID]
    elif sys.platform.startswith("win"):
        ico = ROOT / "icon" / "mdeditor.ico"
        if ico.exists():
            cmd += ["--icon", str(ico)]

    cmd.append(str(ROOT / "editor.py"))
    return cmd


def main() -> None:
    parser = argparse.ArgumentParser(description="Сборка Markdown Editor")
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="упаковать всё в один исполняемый файл (медленнее запуск)",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="не очищать кэш PyInstaller перед сборкой",
    )
    args = parser.parse_args()

    _check_pyinstaller()

    cmd = _pyinstaller_command(args.onefile, not args.no_clean)
    print("Сборка:", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        _fail(f"PyInstaller завершился с кодом {result.returncode}")

    if sys.platform == "darwin":
        target = ROOT / "dist" / f"{APP_NAME}.app"
        _configure_macos_bundle(target)
    elif sys.platform.startswith("win"):
        target = ROOT / "dist" / APP_NAME / f"{APP_NAME}.exe"
    else:
        target = ROOT / "dist" / APP_NAME / APP_NAME

    print(f"\nГотово: {target}")


if __name__ == "__main__":
    main()
