# Third-party notices and redistribution

YAYD's own code and original assets use the [MIT License](LICENSE).
This does **not** relicense dependencies or grant rights to downloaded content.
YouTube, Google, qBittorrent, Qt, FFmpeg and other names/trademarks belong to
their respective owners; no affiliation or endorsement is claimed.

## Principal components

| Component | Role | Upstream licensing/source |
| --- | --- | --- |
| Python | Runtime | [PSF license and third-party notices](https://docs.python.org/3/license.html) |
| PySide6 and Shiboken6 | Qt Python bindings | [LGPL-3.0 / GPL alternatives](https://doc.qt.io/qtforpython-6/licenses.html), [source](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| Qt Core, Gui, Widgets and Network | Dynamically loaded UI libraries | [Qt licensing](https://www.qt.io/licensing/open-source-lgpl-obligations), [source](https://download.qt.io/archive/qt/) |
| yt-dlp | Metadata and downloads | [Unlicense/source](https://github.com/yt-dlp/yt-dlp) |
| yt-dlp-ejs | Local YouTube JS solver | [Unlicense, MIT and ISC notices/source](https://github.com/yt-dlp/ejs) |
| Deno | Separately installed local JS runtime | [MIT and upstream notices/source](https://github.com/denoland/deno) |
| imageio-ffmpeg | FFmpeg executable discovery in development installs | [BSD-2-Clause/source](https://github.com/imageio/imageio-ffmpeg) |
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

To avoid distributing such binaries without their full corresponding source,
**public YAYD app packages do not bundle FFmpeg**. They use a compatible
FFmpeg that you separately install and make available through your PATH or
`IMAGEIO_FFMPEG_EXE`. Development installations may use the binary provided
by the separately installed `imageio-ffmpeg` dependency.

Obtaining or redistributing an FFmpeg build is subject to that build's notices
and source obligations. YAYD does not claim ownership of FFmpeg or relicense it.
Installing it separately does not waive codec patent, royalty or other
obligations that may apply in your jurisdiction.

## Deno

Deno's own code uses MIT, but the executable also includes V8 and numerous
other dependencies with separate notices. Its upstream binary releases do not
currently supply a complete consolidated set of these notices
([upstream issue](https://github.com/denoland/deno/issues/13515)).
**Public YAYD packages therefore do not redistribute Deno.**
Install it separately and expose it through PATH or `YAYD_DENO_EXE`.

The build's notice index records Deno's own license for development/reference
only; it is not claimed to be a complete license inventory for a Deno binary.
Rebuilders who choose to bundle Deno must independently obtain and distribute
the full required third-party notices. Do not assume the runtime's top-level
MIT notice relicenses all dependencies.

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
