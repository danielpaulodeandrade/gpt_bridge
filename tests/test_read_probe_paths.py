import tempfile
import unittest
from pathlib import Path

from gpt_bridge.workspace_access import resolve_requested_file


class ResolveRequestedFileTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp_dir.name)

        for filename in [
            ".env",
            ".env.local",
            ".env.production",
            ".env.example",
            "settings.py",
        ]:
            (self.workspace / filename).write_text(
                "test",
                encoding="utf-8",
            )

        config = self.workspace / "config"
        config.mkdir()

        (config / ".env.production").write_text(
            "test",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_blocks_env(self):
        with self.assertRaisesRegex(ValueError, r"\.env"):
            resolve_requested_file(
                "Leia `.env`",
                str(self.workspace),
            )

    def test_blocks_env_local(self):
        with self.assertRaisesRegex(ValueError, r"\.env"):
            resolve_requested_file(
                "Leia `.env.local`",
                str(self.workspace),
            )

    def test_blocks_nested_env_production(self):
        with self.assertRaisesRegex(ValueError, r"\.env"):
            resolve_requested_file(
                "Leia `config/.env.production`",
                str(self.workspace),
            )

    def test_blocks_absolute_env(self):
        env_path = self.workspace / ".env"

        with self.assertRaisesRegex(ValueError, r"\.env"):
            resolve_requested_file(
                f"Leia `{env_path}`",
                str(self.workspace),
            )

    def test_allows_env_example(self):
        selection = resolve_requested_file(
            "Leia `.env.example`",
            str(self.workspace),
        )

        self.assertEqual(
            Path(selection["file_path"]),
            (self.workspace / ".env.example").resolve(),
        )

    def test_allows_regular_python_file(self):
        selection = resolve_requested_file(
            "Leia `settings.py`",
            str(self.workspace),
        )

        self.assertEqual(
            Path(selection["file_path"]),
            (self.workspace / "settings.py").resolve(),
        )


if __name__ == "__main__":
    unittest.main()