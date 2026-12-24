import tempfile
import unittest
from pathlib import Path

from gpt_bridge.workspace_search import (
    classify_search_results,
    extract_search_query,
    parse_workspace_index,
    search_workspace_files,
)

SAMPLE_INDEX = """\
WORKSPACE: example
DIRECTORIES: 3
FILES: 5

example/
├── README.md
├── scripts/
│   ├── README.md
│   └── deploy.py
└── docs/
    ├── README.md
    └── architecture.md
"""


class WorkspaceSearchTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.index_path = Path(self.temp_dir.name) / "workspace-index.txt"
        self.index_path.write_text(SAMPLE_INDEX, encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_tree(self):
        files = parse_workspace_index(self.index_path)

        self.assertEqual(len(files), 5)
        self.assertIn("README.md", files)
        self.assertIn("scripts/README.md", files)
        self.assertIn("docs/architecture.md", files)

    def test_exact_search(self):
        results = search_workspace_files(
            "README.md", self.index_path
        )

        self.assertEqual(len(results), 3)
        self.assertTrue(
            all(item["match_type"] == "exact" for item in results)
        )

    def test_typo_reame(self):
        results = search_workspace_files(
            "reame", self.index_path
        )

        self.assertTrue(results)
        self.assertIn(
            "README.md",
            [item["path"] for item in results],
        )

    def test_typo_redme(self):
        results = search_workspace_files(
            "redme", self.index_path
        )

        self.assertTrue(results)
        self.assertIn(
            "README.md",
            [item["path"] for item in results],
        )

    def test_directory_context(self):
        results = search_workspace_files(
            "scripts README", self.index_path
        )

        self.assertTrue(
            any(item["path"] == "scripts/README.md" for item in results)
        )

    def test_empty_query(self):
        results = search_workspace_files(
            "   ", self.index_path
        )

        self.assertEqual(results, [])

    def test_single_result_is_selected(self):
        results = search_workspace_files(
            "architecture", self.index_path
        )

        decision = classify_search_results(results)

        self.assertEqual(decision["status"], "selected")
        self.assertEqual(
            decision["selection"]["path"],
            "docs/architecture.md",
        )

    def test_multiple_readmes_are_ambiguous(self):
        results = search_workspace_files(
            "README", self.index_path
        )

        decision = classify_search_results(results)

        self.assertEqual(decision["status"], "ambiguous")
        self.assertIsNone(decision["selection"])
        self.assertEqual(len(decision["candidates"]), 3)

    def test_typo_with_multiple_results_is_ambiguous(self):
        results = search_workspace_files(
            "reame", self.index_path
        )

        decision = classify_search_results(results)

        self.assertEqual(decision["status"], "ambiguous")

    def test_no_results(self):
        decision = classify_search_results([])

        self.assertEqual(decision["status"], "not_found")

    def test_extract_readme_filename(self):
        self.assertEqual(
            extract_search_query(
                "Leia README.md e faça um resumo."
            ),
            "README.md",
        )

    def test_extract_typo_filename(self):
        self.assertEqual(
            extract_search_query(
                "Leia o arquivo reame."
            ),
            "reame",
        )

    def test_extract_quoted_path(self):
        self.assertEqual(
            extract_search_query(
                'Leia o arquivo "config/readme.md".'
            ),
            "config/readme.md",
        )

    def test_extract_directory_path(self):
        self.assertEqual(
            extract_search_query(
                "Leia docs/architecture.md."
            ),
            "docs/architecture.md",
        )

if __name__ == "__main__":
    unittest.main()
