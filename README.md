[![Discord](https://badgen.net/discord/online-members/zGVYf58)](https://discord.gg/zGVYf58)
![GitHub Release](https://img.shields.io/github/v/release/jackjpowell/uc-intg-yamaha-avr)
![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/jackjpowell/uc-intg-yamaha-avr/total)
<a href="#"><img src="https://img.shields.io/maintenance/yes/2026.svg"></a>
[![Buy Me A Coffee](https://img.shields.io/badge/Buy_Me_A_Coffee&nbsp;☕-FFDD00?logo=buy-me-a-coffee&logoColor=white&labelColor=grey)](https://buymeacoffee.com/jackpowell)

# Yamaha AVR integration for Remote Two/3

This integration is based on the [pyamaha](https://github.com/rsc-dev/pyamaha) library and uses the
[uc-integration-api](https://github.com/aitatoi/integration-python-library) to communicate with the Remote Two/3.

A [media player entity](https://github.com/unfoldedcircle/core-api/blob/main/doc/entities/entity_media_player.md)
is exposed to the Remote Two/3. A [Remote](https://github.com/unfoldedcircle/core-api/blob/main/doc/entities/entity_remote.md) is also created.

Supported versions:
- Network enabled Yamaha Receiver

Supported attributes:
- State (on, off, unknown)
- Source List
- Sound Modes

Supported commands:
- Turn on & off (device will be put into standby)
- Volume up / down
- Mute toggle
- Directional pad navigation and select
- Context menu
- Standard Key Commands
- Scenes



MusicCast speakers that omit `actual_volume` report volume on a 0–100 scale using
their raw volume and reported maximum (for example, 34 out of 60 reports 56).
This fallback applies regardless of the configured volume mode because those
speakers do not provide an actual dB value. Receivers that provide `actual_volume`
retain the selected display mode.

For receivers, **Relative** volume mode reports the AVR's dB value, including
half-dB values, from entity creation through volume-key and slider readback.
Slider commands are interpreted as 0–100 positions in either display mode and
mapped to the receiver's raw minimum, maximum, and step. **Absolute** retains the
existing numeric display conversion.

Relative-mode slider display is experimental: the Remote receives dB feedback
while slider commands use percentages, following the HTP-1 integration approach.
To verify it, select Relative and compare the volume-key display with the AVR,
then check slider movement and the position after receiver feedback arrives.
If the slider position is incorrect, use Absolute while compatibility is assessed.

### Audio adjustments and sensors

Number entities provide **Bass**, **Treble**, **Subwoofer**, **Dialogue** (level),
and **Dialogue lift** adjustments when the receiver advertises the corresponding
function and valid minimum, maximum, and step values. Limits come from that
model's main-zone `getFeatures` response; controls with missing or invalid ranges
are omitted. Controls also appear after a receiver recovers from an offline
startup. Definitions are initialized once per receiver instance and reused across
reconnects; restart the integration to rediscover changed capabilities.
Set a precise value or increment/decrement by the advertised step;
values outside the range or between steps are rejected.

Bass and treble writes preserve the other channel and current tone-control mode.
If the AVR uses automatic tone control, switch it to manual on the AVR for those
settings to take effect. Writes refresh values from the receiver, and existing
readable sensors remain available. DTS dialogue control remains a sensor because
the pinned pyamaha library has no setter for it.

The **Sleep timer** sensor is a `duration` in `min`, reporting the AVR's configured
sleep setting rather than a countdown. Custom sensor labels **Subwoofer**,
**Dialogue**, and **Decoder** keep activity layouts compact. Link Audio Delay stays
a select of supported modes. The Volume sensor retains the raw Yamaha value and
has no dB label.

### Network

- The Yamaha AVR device must be on the same network subnet as the Remote. 
- When using DHCP: a static IP address reservation for the Yamaha AVR device(s) is recommended.

### Yamaha AVR device

- A Yamaha AVR that is network enabled is required to use the integration. Please refer to the yamaha library #TODO for additional information on supported models. 

## Usage

### Docker
```
docker run -d \
  --name Yamaha \
  --network host \
  -v $(pwd)/<local_directory>:/config \
  --restart unless-stopped \
  -e UC_INTEGRATION_HTTP_PORT=9090 \
  ghcr.io/jackjpowell/uc-intg-yamaha-avr:latest
```

### Docker Compose

```
services:
  yamaha:
    container_name: Yamaha
    image: ghcr.io/jackjpowell/uc-intg-yamaha-avr:latest
    network_mode: host
    volumes:
      - ./<local_directory>:/config
    environment:
      - UC_INTEGRATION_HTTP_PORT=9090
    restart: unless-stopped
```

Container startup uses `/opt/venv/bin/python` explicitly. Existing deployments may
retain a custom command or an older `PATH` after an image upgrade. Remove the
persisted command override, or set it to
`/opt/venv/bin/python -u intg-yamaha-avr/driver.py`. Recreate the container while
preserving the existing `/config` bind mount or volume; do not delete configuration.

### Install on Remote

- Download tar.gz file from Releases section of this repository
- Upload the file to the remove via the integrations tab (Requires Remote Beta)

### Setup (For Development)

- Install Python 3.14 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
- Install the locked runtime and development tools:

```shell
uv sync --locked
```

`pyproject.toml` declares dependencies; `uv.lock` locks them for development, CI,
and Docker. Python 3.11 remains the declared application minimum; builds use 3.14
from `.python-version`. Change dependencies with `uv add LIBRARY` or
`uv add --dev TOOL` and commit both files. Packaging tools live in the separate
`build` group. Run tools with `uv run --locked`; see [Code Style](docs/code_guidelines.md).

To develop with automatic reload:

```shell
docker compose -f dev/compose.yaml up --build
```

This mounts the source at `/app` and keeps dependencies in `/opt/venv`. Configuration
persists in the `yamaha-config` volume. Rebuild after dependency changes. Update
`.python-version` and both Docker base images together when changing Python.

For running a separate integration driver on your network for Remote Two/3, the configuration in file
[driver.json](driver.json) needs to be changed:

- Change `name` to easily identify the driver for discovery & setup  with Remote Two/3 or the web-configurator.
- Optionally add a `"port": 8090` field for the WebSocket server listening port.
    - Default port: `9090`
    - This is also overrideable with environment variable `UC_INTEGRATION_HTTP_PORT`

### Run

```shell
UC_CONFIG_HOME=./ uv run --locked python intg-yamaha-avr/driver.py
```

See available [environment variables](https://github.com/unfoldedcircle/integration-python-library#environment-variables)
in the Python integration library to control certain runtime features like listening interface and configuration directory.

The configuration file is loaded & saved from the path specified in the environment variable `UC_CONFIG_HOME`.
Otherwise, the `HOME` path is used or the working directory as fallback.

The client name prefix used for pairing can be set in ENV variable `UC_CLIENT_NAME`. The hostname is used by default.

## Versioning

We use [SemVer](http://semver.org/) for versioning. For the versions available, see the
[tags and releases in this repository](https://github.com/jackjpowell/uc-intg-yamaha-avr/releases).

### Releases

The **Build & Release** workflow follows `uc-intg-demo` and delegates to
[`JackJPowell/uc-intg-build@v1`](https://github.com/JackJPowell/uc-intg-build/tree/v1).
It runs the configured pytest, Ruff, and mypy checks before packaging and publication.

Push a `v<version>` tag or run the workflow manually with a version such as `1.2.5`
(without `v`). For manual publication, the `v<version>` tag must already exist and
point to the commit selected for the run. Keep `driver.json` and `pyproject.toml`
versions in sync and add release notes under `## v<version>` in `CHANGELOG.md`.
The shared workflow validates the tag, source, metadata, native libraries, and
archive before publishing a non-draft release. Images remain at
`ghcr.io/jackjpowell/uc-intg-yamaha-avr` for AMD64 and ARM64, with `latest` and the
version's `v<version>` tag.

The shared builder uses Python from `.python-version` and the committed `uv.lock`.
Like the demo, Yamaha passes `--strip --collect-all zeroconf` to PyInstaller. Its
ARM64 runner is Ubuntu 24.04; the mandatory glibc symbol check rejects binaries
requiring a version above the explicitly configured **2.38** ceiling. A build that
fails this check needs a compatible interpreter or native library build; do not
raise the ceiling to bypass it.

The repository name supplies the default image and archive names. The archive is
`uc-intg-yamaha-avr-<version>-aarch64.tar.gz`. It extracts directly to
`driver.json`, `bin/driver`, and `bin/_internal/`. The checksum asset remains
`yamaha_avr_driver.hash`. Release notes use the matching changelog section; the
shared workflow falls back to GitHub-generated notes if that section is absent.

Dependabot checks the uv manifest/lockfile, GitHub Actions (including the shared
workflow), and both Dockerfiles weekly. Review Python version changes together
with `.python-version` and both Docker base images.

Before accepting a release, run the ARM64 workflow, inspect the interpreter,
bootloader, and bundled native libraries for the glibc 2.38 target, and test on
that device. [PyInstaller does not bundle glibc](https://www.pyinstaller.org/en/stable/usage.html#making-gnu-linux-apps-forward-compatible).
Local x86 builds do not establish ARM64 or device compatibility. Validate both
Docker architectures without publishing when checking changes locally.

## Changelog

The major changes found in each new release are listed in the [changelog](CHANGELOG.md)
and under the GitHub [releases](https://github.com/jackjpowell/uc-intg-yamaha-avr/releases).

## Contributions

Please read the [contribution guidelines](CONTRIBUTING.md) before opening a pull request.

## License

This project is licensed under the [**Mozilla Public License 2.0**](https://choosealicense.com/licenses/mpl-2.0/).
See the [LICENSE](LICENSE) file for details.
