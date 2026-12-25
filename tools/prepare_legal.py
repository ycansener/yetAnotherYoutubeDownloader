"""Collect dependency notices and corresponding sources for the bundled components."""

import hashlib
import json
import re
import ssl
import sys
import tarfile
import time
import urllib.error
import urllib.request
from importlib.metadata import distributions, version
from pathlib import Path

import certifi
from PySide6.QtCore import QLibraryInfo, qVersion

ROOT = Path(__file__).resolve().parents[1]
NOTICES = ROOT / "src" / "yayd" / "resources" / "legal" / "third-party"
SOURCES = ROOT / "third-party-sources"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "YAYD-legal-build"})
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=180, context=context) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))


def collect_dependency_notices(target):
    target.mkdir(parents=True, exist_ok=True)
    index = [
        "# Bundled dependency licenses",
        "",
        "This index records the build environment, including build/test tools that may not "
        "be shipped. Each component retains its own license and copyright notices. "
        "YAYD's MIT License does not relicense these components.",
        "",
    ]
    for dist in sorted(distributions(), key=lambda item: item.metadata["Name"].lower()):
        name = dist.metadata["Name"]
        slug = re.sub(r"[^a-zA-Z0-9._-]", "-", name)
        license_name = dist.metadata.get("License-Expression") or dist.metadata.get("License")
        index.extend([f"## {name} {dist.version}", "", license_name or "See upstream notices.", ""])
        for file in dist.files or []:
            path = Path(str(file))
            filename = path.name.lower()
            if not (
                "licenses" in {part.lower() for part in path.parts}
                or filename.startswith(("license", "copying", "notice", "copyright", "authors"))
            ):
                continue
            if ".." in path.parts:
                continue
            source = dist.locate_file(file)
            if not source.is_file():
                continue
            destination = target / slug / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
            relative = destination.relative_to(target).as_posix()
            index.append(f"- [{path.name}]({relative})")
        for url in dist.metadata.get_all("Project-URL", []):
            label, _, address = url.partition(",")
            address = address.strip()
            if address.startswith("https://"):
                index.append(f"- [{label.strip()}]({address})")
        index.append("")
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        python_license = Path(sys.base_prefix) / "LICENSE"
    if python_license.is_file():
        (target / "PYTHON-LICENSE.txt").write_bytes(python_license.read_bytes())
        index.extend(["## Python runtime", "", "[Python license](PYTHON-LICENSE.txt)", ""])
    return index


def download_source(url):
    expected = fetch(url + ".sha256").decode("utf-8").strip().split()[0].lower()
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise RuntimeError(f"Invalid upstream source digest: {url}")
    destination = SOURCES / url.rsplit("/", 1)[1]
    if not destination.exists() or hashlib.sha256(destination.read_bytes()).hexdigest() != expected:
        data = fetch(url)
        if hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError(f"Source checksum mismatch: {url}")
        destination.write_bytes(data)
    return destination, expected


def collect_source_notices(archive, target, slug):
    links = []
    with tarfile.open(archive, "r:*") as source:
        for member in source:
            path = Path(member.name)
            if not member.isfile() or member.size > 2_000_000 or ".." in path.parts:
                continue
            filename = path.name.lower()
            if not (
                "LICENSES" in path.parts
                or filename.startswith(("license", "copying", "copyright", "notice"))
            ):
                continue
            handle = source.extractfile(member)
            if handle is None:
                continue
            destination = target / slug / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(handle.read())
            links.append(f"- [{path.name}]({destination.relative_to(target).as_posix()})")
    return links


