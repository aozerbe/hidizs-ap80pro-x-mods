#!/usr/bin/env python3
"""gen_install_batch.py — generate legacy-ADB batch files for the AP80 Unified Theme.

Produces batch files in generated/batches/:
  backup.batch          pull all stock files into backup-stock/ (for a stock device)
  backup-missing.batch  pull ONLY stock files not already in backup-stock/ (safe
                        incremental backup when upgrading from an earlier theme version)
  install-push.batch    push modded files as *.tmp + single consolidated sha256sum report
  install-commit.batch  rename all *.tmp into place (run only after verifying hashes)
  rollback-push.batch   push backups back as *.tmp + single consolidated sha256sum report
  rollback-commit.batch rename rollback *.tmp into place + remove net-new arrow.png

Never overwrite live files directly: legacy sync SEND unlinks the target on
write, so everything goes through temp-then-rename per docs/adb-access.md.
"""

import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'generated')
BATCHES = os.path.join(OUT, 'batches')
BACKUP_DIR = os.path.join(OUT, 'backup-stock')

DEVICE_PREFIX = {
    'litegui/': '/usr/resource/litegui/',
    'layout/': '/usr/resource/layout/',
}

NET_NEW = {
    'litegui/theme1/screensavers/arrow.png',
    'litegui/theme1/launcher/doom.png',
    'litegui/theme1/launcher/doom_s.png',
}


def asset_map():
    entries = []
    for top in ('litegui', 'layout'):
        root_dir = os.path.join(OUT, top)
        if not os.path.isdir(root_dir):
            continue
        for root, _, files in os.walk(root_dir):
            for f in sorted(files):
                rel = os.path.relpath(os.path.join(root, f), OUT)
                dev = None
                for prefix, mount in DEVICE_PREFIX.items():
                    if rel.startswith(prefix):
                        dev = mount + rel[len(prefix):]
                        break
                if dev is not None:
                    entries.append((rel, dev))
    return sorted(entries)


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def main():
    os.makedirs(BATCHES, exist_ok=True)
    for d in ('verify', 'commit', 'verify-rb', 'commit-rb'):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
    entries = asset_map()
    for rel, _ in entries:
        if rel not in NET_NEW:
            os.makedirs(os.path.dirname(os.path.join(BACKUP_DIR, rel)), exist_ok=True)
    gen_hash = {rel: sha(os.path.join(OUT, rel)) for rel, _ in entries}

    # backup.batch (full stock backup) & backup-missing.batch (incremental)
    full_bk = []
    miss_bk = []
    for rel, dev in entries:
        if rel in NET_NEW:
            continue
        line = f'pull\tbackup-stock/{rel}\t{dev}'
        full_bk.append(line)
        bk_path = os.path.join(BACKUP_DIR, rel)
        if not (os.path.isfile(bk_path) and os.path.getsize(bk_path) > 0):
            miss_bk.append(line)
    open(os.path.join(BATCHES, 'backup.batch'), 'w').write('\n'.join(full_bk) + '\n')
    open(os.path.join(BATCHES, 'backup-missing.batch'), 'w').write(('\n'.join(miss_bk) + '\n') if miss_bk else '')

    # install-push.batch: push *.tmp, then verify all hashes in compact shell chunks
    push_lines = [f'push\t{rel}\t{dev}.tmp' for rel, dev in entries]
    chunk = 25
    for idx in range(0, len(entries), chunk):
        part = entries[idx:idx + chunk]
        targets = ' '.join(f'{dev}.tmp' for _, dev in part)
        push_lines.append(f'exec\tverify/chunk_{idx // chunk:02d}.out\tbusybox sha256sum {targets}')
    open(os.path.join(BATCHES, 'install-push.batch'), 'w').write('\n'.join(push_lines) + '\n')

    # install-commit.batch: atomic mv *.tmp -> target in compact shell chunks + sync
    commit_lines = []
    for idx in range(0, len(entries), chunk):
        part = entries[idx:idx + chunk]
        cmds = ' && '.join(f'mv {dev}.tmp {dev}' for _, dev in part)
        commit_lines.append(f'exec\tcommit/chunk_{idx // chunk:02d}.out\t{cmds}')
    commit_lines.append('exec\tcommit/sync.out\tsync')
    open(os.path.join(BATCHES, 'install-commit.batch'), 'w').write('\n'.join(commit_lines) + '\n')

    # rollback batches
    rb_entries = [(rel, dev) for rel, dev in entries if rel not in NET_NEW]
    rb_push = [f'push\tbackup-stock/{rel}\t{dev}.tmp' for rel, dev in rb_entries]
    for idx in range(0, len(rb_entries), chunk):
        part = rb_entries[idx:idx + chunk]
        targets = ' '.join(f'{dev}.tmp' for _, dev in part)
        rb_push.append(f'exec\tverify-rb/chunk_{idx // chunk:02d}.out\tbusybox sha256sum {targets}')
    open(os.path.join(BATCHES, 'rollback-push.batch'), 'w').write('\n'.join(rb_push) + '\n')

    rb_commit = []
    for idx in range(0, len(rb_entries), chunk):
        part = rb_entries[idx:idx + chunk]
        cmds = ' && '.join(f'mv {dev}.tmp {dev}' for _, dev in part)
        rb_commit.append(f'exec\tcommit-rb/chunk_{idx // chunk:02d}.out\t{cmds}')
    for rel, dev in entries:
        if rel in NET_NEW:
            rb_commit.append(f'exec\tcommit-rb/rm_netnew.out\trm -f {dev}')
    rb_commit.append('exec\tcommit-rb/sync.out\tsync')
    open(os.path.join(BATCHES, 'rollback-commit.batch'), 'w').write('\n'.join(rb_commit) + '\n')

    # expected-hash cheat sheet
    with open(os.path.join(BATCHES, 'expected-sha256.txt'), 'w') as f:
        for rel, dev in entries:
            f.write(f'{gen_hash[rel]}  {dev}.tmp\n')

    print(f'{len(entries)} files mapped ({len(miss_bk)} not yet in backup-stock/); batches written to {BATCHES}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
