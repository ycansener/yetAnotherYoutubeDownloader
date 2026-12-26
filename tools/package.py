"""Archive the desktop bundle, preserving executable permissions on Unix."""

import platform
import shutil
import tarfile
from pathlib import Path


def main(dist=None):
    root = Path(__file__).resolve().parents[1]
    dist = Path(dist) if dist is not None else root / "dist"
    system = platform.system()
    name = f"YAYD-{system}-{platform.machine()}"
    bundle = "YetAnotherYoutubeDownloader"
    sources = root / "third-party-sources"
    if not (sources / "manifest.json").is_file():
        raise RuntimeError("Prepare the required third-party notices and sources before packaging.")
    if system == "Darwin":
        source_target = dist / (bundle + ".app") / "Contents" / "Resources" / "third-party-sources"
    else:
        source_target = dist / bundle / "third-party-sources"
    shutil.copytree(sources, source_target, dirs_exist_ok=True)
    if system == "Windows":
        archive = shutil.make_archive(str(dist / name), "zip", root_dir=dist, base_dir=bundle)
    else:
        if system == "Darwin":
            bundle += ".app"
        archive = dist / f"{name}.tar.gz"
        with tarfile.open(archive, "w:gz") as target:
            target.add(dist / bundle, arcname=bundle)
    print(archive)


if __name__ == "__main__":
    main()
