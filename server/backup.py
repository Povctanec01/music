"""Atomic incremental snapshots. Never hard-link mutable source files."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from contextlib import closing


def signature(path):
    info = path.stat()
    return [info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def source_files(root):
    records = {}
    for directory, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith('.') and not (Path(directory) / d).is_symlink()]
        for name in names:
            path = Path(directory) / name
            if not name.startswith('.') and path.is_file() and not path.is_symlink():
                records[path.relative_to(root).as_posix()] = signature(path)
    return records


def snapshot(source, destination, keep=7):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if destination == source or source in destination.parents or destination in source.parents or keep < 1:
        raise ValueError('Backup destination must be separate from the music directory; retention must be positive')
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(destination, 0o700)
    # Only snapshots created by this program participate in retention and incremental copies.
    previous = []
    for path in sorted(destination.glob('snapshot-*')):
        if not path.is_dir() or path.is_symlink():
            continue
        try:
            candidate = json.loads((path / 'complete.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if candidate.get('application') == 'Music backup v1' and candidate.get('sourceRoot') == str(source):
            previous.append(path)
    manifest = json.loads((previous[-1] / 'complete.json').read_text(encoding='utf-8')) if previous else {}
    before = source_files(source)
    required = sum(info[0] for name, info in before.items() if manifest.get('files', {}).get(name, {}).get('source') != info)
    if shutil.disk_usage(destination).free < required + 256 * 1024 * 1024:
        raise OSError('Not enough free space for a complete backup')
    stage = Path(tempfile.mkdtemp(prefix='.incomplete-', dir=destination))
    complete = False
    try:
        files = {}
        for name, info in before.items():
            target = stage / 'music' / name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            old = manifest.get('files', {}).get(name)
            old_path = previous[-1] / 'music' / name if previous else None
            if old and old['source'] == info and old_path.is_file() and not old_path.is_symlink():
                os.link(old_path, target)
                checksum = old['sha256']
            else:
                origin = source / name
                with origin.open('rb') as input_file, target.open('xb') as output:
                    checksummer = hashlib.sha256()
                    for block in iter(lambda: input_file.read(1024 * 1024), b''):
                        output.write(block)
                        checksummer.update(block)
                    output.flush()
                    os.fsync(output.fileno())
                os.chmod(target, 0o600)
                if signature(origin) != info:
                    raise RuntimeError('Music changed during backup; retry later')
                checksum = checksummer.hexdigest()
            files[name] = {'source': info, 'sha256': checksum}
        db_path = source / '.accounts.sqlite3'
        if db_path.exists():
            with closing(sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True)) as db, closing(sqlite3.connect(stage / 'accounts.sqlite3')) as copy:
                db.backup(copy)
                if copy.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise RuntimeError('Account database backup failed integrity check')
            os.chmod(stage / 'accounts.sqlite3', 0o600)
        if source_files(source) != before:
            raise RuntimeError('Music collection changed during backup; retry later')
        metadata = {'application': 'Music backup v1', 'format': 1, 'sourceRoot': str(source), 'created': datetime.now(timezone.utc).isoformat(), 'files': files}
        (stage / 'complete.json').write_text(json.dumps(metadata, ensure_ascii=False), encoding='utf-8')
        os.chmod(stage / 'complete.json', 0o600)
        name = 'snapshot-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        final = destination / name
        stage.rename(final)
        complete = True
        for stale in (previous + [final])[:-keep]:
            if stale.resolve().parent != destination or stale.is_symlink():
                raise ValueError('Unsafe backup retention path')
            shutil.rmtree(stale)
        return {'snapshot': str(final), 'files': len(files), 'bytes': sum(info[0] for info in before.values())}
    finally:
        if not complete and stage.exists() and stage.resolve().parent == destination:
            shutil.rmtree(stage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='/srv/music')
    parser.add_argument('--destination', default='/var/backups/music')
    parser.add_argument('--keep', type=int, default=7)
    args = parser.parse_args()
    # Backup files contain credentials and personal music.
    os.umask(0o077)
    # Serialize timer and manual invocations; interrupted runs leave no completed snapshot.
    destination = Path(args.destination).resolve()
    source = Path(args.source).resolve(strict=True)
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError('Backup destination must be separate from source')
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (destination / '.lock').open('a') as lock:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(snapshot(source, destination, args.keep)))
