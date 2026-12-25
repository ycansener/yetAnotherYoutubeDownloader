"""Download a checksum-verified Deno runtime for the current build platform."""

import hashlib
import io
import json
import platform
import urllib.request
import zipfile
from pathlib import Path


def main():
    systems = {"Windows": "pc-windows-msvc", "Darwin": "apple-darwin", "Linux": "unknown-linux-gnu"}
    architecture = "aarch64" if platform.machine().lower() in {"arm64", "aarch64"} else "x86_64"
    name = f"deno-{architecture}-{systems[platform.system()]}.zip"
    request = urllib.request.Request(
        "https://api.github.com/repos/denoland/deno/releases/latest",
        headers={"User-Agent": "YAYD-build"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        release = json.load(response)
    asset = next(asset for asset in release["assets"] if asset["name"] == name)
    digest = asset.get("digest", "")
    if not digest.startswith("sha256:"):
        raise RuntimeError("The Deno release has no SHA256 digest; refusing unverified download.")
    with urllib.request.urlopen(asset["browser_download_url"], timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest.removeprefix("sha256:"):
        raise RuntimeError("Deno checksum mismatch.")
    target = Path(__file__).resolve().parents[1] / "src" / "yayd" / "bin"
    target.mkdir(exist_ok=True)
    executable = "deno.exe" if platform.system() == "Windows" else "deno"
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        (target / executable).write_bytes(archive.read(executable))
    (target / executable).chmod(0o755)
    (target / "runtime.json").write_text(
        json.dumps({"version": release["tag_name"], "asset": name, "sha256": digest}),
        encoding="utf-8",
    )
    print(f"Prepared Deno {release['tag_name']} at {target / executable}")


if __name__ == "__main__":
    main()
