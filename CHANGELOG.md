# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Binary-safe ADB `sync:` push/pull support in `legacy_adb`, replacing fragile
  pseudo-terminal/hex transfer as the primary file-transfer path.
- Verified top-strip icon fix in `patch_resources.py`: index 3 of the
  songs-list module icon now uses the clock/recent normal and focus images in
  both module-label layouts.

### Changed

- The cap-50 Latest-added SQL variant is now verified on device; controlled
  scan testing confirmed newest-first behaviour and the approximately
  50-entry cap.

## [0.1.0] - 2026-11-28

Initial public release.

### Added

- `legacy_adb` — libusb ADB client implementing the legacy split-write USB
  framing required by the AP80 Pro-X gadget, with batch exec/pull/push/probe
  operations; `adb_probe` low-level diagnostic
- Firmware analysis tools: dependency-light UBIFS extractor for
  `update.upt`, MIPS ELF disassembly helper with `.dynsym` fallback
- Sorting mod patch scripts, hash-verified byte-exact against the on-device
  proven state: `patch_hiby_player_sql.py` (base variant proven on device;
  `--cap50` experimental) and `patch_resources.py` (songlist layout, listview
  clone, 12 language files)
- Documentation: firmware analysis, root-ADB access walkthrough, media
  database schema reference, sorting-mod guide, prior-art survey, project
  status page
- Build CI for the C tools

[0.1.0]: https://github.com/aozerbe/hidizs-ap80pro-x-mods/releases/tag/v0.1.0
