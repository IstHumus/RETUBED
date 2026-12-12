"""Digests of the parts of a tool or package the converter actually uses (shared by bootstrap.py and the tests).

A folder pin is a list of (sub folder, suffixes) and the SHA-256 over their files (manifest.tree_digest per part,
combined in order). It lets a local, already-unpacked copy (a Unity project's package cache, an editor install) be
checked without its original archive.
"""
import os

from .manifest import tree_digest, text_digest


def parts_digest(root, parts):
    """parts: [[sub folder, [suffix, ...]], ...]; returns (digest, files)."""
    digests, files = [], 0
    for sub, suffixes in parts:
        d = os.path.join(root, *sub.split('/')) if sub else root
        if not os.path.isdir(d):
            return None, 0
        dg, n, _ = tree_digest(d, tuple(suffixes) if suffixes else None)
        digests.append(f'{sub}:{dg}')
        files += n
    return text_digest(*digests), files
