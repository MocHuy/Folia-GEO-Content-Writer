"""Offline startup contracts for the committed mini-web seed."""

from backend.paths import ROOT as PROJECT_ROOT
import json
from pathlib import Path

import pytest

from scripts.start_mini_web import prepare

SEED = PROJECT_ROOT / 'data/mini-web-seed'


def test_fresh_install_copies_snapshots_and_separate_labels(tmp_path):
    root, labels = tmp_path / 'snapshots', tmp_path / 'evaluator/labels.json'
    prepare(root, labels, SEED)
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    traps = json.loads(labels.read_text(encoding='utf-8'))['trap_ids']
    assert len(traps) == 10
    assert set(traps) <= {s['id'] for s in manifest['sources']}
    for source in manifest['sources']:
        assert (root / 'pages' / (source['id'] + '.html')).is_file()
        if source.get('raw_html_path'):
            assert '\\' not in source['raw_html_path']
            assert (root / source['raw_html_path']).is_file()
    assert not (root / 'labels.json').exists()


def test_existing_data_is_preserved(tmp_path):
    root, labels = tmp_path / 'snapshots', tmp_path / 'evaluator/labels.json'
    prepare(root, labels, SEED)
    manifest = root / 'manifest.json'
    manifest.write_text('{"sources": []}', encoding='utf-8')
    labels.write_text('{"trap_ids": []}', encoding='utf-8')
    prepare(root, labels, SEED)
    assert manifest.read_text() == '{"sources": []}'
    assert json.loads(labels.read_text()) == {'trap_ids': []}


def test_labels_cannot_be_inside_runtime(tmp_path):
    with pytest.raises(ValueError, match='outside'):
        prepare(tmp_path, tmp_path / 'labels.json', SEED)
