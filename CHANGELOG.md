# Yamaha Integration for Unfolded Circle Remote — Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## v1.4.2

### Added

- Updated setup flow

## v1.4.1

### Fixed
- Prevent the receiver from appearing connected when loading its initial status or supported controls fails.
- Detect receiver and HTTP errors during connection so failed attempts can be retried instead of showing incorrect or missing settings.

## v1.4.0

### Fixed
- Prevent duplicate receiver initialization when multiple connection requests arrive at once.
- Load receiver state before announcing a successful connection so controls reflect the receiver's current settings.

## 1.3.2

### Fixed
- Roll back the relative-volume slider experiment and restore setup guidance to select Absolute for the R3 slider; retain the MusicCast volume fix.
- Normalize Absolute receiver feedback to the same 0–100 range used by slider commands, and avoid floating-point truncation errors in percentage feedback.

## v1.3.1

### Added
- Model-specific number controls for bass, treble, subwoofer trim, dialogue level, and dialogue lift, using receiver-advertised ranges and steps.

### Changed
- Report Sleep timer as a duration in minutes and add compact Subwoofer, Dialogue, and Decoder sensor labels.

### Fixed
- Potential fix for R3 slider and relative volume
- MusicCast speakers without `actual_volume` now report normalized volume instead of a constant 80, using the reported maximum during polling and command readback (#20, #21).
- Keep sensor values and discovered select options independent for each configured AVR.

## v1.2.5 - 2026-07-10

### Fixed
- HDMI Output 1 and Output 2 off commands now send `enable=false` to the receiver instead of enabling the output

---

## v1.2.4 - 2026-04-04

### Fixed
- Select entities are now always registered regardless of whether their option list has been populated, ensuring they appear correctly on first-time setup

---

## v1.2.3 - 2026-03-24

### Added
- **Surround Decoder Type** and **Auro-Matic Preset** select entities restored — backed by new `set_surr_decoder_type` and `set_auro_matic_preset` methods added to pyamaha

### Changed
- Navigation-only option values (`prev`, `next`, `toggle`) are now filtered out of all select option lists at connection time, so only directly settable values are presented
- `Auro-3D Listening Mode` select removed — those programs are redundant with entries already present in the Sound Program list
- `Tone Control Mode` select removed — requires additional bass/treble arguments incompatible with a single-option select

---

## v1.2.2 - 2026-03-11

### Fixed

- Corrected a bug where select entity would trigger connection timeouts

---

## v1.2.0 - 2026-03-09

### Added
- **Select entities** — 5 new select entities exposed per receiver, each backed by real option lists fetched from the receiver's features API at connection time. Selects not supported by a given receiver are omitted automatically:
  - **Sound Program** — choose from all supported surround/DSP modes (e.g. Munich, Vienna, Standard, Straight, etc.)
  - **Surround Decoder Type** — Auto, Dolby Surround, DTS Neural:X, Auro-3D, etc.
  - **Link Control** — Speed, Standard, Stability
  - **Link Audio Delay** — Audio Sync, Balanced, Lip Sync
  - **Auro-Matic Preset** — Small, Medium, Large, Movie, Speech, etc.

---


## v0.1.0 - 2025-01-22

### Added
- First release. Control Yamaha clients on your local network from your Unfolded Circle Remote.
