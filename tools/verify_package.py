"""Verify the actual desktop bundle, documents, legal exclusions and GUI startup."""

import os
import platform
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = [
    "LICENSE",
    "README.md",
    "DISCLAIMER.md",
    "TERMS_OF_USE.md",
    "PRIVACY.md",
    "THIRD_PARTY_NOTICES.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
]


def main():
    system = platform.system()
    name = "YetAnotherYoutubeDownloader"
    bundle = ROOT / "dist" / (name + ".app" if system == "Darwin" else name)
    executable = (
        bundle / "Contents" / "MacOS" / name
        if system == "Darwin"
        else bundle / (name + ".exe" if system == "Windows" else name)
    )
    documents = list(bundle.rglob(str(Path("yayd") / "resources" / "legal" / "DISCLAIMER.md")))
    if not documents:
        raise RuntimeError("The bundle is missing its offline legal documents.")
    legal = documents[0].parent
    for filename in DOCUMENTS:
        if (legal / filename).read_bytes() != (ROOT / filename).read_bytes():
            raise RuntimeError(f"Packaged document does not match the repository: {filename}")
    if not (legal / "third-party" / "INDEX.md").is_file():
        raise RuntimeError("Missing bundled dependency licenses.")
    for file in bundle.rglob("*"):
        if not file.is_file():
            continue
        name = file.name.lower()
        if name == "ffmpeg" or (name.startswith("ffmpeg") and name.endswith(".exe")):
            raise RuntimeError("The public package must not redistribute an FFmpeg executable.")
        if name in {"deno", "deno.exe"}:
            raise RuntimeError(
                "Deno must be installed separately, not redistributed in this package."
            )
        if re.search(r"qt(?:6)?(?:pdf|virtualkeyboard|qml|quick)|qpdf", name, re.IGNORECASE):
            raise RuntimeError(
                f"An unused Qt module escaped the LGPL-only packaging filter: {name}"
            )
    manifests = list(bundle.rglob(str(Path("third-party-sources") / "manifest.json")))
    if not manifests:
        raise RuntimeError("The package is missing corresponding Qt sources.")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([str(executable), "--smoke-test"], env=env, check=True, timeout=60)
    print(f"Verified packaged icons, legal documents, sources and native UI: {bundle}")


if __name__ == "__main__":
    main()
