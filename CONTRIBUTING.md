# Contributing

Thanks for helping make the AP80 Pro-X less annoying to use.

## The one hard rule

**Never include proprietary content in a pull request.** No firmware images,
no `hiby_player` or other extracted binaries (patched or not), no extracted
UI resource files, no flash dumps. This repository distributes original
research, tools, and patch *scripts* only — users apply them to files pulled
from their own devices. PRs containing proprietary content cannot be merged,
no matter how useful.

## What helps most right now

1. **Test reports from other devices and firmware builds.** Does the
   legacy-ADB access path work on your unit? Do your stock file hashes match
   the 2023-07-17 values in the patch scripts? Even a negative result is
   valuable data — open an issue with your firmware version (from
   `VERSION.TXT` or the device About screen) and what you observed.
2. **Verification of the experimental items** in
   [docs/status.md](docs/status.md) — especially whether the cap-50 variant
   actually caps the displayed list.
3. **Porting knowledge.** If you have reverse-engineered adjacent HiBy-OS
   devices, comparisons of what differs on the AP80 Pro-X are very welcome.

## Expectations for code

- Patch scripts must remain **hash-verifying and version-strict**: refuse
  unknown inputs loudly rather than patching blind.
- Length-preserving patches only for binary modifications — anything needing
  control-flow changes needs a design discussion in an issue first.
- Tools stay dependency-light and portable (Linux primary).
- Update [docs/status.md](docs/status.md) honestly when your PR changes what
  is confirmed vs. experimental.
