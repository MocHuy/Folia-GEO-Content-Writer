"""Public compatibility imports for the local store and demo workflow.

Persistence and migration live in storage/. Deterministic demo behavior lives
in demo.py; these names remain available for existing callers and tests.
"""

from .demo import TEMPLATE, demo_step, ground_demo, start
from .paths import ROOT
from .storage.workspace import Store

__all__ = ["Store", "ROOT", "TEMPLATE", "start", "demo_step", "ground_demo"]
