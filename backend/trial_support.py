"""Shared diagnostic CLI parsing and size limit; no service imports."""
import argparse

MAX_PROFILE_BYTES = 262_144


class TrialParser(argparse.ArgumentParser):
    def error(self, message):
        # Do not echo unknown CLI arguments, which might contain private data.
        raise ValueError('invalid_arguments')
