"""Archive the desktop bundle, preserving executable permissions on Unix."""

import platform
import shutil
import tarfile
from pathlib import Path


def main():
    dist = Path(__file__).resolve().parents[1] / "dist"
    system = platform.system()
    name = f"YAYD-{system}-{platform.machine()}"
    bundle = "YetAnotherYoutubeDownloader"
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
