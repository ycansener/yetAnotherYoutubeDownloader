# Third-party notices and redistribution

YAYD's own code and original assets use the [MIT License](LICENSE).
This does **not** relicense dependencies or grant rights to downloaded content.
YouTube, Google, qBittorrent, Qt, FFmpeg and other names/trademarks belong to
their respective owners; no affiliation or endorsement is claimed.

## Principal components

| Component | Role | Upstream licensing/source |
| --- | --- | --- |
| Python | Runtime | [PSF license and third-party notices](https://docs.python.org/3/license.html) |
| SQLite | Included local queue/settings database | [Public domain/source](https://sqlite.org/copyright.html) |
| PySide6 and Shiboken6 | Qt Python bindings | [LGPL-3.0 / GPL alternatives](https://doc.qt.io/qtforpython-6/licenses.html), [source](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| Qt Core, Gui, Widgets and Network | Dynamically loaded UI libraries | [Qt licensing](https://www.qt.io/licensing/open-source-lgpl-obligations), [source](https://download.qt.io/archive/qt/) |
| yt-dlp | Metadata and downloads | [Unlicense/source](https://github.com/yt-dlp/yt-dlp) |
| yt-dlp-ejs | Local YouTube JS solver | [Unlicense, MIT and ISC notices/source](https://github.com/yt-dlp/ejs) |
| QuickJS-NG | Included local JS runtime | [MIT and copyright notices/source](https://github.com/quickjs-ng/quickjs) |
| FFmpeg / FFprobe | Included minimal stream-copy tools | [LGPL-2.1-or-later/source](https://ffmpeg.org/legal.html) |
| imageio-ffmpeg | Development-only test fixture generator; its executable is not shipped | [BSD-2-Clause/source](https://github.com/imageio/imageio-ffmpeg) |
| PyInstaller | Packaging and bootstrap | [GPL with distribution exception/source](https://github.com/pyinstaller/pyinstaller) |

Other installed or bundled components include Requests, urllib3, certifi,
charset-normalizer, idna, Brotli, WebSockets, Mutagen and PyCryptodome.
The build collects installed dependency license/copyright files, versions and
upstream metadata into `resources/legal/third-party` inside the application.
Open **About & legal -> Bundled dependency licenses** to read the index and
individual notices offline. The actual collected notices govern each component;
this summary is not a substitute for them.

## Qt / LGPL

The app uses Qt/PySide6 under their applicable LGPL alternative. Qt libraries
remain separate dynamic libraries in the portable distribution. No restriction
in YAYD's notices prevents reverse engineering for debugging modifications to
LGPL components, replacing those libraries with compatible modified versions,
or exercising other rights granted by their licenses.

The build includes applicable LGPL/GPL texts and matching, unmodified Qt Base
and Qt for Python source archives alongside the package in `third-party-sources`.
The source index identifies versions and source locations. Rebuilders must
preserve corresponding source access and all required notices and verify
their chosen components' licenses. Other Qt modules should not be added without
reviewing their individual licenses.

## FFmpeg

FFmpeg has its own [LGPL/GPL licensing conditions](https://ffmpeg.org/legal.html),
depending on its build configuration and linked libraries.
Many prebuilt versions, including the FFmpeg in the development
`imageio-ffmpeg` wheel, enable GPL components.

**Public YAYD packages include a minimal FFmpeg/FFprobe build from unmodified,
pinned official source, under LGPL-2.1-or-later.** It disables GPL/nonfree/version3
features, autodetected external libraries, networking, encoders and decoders.
It includes only the local-file demuxing, parsing, bitstream filtering and
stream-copy muxing required for downloads. The development fixture generator's
GPL-enabled FFmpeg is not included.

Exact source archives, build scripts, checksum manifests and compiler-runtime
notices accompany the app in `third-party-sources`. The application invokes
the replaceable executables as separate processes, not as linked libraries.
You may rebuild/replace them, including for debugging your modifications;
YAYD does not restrict rights granted by their licenses.

Obtaining or redistributing an FFmpeg build is subject to that build's notices
and source obligations. YAYD does not claim ownership of FFmpeg or relicense it.
Bundling these tools does not waive codec patent, royalty or other
obligations that may apply in your jurisdiction.

## QuickJS-NG

The app includes a compact QuickJS-NG executable built from pinned, unmodified
upstream source without mimalloc or other optional external libraries.
Its MIT license, original copyright notices, exact source and build script are
included. It executes yt-dlp's installed local EJS solver for YouTube challenges.
There is no Deno, Node.js or browser-engine dependency and no end-user runtime
download. Build-time compiler support retains its own notices, including the
GCC Runtime Library Exception where applicable.

## Redistributing YAYD

Keep YAYD's MIT notice, the bundled risk/privacy documents, third-party notices
and required source access with your distribution. Do not replace dependency
licenses with the project's MIT license. Verify requirements for any modified
libraries, additional dependencies, installers or distribution channels.

Original YAYD branding was produced for this project with AI assistance and
is included under MIT to the extent protectable. It intentionally avoids
YouTube and qBittorrent logos. No exclusive rights in third-party names,
trademarks, content or independently created similar artwork are claimed.

This notice is not a legal opinion or a guarantee of compliance in every
jurisdiction. The [Disclaimer](DISCLAIMER.md) preserves mandatory legal rights.
