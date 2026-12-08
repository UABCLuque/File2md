r"""Put license information into the built app folder.

Run after PyInstaller (build.ps1 does this):
    .\.venv\Scripts\python.exe tools\collect_licenses.py dist\File2md

Writes into the app folder:
    LICENSE.txt               File2md's own MIT license
    THIRD_PARTY_NOTICES.txt   every bundled package with its version, license and website
    licenses\                 the license files shipped with each package, plus the
                              full LGPL-3.0 / GPL-3.0 texts that Qt's license requires

Packages are found by following dependencies from the app's direct requirements
(markitdown[all] and PySide6), so development tools like pytest are left out.
"""

from __future__ import annotations

import importlib.metadata as md
import re
import shutil
import sys
from pathlib import Path

from packaging.requirements import Requirement

PROJECT = Path(__file__).resolve().parent.parent
ROOTS = [("markitdown", {"all"}), ("pyside6", set())]
LICENSE_FILE = re.compile(r"(LICEN[CS]E|COPYING|NOTICE)", re.IGNORECASE)
# Full license texts kept in the repo's licenses folder, copied into every build.
SHARED_TEXTS = ("LGPL-3.0.txt", "GPL-3.0.txt", "Apache-2.0.txt")
# Packages whose wheels contain no license file but whose notice is well known.
KNOWN_NOTICES = {
    "markitdown": "Copyright (c) Microsoft Corporation.",  # MIT, github.com/microsoft/markitdown
}

HEADER = """\
File2md {version} - third-party software notices
================================================

File2md is released under the MIT License (see LICENSE.txt). It bundles the
open-source packages listed below. Their license texts are in the "licenses"
folder, one subfolder per package.

Qt for Python (PySide6, shiboken6) and the Qt libraries are used under the GNU
Lesser General Public License v3 (licenses\\LGPL-3.0.txt, which supplements
licenses\\GPL-3.0.txt). They are included unmodified as separate DLL and .pyd
files in the _internal folder, and you may replace them with compatible versions.
Source code: https://code.qt.io/cgit/pyside/pyside-setup.git/ and
https://download.qt.io/official_releases/QtForPython/

File2md uses Microsoft's MarkItDown (https://github.com/microsoft/markitdown)
but is not affiliated with or endorsed by Microsoft.

Bundled packages
----------------
"""


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_distributions() -> dict[str, md.Distribution]:
    """All distributions the app needs at runtime, following extras and markers."""
    found: dict[str, md.Distribution] = {}
    todo = [(name, extras) for name, extras in ROOTS]
    while todo:
        name, extras = todo.pop()
        key = normalise(name)
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue  # optional dependency for another platform
        new = key not in found
        found[key] = dist
        for spec in dist.requires or []:
            req = Requirement(spec)
            if req.marker and not any(req.marker.evaluate({"extra": e}) for e in (extras or {""})):
                continue
            if new or req.extras:
                todo.append((req.name, set(req.extras)))
    return found


def license_of(dist: md.Distribution) -> str:
    meta = dist.metadata
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    text = (meta.get("License") or "").strip()
    if text and len(text) < 80 and "\n" not in text:
        return text
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or []
                   if c.startswith("License ::")]
    return ", ".join(classifiers) or "see license files"


def homepage_of(dist: md.Distribution) -> str:
    meta = dist.metadata
    if meta.get("Home-page"):
        return meta["Home-page"]
    for entry in meta.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        if label.strip().lower() in ("homepage", "home", "source", "repository", "source code"):
            return url.strip()
    return ""


def _copy_license_files(dist: md.Distribution, folder: Path) -> bool:
    """Copy a package's license files (by name, or anything in its licenses folder)."""
    copied = False
    for file in dist.files or []:
        parts = [p.lower() for p in file.parts]
        in_metadata = any(p.endswith(".dist-info") for p in parts)
        in_licenses_dir = in_metadata and "licenses" in parts[:-1]
        if file.name.endswith((".py", ".pyc")) or not (in_licenses_dir or LICENSE_FILE.search(file.name)):
            continue
        source = Path(dist.locate_file(file))
        if not source.is_file():
            continue
        # Keep subfolders below "licenses" so same-named files don't overwrite each other.
        relative = Path(*file.parts[parts.index("licenses") + 1:]) if in_licenses_dir else Path(file.name)
        destination = folder / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, destination)
        copied = True
    return copied


def main(app_dir: str) -> int:
    target = Path(app_dir)
    if not target.is_dir():
        sys.exit(f"Not a folder: {target}")
    sys.path.insert(0, str(PROJECT))
    from version import __version__

    licenses = target / "licenses"
    if licenses.exists():
        shutil.rmtree(licenses)
    licenses.mkdir()
    shutil.copy(PROJECT / "LICENSE", target / "LICENSE.txt")
    for text in SHARED_TEXTS:
        shutil.copy(PROJECT / "licenses" / text, licenses / text)
    mit_terms = (PROJECT / "LICENSE").read_text(encoding="utf-8").split("\n\n", 2)[2]

    lines = [HEADER.format(version=__version__)]
    for key, dist in sorted(runtime_distributions().items()):
        name, version, license_name = dist.metadata["Name"], dist.version, license_of(dist)
        folder = licenses / f"{name}-{version}"
        copied = _copy_license_files(dist, folder)
        if not copied and key in KNOWN_NOTICES:
            folder.mkdir(exist_ok=True)
            (folder / "LICENSE.txt").write_text(
                f"{license_name} License\n\n{KNOWN_NOTICES[key]}\n\n{mit_terms}", encoding="utf-8")
            copied = True
        entry = f"{name} {version}\n    License: {license_name}\n    Website: {homepage_of(dist)}\n"
        if not copied:
            if "apache" in license_name.lower():
                entry += "    License text: licenses\\Apache-2.0.txt\n"
            else:
                entry += "    License text: not included in the package; see the website\n"
        lines.append(entry)

    (target / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(lines), encoding="utf-8")
    count = len(lines) - 1
    print(f"Wrote notices for {count} packages to {target / 'THIRD_PARTY_NOTICES.txt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "dist/File2md"))
