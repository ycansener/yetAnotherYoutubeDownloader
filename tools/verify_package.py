"""Verify the actual desktop bundle, documents, legal exclusions and GUI startup."""

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg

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


def main(dist=None):
    system = platform.system()
    name = "YetAnotherYoutubeDownloader"
    dist = Path(dist) if dist is not None else ROOT / "dist"
    bundle = dist / (name + ".app" if system == "Darwin" else name)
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
    suffix = ".exe" if system == "Windows" else ""
    runtime = legal.parent.parent / "bin"
    helpers = {name: runtime / (name + suffix) for name in ["qjs", "ffmpeg", "ffprobe"]}
    if not all(file.is_file() for file in helpers.values()):
        raise RuntimeError("The standalone package is missing a bundled helper.")
    if not (runtime / "runtime.json").is_file():
        raise RuntimeError("Missing helper source/build provenance.")
    for file in bundle.rglob("*"):
        if not file.is_file():
            continue
        name = file.name.lower()
        if (
            name in {"ffmpeg", "ffprobe", "qjs"}
            or name.startswith(("ffmpeg", "ffprobe", "qjs"))
            and name.endswith(".exe")
        ) and file.resolve() not in {path.resolve() for path in helpers.values()}:
            raise RuntimeError(f"An unapproved helper escaped the packaging filter: {file}")
        if name in {"deno", "deno.exe"}:
            raise RuntimeError("The compact standalone package must not contain a Deno executable.")
        if re.search(r"qt(?:6)?(?:pdf|virtualkeyboard|qml|quick)|qpdf", name, re.IGNORECASE):
            raise RuntimeError(
                f"An unused Qt module escaped the LGPL-only packaging filter: {name}"
            )
    manifests = list(bundle.rglob(str(Path("third-party-sources") / "manifest.json")))
    if not manifests:
        raise RuntimeError("The package is missing corresponding third-party sources.")
    for manifest in manifests:
        for entry in json.loads(manifest.read_text(encoding="utf-8")):
            source = (manifest.parent / entry["file"]).resolve()
            if not source.is_relative_to(manifest.parent.resolve()):
                raise RuntimeError("Source manifest path escapes the package.")
            if hashlib.sha256(source.read_bytes()).hexdigest() != entry["sha256"]:
                raise RuntimeError(f"Packaged corresponding-source checksum mismatch: {source}")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PATH="")
    env["YAYD_QUICKJS_EXE"] = "invalid-external-runtime"
    env["IMAGEIO_FFMPEG_EXE"] = "invalid-external-ffmpeg"
    subprocess.run([str(executable), "--smoke-test"], env=env, check=True, timeout=60)
    result = subprocess.run(
        [str(helpers["qjs"]), "-e", "console.log([1,2,3].map(n => n ** 2).join(','))"],
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if result.stdout.strip() != "1,4,9":
        raise RuntimeError("The packaged JavaScript runtime failed its standalone test.")
    with tempfile.TemporaryDirectory(prefix="yayd-standalone-") as temporary:
        directory = Path(temporary)
        media = directory / "own-test.mp4"
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=128x72:r=5:d=0.4",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=0.4",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-c:a",
                "aac",
                "-shortest",
                str(media),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        inputs = []
        for name, options in [
            ("video.mp4", ["-an", "-c:v", "copy"]),
            ("audio.m4a", ["-vn", "-c:a", "copy"]),
        ]:
            source = directory / name
            subprocess.run(
                [
                    str(helpers["ffmpeg"]),
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(media),
                    *options,
                    str(source),
                ],
                env=env,
                check=True,
                capture_output=True,
                timeout=20,
            )
            inputs.extend(["-i", str(source)])
        output = directory / "merged.mkv"
        subprocess.run(
            [
                str(helpers["ffmpeg"]),
                "-y",
                "-v",
                "error",
                *inputs,
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c",
                "copy",
                str(output),
            ],
            env=env,
            check=True,
            capture_output=True,
            timeout=20,
        )
        probe = subprocess.run(
            [str(helpers["ffprobe"]), "-v", "error", "-show_streams", "-of", "json", str(output)],
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        if {s["codec_type"] for s in json.loads(probe.stdout)["streams"]} != {"video", "audio"}:
            raise RuntimeError("The packaged FFmpeg failed to merge both media streams.")
    print(f"Verified standalone helpers, merging, sources, legal documents and native UI: {bundle}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        if exc.stderr:
            print(exc.stderr, file=sys.stderr)
        raise
