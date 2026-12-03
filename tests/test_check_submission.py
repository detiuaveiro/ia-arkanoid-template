"""Tests for tools/check_submission.py (submission readiness checker)."""

import tempfile
import unittest
from pathlib import Path

from tools.check_submission import (
    check_repo,
    check_source,
    declared_libraries,
    file_hashes,
    find_student,
    local_modules,
)

PYPROJECT = "dependencies = [\n" + '    "numpy>=2.0.0",\n    "websockets>=16.0",\n' + '    "pygame>=2.5.0",\n]\n'


def make_repo(root: Path, student: str, where: str = "student.py") -> Path:
    (root / "agents").mkdir()
    (root / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (root / "README.md").write_text("Members: 11111 22222 33333", encoding="utf-8")
    (root / where).write_text(student, encoding="utf-8")
    return root


class CheckSubmissionTests(unittest.TestCase):
    def test_declared_libraries(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            make_repo(Path(d), "")
            self.assertEqual(declared_libraries(Path(d)), {"numpy", "websockets", "pygame"})

    def test_find_student_prefers_agents(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = make_repo(Path(d), "x = 1")
            (root / "agents" / "student.py").write_text("y = 2", encoding="utf-8")
            self.assertEqual(find_student(root), root / "agents" / "student.py")

    def test_ready_repo(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = make_repo(Path(d), "import json\nimport numpy\nfrom agents.base_agent import BaseAgent\n")
            self.assertFalse([f for f in check_repo(root) if f[0] == "ERROR"])

    def test_missing_student(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "agents").mkdir()
            self.assertEqual(check_repo(Path(d))[0][0], "ERROR")

    def test_unknown_library_and_forbidden_module(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = make_repo(Path(d), "import torch\nimport subprocess\nexec('1')\n")
            messages = " ".join(m for lv, m in check_repo(root) if lv == "ERROR")
            self.assertIn("torch", messages)
            self.assertIn("subprocess", messages)
            self.assertIn("exec", messages)

    def test_helper_module_is_local_but_flagged_for_evaluation(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = make_repo(Path(d), "import brain\nfrom agents.base_agent import BaseAgent\n")
            (root / "brain.py").write_text("x = 1", encoding="utf-8")
            self.assertIn("brain", local_modules(root))
            findings = check_repo(root)
            self.assertFalse([f for f in findings if f[0] == "ERROR"])
            self.assertTrue([m for lv, m in findings if lv == "WARN" and "ONLY student.py" in m])

    def test_syntax_error(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "student.py"
            path.write_text("def (:", encoding="utf-8")
            self.assertEqual(check_source(path, set())[0][0], "ERROR")

    def test_file_hashes_cover_official_files(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "consts.py").write_text("A = 1", encoding="utf-8")
            (Path(d) / "maps").mkdir()
            (Path(d) / "maps" / "level1.json").write_text("{}", encoding="utf-8")
            self.assertEqual(set(file_hashes(Path(d))), {"consts.py", "maps/level1.json"})
