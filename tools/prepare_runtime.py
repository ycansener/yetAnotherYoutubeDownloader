"""Build compact, standalone helpers from pinned, checksum-verified upstream sources."""

import hashlib
import json
import os
import platform
import shlex
import shutil
import subprocess
import tarfile
from pathlib import Path

from tools.prepare_legal import fetch

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "third-party-sources"
TARGET = ROOT / "src" / "yayd" / "bin"
LOCK = json.loads((ROOT / "tools" / "runtime-lock.json").read_text(encoding="utf-8"))
FFMPEG_FLAGS = [
    "--disable-gpl",
    "--disable-nonfree",
    "--disable-version3",
    "--disable-everything",
    "--disable-autodetect",
    "--disable-network",
    "--disable-doc",
    "--disable-debug",
    "--disable-asm",
    "--disable-shared",
    "--enable-static",
    "--enable-small",
    "--optflags=-Os",
    "--disable-programs",
    "--enable-ffmpeg",
    "--enable-ffprobe",
    "--enable-protocol=file",
    "--enable-demuxer=mov,matroska,aac,mp3,ogg,mpegts",
    "--enable-muxer=matroska,mp4,ipod",
    "--enable-parser=aac,aac_latm,h264,hevc,av1,vp9,opus,mpegaudio,vorbis",
    "--enable-bsf=aac_adtstoasc,extract_extradata,h264_mp4toannexb,"
    "hevc_mp4toannexb,vp9_superframe,av1_frame_merge,av1_frame_split",
]


def verified_source(component):
    source = component["source"]
    destination = SOURCES / source["file"]
    if (
        not destination.is_file()
        or hashlib.sha256(destination.read_bytes()).hexdigest() != source["sha256"]
    ):
        data = fetch(source["url"])
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise RuntimeError(f"Source checksum mismatch: {source['url']}")
        destination.write_bytes(data)
    return destination


def build_commands(directory, commands, log):
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("QJS_"):
            del env[key]
    with log.open("w", encoding="utf-8") as output:
        if platform.system() == "Windows":
            bash = os.environ.get("YAYD_BUILD_BASH") or shutil.which("bash")
            if not bash:
                raise RuntimeError("Building requires MSYS2 UCRT64 GCC, CMake and make.")
            env.update(MSYSTEM="UCRT64", CHERE_INVOKING="1")
            script = (
                "export PATH=/ucrt64/bin:$PATH; "
                f'cd "$(cygpath -u {shlex.quote(str(directory))})" && '
                + " && ".join(shlex.join(command) for command in commands)
            )
            result = subprocess.run(
                [bash, "-lc", script], env=env, stdout=output, stderr=subprocess.STDOUT
            )
        else:
            for command in commands:
                result = subprocess.run(
                    command, cwd=directory, env=env, stdout=output, stderr=subprocess.STDOUT
                )
                if result.returncode:
                    break
    if result.returncode:
        tail = "\n".join(log.read_text().splitlines()[-60:])
        raise RuntimeError(f"Build failed:\n{tail}")


