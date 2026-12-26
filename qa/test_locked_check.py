"""Offline negative cases for the production preflight."""
from pathlib import Path
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import locked_check as gate


class LockedCheckTests(unittest.TestCase):
    def test_sqlite_version_and_columns(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with self.assertRaisesRegex(ValueError, "version"):
            gate.schema(db)
        db.execute("pragma user_version=5")
        db.execute("create table settings(name text)")
        with self.assertRaisesRegex(ValueError, "schema"):
            gate.schema(db)

    def test_reject_matching_names_without_primary_key(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("pragma user_version=5")
        db.execute("create table settings(name TEXT, value TEXT NOT NULL)")
        with self.assertRaisesRegex(ValueError, "schema for settings"):
            gate.schema(db)

    def test_missing_catalog_and_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                gate.catalog(root)
            with patch.object(gate, "read", return_value=[dict(id="hai-dang", sample="../fake.wav")]):
                with self.assertRaisesRegex(ValueError, "sample"):
                    gate.catalog(root)

    @unittest.skipUnless(os.name == "nt", "Windows batch path")
    def test_same_wrapper_after_rust_canonicalization(self):
        expected = gate.fake_command()
        with patch.object(gate, "ROOT", Path("\\\\?\\" + str(gate.ROOT))):
            self.assertEqual(gate.fake_command(), expected)

    def test_missing_backend_import(self):
        with patch.dict("sys.modules", {"agy_autonomous": None}):
            with self.assertRaises(ImportError):
                gate.imports(gate.ROOT)


def negative_cases(folder, env):
    """Exercise invalid contracts without touching the locked fixture or starting a CLI."""
    from copy import deepcopy
    exe = gate.ROOT / "target/debug/qa.exe"
    manifest = folder / "qa-input.json"
    q = gate.read(manifest)

    def reject(expected):
        try:
            gate.verify("translate-locked", folder.name, exe)
        except ValueError as exc:
            gate.require(expected in str(exc), str(exc))
        else:
            raise AssertionError(f"Accepted bad {expected}")

    with patch.dict(os.environ, env, clear=True):
        with patch.dict(os.environ, DUB_QA_SHA256="bad"):
            reject("SHA-256")
        with patch.dict(os.environ, DUB_QA_MODEL="wrong-model"):
            reject("SQLite model")
        for key, value, expected in [
                ("model", "other", "job model"), ("project", "other", "Project"),
                ("source_sha", "bad", "source"), ("previous_job", "bad", "preceding"),
                ("rows", [[2, 0, 1]], "timestamps"), ("context", "bad", "context"),
                ("project_bible", "bad", "project_bible"), ("bible", "bad", "bible"),
                ("payload", "bad", "payload"), ("offline", False, "receipt"),
                ("frames", [], "frame"), ("exe", "wrong", "Rebuild")]:
            invalid = deepcopy(q)
            invalid[key] = value
            original = gate.read
            with patch.object(gate, "read", lambda p: invalid if p == manifest else original(p)):
                reject(expected)
    gate.require(not (folder.parent / ".started").exists(), "Preflight started a job")
