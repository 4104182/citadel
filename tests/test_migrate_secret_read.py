from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

if "psycopg" not in sys.modules:
    psycopg_stub = types.ModuleType("psycopg")
    psycopg_stub.Error = type("Error", (Exception,), {})
    psycopg_stub.Connection = object
    psycopg_stub.connect = lambda **kwargs: kwargs
    sys.modules["psycopg"] = psycopg_stub

from citadel import migrate


class MigrateSecretReadTests(unittest.TestCase):
    def test_reads_regular_utf8_password_file_and_strips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pgpass"
            path.write_text("  s3cr3t-pass\n", encoding="utf-8")
            self.assertEqual(migrate._read_password_file(str(path)), "s3cr3t-pass")

    def test_rejects_oversized_password_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pgpass"
            path.write_bytes(b"a" * (migrate.MAX_PASSWORD_BYTES + 1))
            with self.assertRaises(migrate.MigrationError):
                migrate._read_password_file(str(path))

    def test_rejects_symlink_password_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            target.write_text("secret", encoding="utf-8")
            link = Path(tmp) / "link"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                migrate._read_password_file(str(link))

    def test_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "pipe"
            os.mkfifo(fifo)
            with self.assertRaises(migrate.MigrationError):
                migrate._read_password_file(str(fifo))

    def test_connect_uses_read_password_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pgpass"
            path.write_text("pw-ok\n", encoding="utf-8")
            env = {
                "PGUSER": "citadel",
                "PGDATABASE": "citadel",
                "PGPASSWORD_FILE": str(path),
            }
            with mock.patch.dict(os.environ, env, clear=True):
                with mock.patch.object(migrate.psycopg, "connect", return_value="conn") as conn_mock:
                    result = migrate._connect()
            self.assertEqual(result, "conn")
            self.assertEqual(conn_mock.call_args.kwargs["password"], "pw-ok")


if __name__ == "__main__":
    unittest.main()