def main():
    NOTICES.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(exist_ok=True)
    index = collect_dependency_notices(NOTICES)
    qt_version = qVersion()
    pyside_version = version("PySide6")
    if qt_version != pyside_version or version("shiboken6") != pyside_version:
        raise RuntimeError("Qt/PySide/Shiboken versions differ; source mapping needs review.")
    major_minor = ".".join(qt_version.split(".")[:2])
    urls = [
        (
            f"https://download.qt.io/archive/qt/{major_minor}/{qt_version}/submodules/"
            f"{module}-everywhere-src-{qt_version}.tar.xz"
        )
        for module in ["qtbase", "qtsvg", "qtimageformats", "qttranslations", "qtwayland"]
    ]
    urls.append(
        "https://download.qt.io/official_releases/QtForPython/pyside6/"
        f"PySide6-{pyside_version}-src/pyside-setup-everywhere-src-{pyside_version}.tar.xz"
    )
    source_index = [
        "# Corresponding third-party sources",
        "",
        f"Qt: {qt_version}. PySide6/Shiboken6: {pyside_version}.",
        f"Build information: {QLibraryInfo.build()}",
        "",
        "The app uses unmodified, dynamically loaded libraries from the locked upstream wheels. "
        "These unmodified, checksum-verified archives supply their corresponding source, "
        "copyright notices and upstream build instructions. Replace compatible Qt libraries "
        "in the app's _internal/PySide6 directory (or the equivalent macOS bundle location) "
        "to debug/use your modifications; YAYD does not prohibit doing so.",
        "",
        "Qt build guide: https://doc.qt.io/qt-6/build-sources.html",
        "Bindings build guide: https://doc.qt.io/qtforpython-6/building_from_source/index.html",
        "",
    ]
    manifest = []
    for url in urls:
        archive, digest = download_source(url)
        slug = archive.name.split("-everywhere")[0]
        index.extend(["", f"## {slug} {qt_version}", ""])
        index.extend(collect_source_notices(archive, NOTICES, slug))
        source_index.extend([f"## {archive.name}", "", url, "", f"SHA256: `{digest}`", ""])
        manifest.append({"file": archive.name, "url": url, "sha256": digest})
    for filename in ["LGPL-3.0-only.txt", "GPL-3.0-only.txt"]:
        licenses = list((NOTICES / "qtbase").rglob(filename))
        if not licenses:
            raise RuntimeError(f"The Qt source archive did not supply {filename}.")
        (NOTICES / filename).write_bytes(licenses[0].read_bytes())
        index.extend(["", f"- [{filename}]({filename})"])
    runtime = json.loads(
        (ROOT / "src" / "yayd" / "bin" / "runtime.json").read_text(encoding="utf-8")
    )
    source_index.extend(
        [
            "## Standalone helpers",
            "",
            "QuickJS-NG and minimal FFmpeg/FFprobe are built from the following unmodified "
            "sources. Extract each archive here and run its platform build script using "
            "GCC/CMake/make (MSYS2 UCRT64 on Windows) or the native Unix toolchain. "
            "No GPL/nonfree FFmpeg features, external codec libraries or mimalloc are enabled. "
            "The app communicates with these replaceable executables through subprocesses. "
            "No YAYD restriction prohibits modifying or debugging these components.",
            "",
        ]
    )
    for component in runtime["components"]:
        source = component["source"]
        archive = SOURCES / source["file"]
        if hashlib.sha256(archive.read_bytes()).hexdigest() != source["sha256"]:
            raise RuntimeError(f"Runtime source checksum mismatch: {archive}")
        index.extend(["", f"## {component['name']} {component['version']}", ""])
        index.extend(collect_source_notices(archive, NOTICES, component["directory"]))
        manifest.append(source)
        script = SOURCES / component["build_script"]
        digest = hashlib.sha256(script.read_bytes()).hexdigest()
        manifest.append({"file": script.name, "sha256": digest})
        source_index.extend(
            [
                f"## {component['name']} {component['version']}",
                "",
                source["url"],
                "",
                f"Archive: `{archive.name}`. SHA256: `{source['sha256']}`",
                f"Build instructions: `{script.name}`. SHA256: `{digest}`",
                "",
            ]
        )
    compiler = SOURCES / "compiler-runtime-licenses"
    index.extend(["", "## Compiler runtime notices", ""])
    for source in sorted(compiler.rglob("*")):
        if not source.is_file():
            continue
        relative = source.relative_to(SOURCES)
        destination = NOTICES / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
        manifest.append(
            {"file": relative.as_posix(), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
        )
        index.append(f"- [{relative.as_posix()}]({relative.as_posix()})")
    (NOTICES / "INDEX.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    (SOURCES / "INDEX.md").write_text("\n".join(source_index) + "\n", encoding="utf-8")
    (SOURCES / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Prepared dependency notices at {NOTICES} and corresponding sources at {SOURCES}")


if __name__ == "__main__":
    main()
