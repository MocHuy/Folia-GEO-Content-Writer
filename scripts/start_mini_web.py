"""Initialize writable local data from committed snapshots, without network calls."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.review_mini_web import main as serve


def prepare(root, labels, seed=Path('/seed')):
    root, labels, seed = Path(root), Path(labels), Path(seed)
    if labels.resolve().is_relative_to(root.resolve()):
        raise ValueError('Evaluator labels must stay outside the runtime bundle')
    seed_root = seed / 'snapshots'
    if not (root / 'manifest.json').exists():
        # copytree can resume an interrupted initial copy without deleting local files.
        shutil.copytree(seed_root, root, dirs_exist_ok=True)
    if not labels.exists():
        # A separate existing corpus needs its own matching labels.
        import json
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        seed_labels = json.loads((seed / 'evaluator/labels.json').read_text(encoding='utf-8'))
        if not set(seed_labels['trap_ids']) <= {s['id'] for s in manifest['sources']}:
            raise ValueError('Existing corpus needs matching evaluator labels')
        labels.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(seed / 'evaluator/labels.json', labels)
    print('Mini-web ready from saved snapshots; no website downloads.', flush=True)


if __name__ == '__main__':
    prepare(Path('/snapshots'), Path('/evaluator/labels.json'))
    sys.argv = [sys.argv[0], '--root', '/snapshots', '--labels', '/evaluator/labels.json',
                '--host', '0.0.0.0', '--port', '8801']
    serve()
