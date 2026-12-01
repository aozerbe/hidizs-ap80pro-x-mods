#!/usr/bin/env python3
"""gen_install_batch.py — generate legacy-ADB batch files for the AP80 Unified-inspired theme.

Produces four batch files in generated/batches/:
  backup.batch          pull stock files into generated/batches/backup-stock/ (run once, keep safe)
  install-push.batch    push modded files as *.tmp + on-device sha256sum report
  install-commit.batch  rename *.tmp into place (run only after verifying hashes vs manifest)
  rollback-push.batch   push backups back as *.tmp + hash report
  rollback-commit.batch rename rollback *.tmp into place

Never overwrite live files directly: the legacy sync service unlinks the target
on SEND, so everything goes through temp-then-rename per docs/adb-access.md.
"""

import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'generated')
BATCHES = os.path.join(OUT, 'batches')

DEVICE_PREFIX = {
    'litegui/': '/usr/resource/litegui/',
    'layout/': '/usr/resource/layout/',
}

# (generated relative path, device absolute path)
def asset_map():
    entries = []
    for root, _, files in os.walk(OUT):
        for f in sorted(files):
            if f in ('manifest.txt',) or 'batches' in root:
                continue
            rel = os.path.relpath(os.path.join(root, f), OUT)
            dev = None
            for prefix, mount in DEVICE_PREFIX.items():
                if rel.startswith(prefix):
                    dev = mount + rel[len(prefix):]
                    break
            if dev is None:
                continue
            entries.append((rel, dev))
    return sorted(entries)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    os.makedirs(BATCHES, exist_ok=True)
    entries = asset_map()
    # hashes of generated outputs keyed by rel
    gen_hash = {rel: sha(open(os.path.join(OUT, rel), 'rb').read()) for rel, _ in entries}

    # backup.batch: pull every stock target that exists on device (arrow is net-new, still harmless if pull fails)
    lines = []
    for rel, dev in entries:
        if rel.endswith('screensavers/arrow.png'):
            continue  # net-new file, nothing to back up; a failed pull aborts the batch
        lines.append(f'pull\tbackup-stock/{rel}\t{dev}')
    open(os.path.join(BATCHES, 'backup.batch'), 'w').write('\n'.join(lines) + '\n')

    # install-push.batch: push tmp + hash report
    lines = []
    for rel, dev in entries:
        lines.append(f'push\t{rel}\t{dev}.tmp')
    for rel, dev in entries:
        lines.append(f'exec\tverify/{rel.replace("/", "__")}.out\tsha256sum {dev}.tmp')
    open(os.path.join(BATCHES, 'install-push.batch'), 'w').write('\n'.join(lines) + '\n')

    # install-commit.batch: rename into place
    lines = [f'exec\tcommit/{rel.replace("/", "__")}.out\tmv {dev}.tmp {dev}' for rel, dev in entries]
    open(os.path.join(BATCHES, 'install-commit.batch'), 'w').write('\n'.join(lines) + '\n')

    # rollback batches: push backups back (arrow gets deleted instead)
    lines = []
    for rel, dev in entries:
        if rel.endswith('screensavers/arrow.png'):
            continue
        lines.append(f'push\tbackup-stock/{rel}\t{dev}.tmp')
    for rel, dev in entries:
        if rel.endswith('screensavers/arrow.png'):
            continue
        lines.append(f'exec\tverify-rb/{rel.replace("/", "__")}.out\tsha256sum {dev}.tmp')
    open(os.path.join(BATCHES, 'rollback-push.batch'), 'w').write('\n'.join(lines) + '\n')

    lines = []
    for rel, dev in entries:
        if rel.endswith('screensavers/arrow.png'):
            lines.append(f'exec\tcommit-rb/arrow.out\trm -f {dev}')
        else:
            lines.append(f'exec\tcommit-rb/{rel.replace("/", "__")}.out\tmv {dev}.tmp {dev}')
    open(os.path.join(BATCHES, 'rollback-commit.batch'), 'w').write('\n'.join(lines) + '\n')

    # expected-hash cheat sheet for the user
    with open(os.path.join(BATCHES, 'expected-sha256.txt'), 'w') as f:
        for rel, dev in entries:
            f.write(f'{gen_hash[rel]}  {dev}.tmp\n')
    print(f'{len(entries)} files mapped; batches written to {BATCHES}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
