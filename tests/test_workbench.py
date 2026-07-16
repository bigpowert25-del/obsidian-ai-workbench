import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import workbench


class WorkbenchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vault = workbench.DEFAULT_VAULT

    def test_index_contains_metadata_but_not_body(self) -> None:
        payload = workbench.build_index(self.vault)
        self.assertGreaterEqual(payload["note_count"], 5)
        encoded = str(payload)
        self.assertNotIn("这是隔离检索的对照笔记", encoded)
        self.assertIn("Obsidian AI 工作台", encoded)

    def test_project_candidates_do_not_leak_other_project(self) -> None:
        payload = workbench.build_index(self.vault)
        question = "Obsidian AI 工作台有哪些稳定结论和下一步？"
        project = workbench.detect_project(payload["entries"], question, None)
        candidates = workbench.project_candidates(payload["entries"], project, question, 5)
        self.assertEqual(project["project_id"], "obsidian-ai-workbench")
        self.assertTrue(candidates)
        self.assertTrue(
            all(entry.get("project_id") == "obsidian-ai-workbench" for _, entry in candidates)
        )

    def test_answer_contains_stable_conclusion_task_and_source(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = workbench.main(
                [
                    "--vault",
                    str(self.vault),
                    "ask",
                    "Obsidian AI 工作台有哪些稳定结论、来源和下一步？",
                    "--max-reads",
                    "4",
                ]
            )
        rendered = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("稳定结论：", rendered)
        self.assertIn("下一步：", rendered)
        self.assertIn("https://www.douyin.com/video/7659728689983384442", rendered)
        self.assertIn("按需读取", rendered)

    def test_path_escape_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            outside = Path(temporary) / "outside.md"
            outside.write_text("secret", encoding="utf-8")
            relative_escape = str(outside)
            with self.assertRaises(workbench.WorkbenchError):
                workbench.safe_note_path(self.vault, relative_escape)

    def test_external_vault_root_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(workbench.WorkbenchError):
                workbench.ensure_vault(Path(temporary))

    def test_sample_vault_validates(self) -> None:
        self.assertEqual(workbench.validate_vault(self.vault), [])


if __name__ == "__main__":
    unittest.main()
