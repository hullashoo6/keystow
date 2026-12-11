# MSIX package

Built by `installer/make_msix.py` in the Windows job of `build.yml`, from the
same PyInstaller folder that the Inno Setup installer wraps. It is uploaded as
the `windows-msix` workflow artifact and is **not** attached to a release.

The package is unsigned. The Store re-signs what is submitted to it. Installing
the file by hand (sideloading) needs Developer Mode or a certificate the
machine already trusts.

## Manifest values

`AppxManifest.xml.template` carries the identity of the reserved Store product:

| Field | Value |
| --- | --- |
| Identity Name | `BeyondEnterprises.KeyStow` |
| Publisher | `CN=A889C9DB-0747-4E48-BAEE-F4F32691A911` |
| PublisherDisplayName | `Beyond Enterprises` |
| Version | `1.0.8.0`, from `keystow/__init__.py`, fourth section always `0` |
| Architecture | x64 |

These were reported by A from Partner Center and are not checked against it
here. Name and Publisher are case-sensitive and must match the reserved product
exactly, or the upload is rejected.

## Capabilities

- `runFullTrust` (restricted): required for a packaged full-trust desktop app.
  Partner Center asks for a justification when the package is submitted.
- `microphone` (general use): KeyStow records from the microphone. Declaring it
  puts KeyStow in the Windows privacy settings for the microphone and shows the
  capability on the Store listing.

## Not verified by the build

The build proves the package is produced and that it contains the manifest,
the logos and the app. Nothing here installs or launches it: that needs a
Windows machine with Developer Mode or a trusted certificate.
