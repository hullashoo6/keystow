"""Check an MSIX package before it is uploaded.

Run by CI on Windows right after installer/make_msix.py:

    python installer/verify_msix.py installer/msix/out

The package is a zip, so this reads it directly and needs nothing installed.
It proves the manifest says what it should and that the app, the speech model,
the noise library and the logos are inside. It does not install or launch the
package: that needs a Windows machine with Developer Mode or a trusted
certificate.
"""
import argparse
import glob
import os
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile

REQUIRED = [
    "AppxManifest.xml",
    "Assets/Square44x44Logo.png",
    "Assets/Square150x150Logo.png",
    "Assets/StoreLogo.png",
    "KeyStow/KeyStow.exe",
    "KeyStow/_internal/models/faster-whisper-base/model.bin",
    "KeyStow/_internal/keystow/vendor/rnnoise.dll",
    "KeyStow/_internal/keystow/fonts/InstrumentSans-Variable.ttf",
]

# name -> (width, height), from the icon guidance: base sizes plus the
# 200%/400% variants that sit next to them.
SIZES = {
    "Assets/Square44x44Logo.png": (44, 44),
    "Assets/Square44x44Logo.scale-200.png": (88, 88),
    "Assets/Square44x44Logo.scale-400.png": (176, 176),
    "Assets/Square44x44Logo.targetsize-16.png": (16, 16),
    "Assets/Square44x44Logo.targetsize-256.png": (256, 256),
    "Assets/Square150x150Logo.png": (150, 150),
    "Assets/Square150x150Logo.scale-200.png": (300, 300),
    "Assets/Square150x150Logo.scale-400.png": (600, 600),
    "Assets/StoreLogo.png": (50, 50),
    "Assets/StoreLogo.scale-200.png": (100, 100),
}

NS = {
    "f": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
    "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
    "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities",
}


def png_size(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", data[16:24])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="installer/msix/out")
    args = ap.parse_args()

    found = glob.glob(os.path.join(args.out, "*.msix"))
    if len(found) != 1:
        sys.exit("expected exactly one .msix in %s, found %d" % (args.out, len(found)))
    path = found[0]
    problems = []

    with zipfile.ZipFile(path) as zf:
        names = {n.replace("\\", "/"): n for n in zf.namelist()}

        for want in REQUIRED:
            if want not in names:
                problems.append("missing from the package: %s" % want)

        for want, size in SIZES.items():
            if want not in names:
                problems.append("missing logo: %s" % want)
                continue
            got = png_size(zf.read(names[want]))
            if got != size:
                problems.append("%s is %s, expected %s" % (want, got, size))

        if "AppxManifest.xml" not in names:
            sys.exit("\n".join(problems) or "no manifest")
        root = ET.fromstring(zf.read(names["AppxManifest.xml"]))

        ident = root.find("f:Identity", NS)
        if ident is None:
            problems.append("no Identity element")
        else:
            want = {
                "Name": "BeyondEnterprises.KeyStow",
                "Publisher": "CN=A889C9DB-0747-4E48-BAEE-F4F32691A911",
                "ProcessorArchitecture": "x64",
            }
            for key, value in want.items():
                if ident.get(key) != value:
                    problems.append("Identity %s is %r, expected %r" % (key, ident.get(key), value))
            version = ident.get("Version") or ""
            if version.count(".") != 3 or not version.endswith(".0"):
                problems.append("Version %r is not a four-part version ending in .0" % version)

        app = root.find("f:Applications/f:Application", NS)
        if app is None:
            problems.append("no Application element")
        else:
            if app.get("EntryPoint") != "Windows.FullTrustApplication":
                problems.append("EntryPoint is %r" % app.get("EntryPoint"))
            if (app.get("Executable") or "").replace("/", "\\") != "KeyStow\\KeyStow.exe":
                problems.append("Executable is %r" % app.get("Executable"))
            visuals = app.find("uap:VisualElements", NS)
            if visuals is None:
                problems.append("no VisualElements")
            else:
                for attr in ("Square44x44Logo", "Square150x150Logo"):
                    if not visuals.get(attr):
                        problems.append("VisualElements has no %s" % attr)

        # The element matters as much as the name: runFullTrust is only valid as a
        # rescap:Capability, and the microphone is a DeviceCapability (a plain
        # Capability element only accepts the Windows 8.1 set).
        declared = {}
        caps_node = root.find("f:Capabilities", NS)
        if caps_node is not None:
            for child in caps_node:
                declared[child.get("Name")] = child.tag
        if declared.get("runFullTrust") != "{%s}Capability" % NS["rescap"]:
            problems.append("runFullTrust is not a rescap:Capability (found %r)" % declared.get("runFullTrust"))
        if declared.get("microphone") != "{%s}DeviceCapability" % NS["f"]:
            problems.append("microphone is not a DeviceCapability (found %r)" % declared.get("microphone"))

        # The package must not carry the FFmpeg libraries the folder build excludes.
        stray = [n for n in names if n.rsplit("/", 1)[-1].startswith(("avcodec-", "avformat-", "libx264", "libx265"))]
        if stray:
            problems.append("FFmpeg libraries in the package: %s" % ", ".join(stray[:5]))

    size_mb = os.path.getsize(path) / (1024 * 1024)
    if problems:
        sys.exit("MSIX check failed:\n  " + "\n  ".join(problems))

    print("MSIX ok: %s, %.1f MB, %d files, version %s"
          % (os.path.basename(path), size_mb, len(names), version))


if __name__ == "__main__":
    main()
