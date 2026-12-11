"""Build an MSIX package for KeyStow (x64) from the PyInstaller output folder.

Run by CI on Windows after PyInstaller has produced dist/KeyStow:

    python installer/make_msix.py --version 1.0.8

Output: installer/msix/out/KeyStow_<version>_x64.msix

The package is deliberately unsigned. The Store re-signs packages submitted to
it, and sideloading an unsigned package needs Developer Mode or a certificate
the machine already trusts, so signing here would need a paid certificate this
build does not have.

Tile and logo assets are rendered from docs/assets/logo.svg through
keystow/tray_icons.py, the same source as the .ico and the website, so the
package, the installer and the site show the same mark.
"""
import argparse
import glob
import io
import os
import shutil
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from keystow.tray_icons import render  # noqa: E402

MSIX_DIR = os.path.join(HERE, "msix")
TEMPLATE = os.path.join(MSIX_DIR, "AppxManifest.xml.template")

# Microsoft's minimum set: base size plus 100/200/400% for the two square
# logos, StoreLogo, and the target-size variants of the app-list icon
# (https://learn.microsoft.com/windows/apps/design/style/iconography/app-icon-construction).
ASSETS = [
    ("Square44x44Logo.png", 44),
    ("Square44x44Logo.scale-200.png", 88),
    ("Square44x44Logo.scale-400.png", 176),
    ("Square44x44Logo.targetsize-16.png", 16),
    ("Square44x44Logo.targetsize-24.png", 24),
    ("Square44x44Logo.targetsize-32.png", 32),
    ("Square44x44Logo.targetsize-48.png", 48),
    ("Square44x44Logo.targetsize-256.png", 256),
    ("Square150x150Logo.png", 150),
    ("Square150x150Logo.scale-200.png", 300),
    ("Square150x150Logo.scale-400.png", 600),
    ("StoreLogo.png", 50),
    ("StoreLogo.scale-200.png", 100),
]


def png(size: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    render(size, "app").save(buffer, "PNG")
    return bytes(buffer.data())


def write_assets(assets_dir: str):
    os.makedirs(assets_dir, exist_ok=True)
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841
    cache = {}
    for name, size in ASSETS:
        if size not in cache:
            # Rendered at each size rather than downscaled, so small icons stay crisp.
            cache[size] = png(size)
        with open(os.path.join(assets_dir, name), "wb") as fh:
            fh.write(cache[size])
    print("wrote %d tile assets to %s" % (len(ASSETS), assets_dir))


def manifest(version: str) -> str:
    with open(TEMPLATE, encoding="utf-8") as fh:
        text = fh.read()
    # The fourth section of an MSIX version is reserved for the Store; keep it 0.
    parts = (version.split(".") + ["0", "0", "0"])[:3]
    full = ".".join(parts + ["0"])
    return text.replace("__VERSION__", full)


def find_makeappx() -> str:
    found = os.environ.get("MAKEAPPX")
    if found and os.path.exists(found):
        return found
    roots = [
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     "Windows Kits", "10", "bin"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                     "Windows Kits", "10", "bin"),
    ]
    for root in roots:
        hits = glob.glob(os.path.join(root, "*", "x64", "makeappx.exe"))
        if hits:
            hits.sort(key=lambda p: [int(n) if n.isdigit() else 0
                                     for n in p.split(os.sep)[-3].split(".")])
            return hits[-1]
    raise SystemExit("makeappx.exe not found (install the Windows SDK, or set MAKEAPPX)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=None, help="app version, e.g. 1.0.8")
    ap.add_argument("--source", default=os.path.join(ROOT, "dist", "KeyStow"),
                    help="PyInstaller folder build to package")
    ap.add_argument("--out", default=os.path.join(MSIX_DIR, "out"))
    args = ap.parse_args()

    if not args.version:
        sys.path.insert(0, ROOT)
        from keystow import __version__
        args.version = __version__

    exe = os.path.join(args.source, "KeyStow.exe")
    if not os.path.exists(exe):
        raise SystemExit("missing %s: build the app with PyInstaller first" % exe)

    stage = os.path.join(MSIX_DIR, "stage")
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)

    write_assets(os.path.join(stage, "Assets"))

    # The whole PyInstaller folder goes in, _internal included, under KeyStow\.
    shutil.copytree(args.source, os.path.join(stage, "KeyStow"))

    with open(os.path.join(stage, "AppxManifest.xml"), "w", encoding="utf-8") as fh:
        fh.write(manifest(args.version))

    os.makedirs(args.out, exist_ok=True)
    package = os.path.join(args.out, "KeyStow_%s_x64.msix" % args.version)
    if os.path.exists(package):
        os.remove(package)

    makeappx = find_makeappx()
    # makeappx validates the manifest against the schema on every pack and
    # fails the build if an element or capability is wrong, so a bad manifest
    # cannot reach the artifact.
    cmd = [makeappx, "pack", "/d", stage, "/p", package, "/o"]
    print("running:", " ".join(cmd))
    subprocess.run(cmd, check=True)

    size = os.path.getsize(package)
    print("wrote %s (%.1f MB)" % (package, size / (1024 * 1024)))


if __name__ == "__main__":
    main()
