"""Read-only SQLite KB upgrade inventory; never imports runtime config or rewrites data."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


def inventory(path):
    path = Path(path).resolve(strict=True)
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        snapshots = [json.loads(row[0]) for row in db.execute('SELECT data FROM source_snapshots')] if 'source_snapshots' in tables else []
        blobs = {hashlib.sha256(s['content'].encode('utf8')).hexdigest() for s in snapshots if 'content' in s}
        return {'mode': 'dry-run-read-only', 'snapshotCount': len(snapshots),
                'legacyInlineSnapshots': sum('content' in s for s in snapshots),
                'legacyDistinctExactContents': len(blobs),
                'existingBlobs': db.execute('SELECT count(*) FROM source_blobs').fetchone()[0] if 'source_blobs' in tables else 0,
                'writes': 0}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    print(json.dumps(inventory(parser.parse_args().database), indent=2))