def main():
    system = platform.system()
    architecture = platform.machine()
    if system not in {"Windows", "Linux", "Darwin"}:
        raise RuntimeError(f"Unsupported build platform: {system}")
    SOURCES.mkdir(exist_ok=True)
    TARGET.mkdir(parents=True, exist_ok=True)
    cache = ROOT / "build" / "runtime" / f"{system}-{architecture}"
    cache.mkdir(parents=True, exist_ok=True)
    suffix = ".exe" if system == "Windows" else ""
    jobs = str(min(os.cpu_count() or 2, 4))
    manifest = {"platform": system, "architecture": architecture, "components": []}
    for key, component in LOCK.items():
        archive = verified_source(component)
        directory = cache / component["directory"]
        if not directory.is_dir():
            with tarfile.open(archive) as source:
                source.extractall(cache, filter="data")
        if key == "quickjs":
            configure = [
                "cmake",
                "-S",
                ".",
                "-B",
                "yayd-build",
                "-DCMAKE_BUILD_TYPE=MinSizeRel",
                "-DBUILD_SHARED_LIBS=OFF",
                "-DQJS_BUILD_CLI_WITH_MIMALLOC=OFF",
                "-DQJS_BUILD_CLI_WITH_STATIC_MIMALLOC=OFF",
                "-DQJS_BUILD_EXAMPLES=OFF",
            ]
            if system == "Windows":
                configure += ["-G", "MSYS Makefiles", "-DCMAKE_C_COMPILER=gcc"]
            commands = [
                configure,
                ["cmake", "--build", "yayd-build", "--target", "qjs_exe", "--parallel", jobs],
                ["strip", str(Path("yayd-build") / ("qjs" + suffix))],
            ]
            executables = {"qjs" + suffix: directory / "yayd-build" / ("qjs" + suffix)}
        else:
            flags = FFMPEG_FLAGS.copy()
            if system == "Windows":
                flags += [
                    "--target-os=mingw32",
                    "--arch=x86_64",
                    "--cc=gcc",
                    "--disable-pthreads",
                    "--enable-w32threads",
                    "--extra-ldflags=-static",
                ]
            commands = [["sh", "configure", *flags], ["make", "-j" + jobs]]
            executables = {
                name + suffix: directory / (name + suffix) for name in ["ffmpeg", "ffprobe"]
            }
        script_name = f"{key}-build-{system}.sh"
        script = (
            "#!/bin/sh\nset -eu\n"
            f"cd {shlex.quote(component['directory'])}\n"
            + "\n".join(shlex.join(command) for command in commands)
            + "\n"
        )
        build_config = directory / "yayd-build-config.txt"
        if not all(file.is_file() for file in executables.values()) or (
            not build_config.is_file() or build_config.read_text() != script
        ):
            print(f"Building {component['name']} {component['version']}...", flush=True)
            build_commands(directory, commands, cache / f"{key}-build.log")
            build_config.write_text(script)
        (SOURCES / script_name).write_text(script, encoding="utf-8", newline="\n")
        entry = dict(component, build_script=script_name, executables=[])
        for name, executable in executables.items():
            target = TARGET / name
            shutil.copy2(executable, target)
            target.chmod(0o755)
            subprocess.run(
                [str(target), "--version" if key == "quickjs" else "-version"],
                check=True,
                capture_output=True,
                timeout=20,
            )
            entry["executables"].append(
                {"file": name, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
            )
            print(f"Prepared {name}: {target.stat().st_size / 1024 / 1024:.2f} MiB")
        manifest["components"].append(entry)
    license_output = subprocess.run(
        [str(TARGET / ("ffmpeg" + suffix)), "-L"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if "version 2.1" not in license_output.stdout or "Lesser" not in license_output.stdout:
        raise RuntimeError("The minimal FFmpeg must use LGPL-2.1-or-later.")
    if system == "Windows":
        bash = Path(os.environ.get("YAYD_BUILD_BASH") or shutil.which("bash"))
        licenses = bash.resolve().parents[2] / "ucrt64" / "share" / "licenses"
        for name in ["gcc", "libgcc", "crt", "winpthreads", "libwinpthread"]:
            source = licenses / name
            if not source.is_dir():
                raise RuntimeError(f"Missing compiler-runtime notices: {source}")
            shutil.copytree(
                source, SOURCES / "compiler-runtime-licenses" / name, dirs_exist_ok=True
            )
    gcc = SOURCES / "compiler-runtime-licenses" / "gcc"
    gcc.mkdir(parents=True, exist_ok=True)
    for name, expected in {
        "COPYING.RUNTIME": "9d6b43ce4d8de0c878bf16b54d8e7a10d9bd42b75178153e3af6a815bdc90f74",
        "COPYING3": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
    }.items():
        target = gcc / name
        if not target.is_file():
            target.write_bytes(
                fetch(
                    "https://raw.githubusercontent.com/gcc-mirror/gcc/releases/gcc-14.2.0/" + name
                )
            )
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"GCC runtime license checksum mismatch: {name}")
    (TARGET / "runtime.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
