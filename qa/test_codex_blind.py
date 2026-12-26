import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from . import codex_blind as cb
except ImportError:
    import codex_blind as cb


class BlindTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "lines.json"
        self.draft = self.root / "draft.json"
        self.arm = self.root / "arm.json"
        self.out = self.root / "packet.json"
        self.vault = self.root / "vault"
        self.line = dict(start_ms=1, end_ms=2, zh="不去")
        cb.save(self.source, [self.line])
        self.meta = dict(project="p", source="part", segment="s", version="1", origin="independent",
                         start_ms=0, end_ms=3, offset_ms=0, source_sha256=cb.digest(self.source.read_bytes()))
        self.ref = dict(self.line, id=1, asr=[], meaning="không đi", speaker="A", listener="B",
                        address="bạn", names="—", numbers="—", negation="不", variants="chẳng đi",
                        evidence="source #1", confidence="medium", unknown="—")
        self.item = dict(self.line, id=1, speaker="A", listener="B", vi="chẳng đi", model="secret")

    def freeze(self):
        self.draft.write_bytes(cb.encode(dict(meta=self.meta, rows=[self.ref])))
        self.path = cb.lock(self.vault, self.source, self.draft)

    def issue(self):
        self.arm.write_bytes(cb.encode(dict(meta=self.meta, rows=[self.item])))
        cb.packet(self.path, self.path.stem, self.source, self.arm, self.out)

    def test_cli_lock_and_packet(self):
        def cli(*args, error=None):
            result = subprocess.run(
                [sys.executable, Path(cb.__file__).resolve(), *args], cwd=self.root,
                capture_output=True, text=True, timeout=10,
            )
            if error is None:
                self.assertEqual(result.returncode, 0, result.stderr)
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
            return result.stdout.strip()

        cb.save(self.draft, dict(meta=self.meta, rows=[self.ref]))
        path = Path(cli("lock", self.vault, self.source, self.draft))
        self.assertEqual(path.stem, cb.digest(path.read_bytes()))
        for sha, project, error in [
            ("0" * 64, "p", "Reference does not match pinned SHA-256"),
            (path.stem, "q", "Wrong scope"),
            (path.stem, "p", None),
        ]:
            self.arm.write_bytes(cb.encode(dict(meta=dict(self.meta, project=project), rows=[self.item])))
            cli("packet", path, sha, self.source, self.arm, self.out, error=error)
            if error:
                self.assertFalse(self.out.exists())
                self.assertFalse(list(path.parent.glob("*.issued-*")))

        self.assertEqual(cb.read(self.out)[0]["candidate"]["vi"], self.item["vi"])
        receipt, = path.parent.glob("*.issued-*")
        original = receipt.read_bytes()
        again = self.root / "again.json"
        cli("packet", path, path.stem, self.source, self.arm, again, error="FileExistsError")
        self.assertFalse(again.exists())
        self.assertEqual(receipt.read_bytes(), original)

    def test_single_anonymous_candidate(self):
        self.meta["origin"] = "retrospective"
        self.freeze()
        self.issue()
        self.assertEqual(cb.read(self.out)[0]["origin"], "retrospective")
        self.assertNotIn("secret", self.out.read_text(encoding="utf8"))
        self.assertEqual(cb.read(self.out)[0]["candidate"]["vi"], "chẳng đi")
        self.out = self.root / "again"
        self.item["model"] = "renamed"
        with self.assertRaises(FileExistsError):
            self.issue()

    def test_append_only(self):
        self.freeze()
        self.meta.update(segment="s2", version="2")
        with self.assertRaises(ValueError):
            self.freeze()
        self.meta.update(start_ms=3, end_ms=6, offset_ms=3)
        self.ref.update(start_ms=4, end_ms=5)
        self.freeze()
        self.assertEqual(len(list(self.vault.rglob("*.json"))), 2)

    def test_wrong_scope_or_time(self):
        self.freeze()
        for obj, key, value in [(self.meta, "project", "q"), (self.meta, "version", "2"),
                                (self.item, "id", 2), (self.item, "start_ms", 0), (self.item, "zh", "去")]:
            before = obj[key]
            obj[key] = value
            with self.assertRaises(ValueError):
                self.issue()
            obj[key] = before
        self.source.write_bytes(b"[]")
        with self.assertRaises(ValueError):
            self.issue()

    def test_missing_evidence(self):
        self.ref.update(evidence=" — ", confidence="high")
        with self.assertRaises(ValueError):
            self.freeze()
        self.ref["evidence"] = cb.UNKNOWN
        with self.assertRaises(ValueError):
            self.freeze()
        self.ref.update({k: cb.UNKNOWN for k in cb.FIELDS[:8]}, confidence="unknown", unknown="thiếu nguồn")
        self.freeze()

    def test_tampered(self):
        self.freeze()
        self.path.write_bytes(b"[]")
        with self.assertRaises(ValueError):
            self.issue()
