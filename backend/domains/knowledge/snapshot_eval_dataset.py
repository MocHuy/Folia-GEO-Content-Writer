"""Compatibility adapter for evaluator snapshot modes; gold stays evaluator-only."""
from .miniweb_eval_dataset import file_hash, load_miniweb

def load_snapshot_eval():
    return load_miniweb()
