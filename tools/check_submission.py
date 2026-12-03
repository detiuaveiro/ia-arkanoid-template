"""Check that a group repository is ready to submit (also used by the evaluation harness).

    python tools/check_submission.py [REPO] [--final] [--run] [--json]

Errors (exit 1): README identification table missing or not filled in, no student.py, syntax error, library not in pyproject.toml, forbidden call.
Warnings: fewer than three members in the table, edited game files, no --name option, no presentation.pdf (--final).
`--run` starts the real server and the agent for a few seconds (smoke test). Standard library only (Python 3.10+).
"""

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

OFFICIAL = ("server", "viewer", "maps", "config.json", "consts.py")
MANIFEST = Path(__file__).with_name("official_files.json")
FORBIDDEN_MODULES = {
    "subprocess",
    "socket",
    "requests",
    "urllib",
    "urllib3",
    "http",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
}
FORBIDDEN_CALLS = {"os.system", "os.popen", "eval", "exec"}
LOCAL = {"agents", "server", "viewer", "tools", "consts", "student"}  # packages of the repository itself


def find_student(repo: Path) -> Path | None:
    """`agents/student.py` first, else `student.py` in the root."""
    for rel in ("agents/student.py", "student.py"):
        if (repo / rel).is_file():
            return repo / rel
    return None


def declared_libraries(repo: Path) -> set[str]:
    """Top-level import names of the dependencies declared in pyproject.toml (name normalised, `-` -> `_`)."""
    text = (repo / "pyproject.toml").read_text(encoding="utf-8") if (repo / "pyproject.toml").is_file() else ""
    block = re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.S)
    names = {
        re.split(r"[\s<>=!~;\[]", s.strip().strip("\"'"), maxsplit=1)[0]
        for s in (block.group(1).split(",") if block else [])
    }
    names = {n.lower().replace("-", "_") for n in names if n}
    return names | {"pygame" for n in names if n.startswith("pygame")}


def local_modules(repo: Path) -> set[str]:
    """Top-level modules and packages that live in the repository (root and agents/)."""
    names = set(LOCAL)
    for base in (repo, repo / "agents"):
        names |= {p.stem for p in base.glob("*.py")} | {p.name for p in base.iterdir() if (p / "__init__.py").is_file()}
    return names


def check_identification(repo: Path) -> list[tuple[str, str]]:
    """The README table of group members: a name column and a mechanographic number column, filled in."""
    readme = repo / "README.md"
    text = readme.read_text(encoding="utf-8", errors="ignore") if readme.is_file() else ""
    columns: tuple[int, int] | None = None
    found = False
    complete, incomplete = 0, 0
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        if not line.strip().startswith("|"):
            columns = None
            continue
        cells = [c.strip(" *_`") for c in line.strip().strip("|").split("|")]
        if columns is None:
            name = next((i for i, c in enumerate(cells) if re.search(r"\b(name|nome)\b", c, re.I)), None)
            number = next((i for i, c in enumerate(cells) if re.search(r"mec|number|n[uú]mero|n\.?\s?º", c, re.I)), None)
            if name is not None and number is not None and name != number:
                columns, found = (name, number), True
            continue
        if all(re.fullmatch(r":?-*:?", c) for c in cells):
            continue
        name_cell, number_cell = (cells[i] if i < len(cells) else "" for i in columns)
        if re.search(r"[^\W\d_]{2}", name_cell) and re.fullmatch(r"\d{5,6}", number_cell):
            complete += 1
        else:
            incomplete += 1
    if not found:
        return [("ERROR", "README.md has no identification table (columns: Name, Mechanographic number)")]
    if incomplete or not complete:
        return [("ERROR", "README.md identification table is not filled in (a name and a 5-6 digit number per row)")]
    if complete < 3:
        return [("WARN", f"README.md identification table lists {complete} of the three group members")]
    return []


def check_source(
    path: Path, libs: set[str], only_student: bool = False, local: set[str] | None = None
) -> list[tuple[str, str]]:
    """Static findings of one student file: [(level, message)], level is ERROR or WARN."""
    out: list[tuple[str, str]] = []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError) as exc:
        return [("ERROR", f"{path.name} cannot be parsed: {exc}")]
    allowed = set(sys.stdlib_module_names) | libs | {"__future__"} | (LOCAL if local is None else local)
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module.split(".")[0]]
            if (
                only_student
                and node.module.split(".")[0] == "agents"
                and node.module not in ("agents.base_agent", "agents")
            ):
                out.append(
                    (
                        "ERROR",
                        f"line {getattr(node, 'lineno', 0)}: imports {node.module}, which is not an official file",
                    )
                )
        for name in names:
            if name in FORBIDDEN_MODULES:
                out.append(("ERROR", f"line {getattr(node, 'lineno', 0)}: forbidden module {name}"))
            elif name not in allowed:
                out.append(("ERROR", f"line {getattr(node, 'lineno', 0)}: library {name} is not in pyproject.toml"))
        if isinstance(node, ast.Call):
            fn = ast.unparse(node.func)
            if fn in FORBIDDEN_CALLS:
                out.append(("ERROR", f"line {getattr(node, 'lineno', 0)}: forbidden call {fn}()"))
    text = path.read_text(encoding="utf-8")
    if path.name == "student.py" and "--name" not in text and "BaseAgent" not in text:
        out.append(("WARN", "no --name option and no BaseAgent: the agent must accept --name"))
    return out


def file_hashes(repo: Path) -> dict[str, str]:
    """sha256 of every official game file of a repository."""
    result: dict[str, str] = {}
    for item in OFFICIAL:
        base = repo / item
        files = (
            [base]
            if base.is_file()
            else sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        )
        for p in files:
            result[p.relative_to(repo).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return result


def check_repo(repo: Path, final: bool = False) -> list[tuple[str, str]]:
    """All static findings of a repository."""
    student = find_student(repo)
    if student is None:
        missing = ("ERROR", "no student.py (put it in the repository root or in agents/)")
        return [missing, *check_identification(repo)]
    out = [("INFO", f"agent file: {student.relative_to(repo)}")]
    if student.parent == repo:
        out.append(("WARN", "student.py should live in agents/ (the announced rule); the root is accepted for now"))
    out += check_source(student, declared_libraries(repo), local=local_modules(repo))
    alone = [
        m
        for lv, m in check_source(student, declared_libraries(repo), only_student=True)
        if lv == "ERROR" and m not in {x for _, x in out}
    ]
    if alone and not any(lv == "ERROR" for lv, _ in out):
        out.append(
            (
                "WARN",
                "the main evaluation run copies ONLY student.py into a clean template; "
                f"it needs helper files ({len(alone)} imports, e.g. {alone[0]}); "
                "put everything the agent needs into student.py, or it is evaluated in a second pass",
            )
        )
    out += check_identification(repo)
    if MANIFEST.is_file():
        official = json.loads(MANIFEST.read_text(encoding="utf-8"))
        mine = file_hashes(repo)
        edited = sorted(k for k, v in official.items() if k in mine and mine[k] != v)
        if edited:
            out.append(
                (
                    "WARN",
                    f"official game files differ from the template ({len(edited)}): "
                    f"{', '.join(edited[:5])}; merge upstream or open a PR",
                )
            )
    if final and not (repo / "presentation.pdf").is_file():
        out.append(("WARN", "presentation.pdf is missing (required in the final submission)"))
    return out


def smoke_run(repo: Path, seconds: float = 15.0, port: int = 8791) -> list[tuple[str, str]]:
    """Start the server and the agent for a few seconds: it must connect and not crash."""
    student = find_student(repo)
    if student is None:
        return [("ERROR", "no student.py to run")]
    cmd = (
        [sys.executable, "-m", "agents.student"] if student.parent.name == "agents" else [sys.executable, "student.py"]
    )
    server = subprocess.Popen(
        [sys.executable, "-m", "server.server", "--levels", "1", "--acceleration", "10", "--port", str(port)],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(2.0)
    agent = subprocess.Popen(
        [*cmd, "--server", f"ws://localhost:{port}/ws", "--name", "check"],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        agent.wait(timeout=seconds)
        crashed = agent.returncode != 0
    except subprocess.TimeoutExpired:
        crashed = False
    tail = ""
    if agent.poll() is None:
        agent.terminate()
    try:
        tail = (agent.communicate(timeout=5)[0] or "")[-400:]
    except subprocess.TimeoutExpired:
        agent.kill()
    server.terminate()
    log = server.communicate(timeout=5)[0] or ""
    if crashed:
        return [("ERROR", f"agent crashed: {tail.strip()}")]
    if "Started game session" not in log:
        return [("ERROR", "the agent never started a game (check --server and --name handling)")]
    return [("INFO", "smoke run ok: the agent connected and started a game")]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("repo", nargs="?", default=".")
    p.add_argument("--final", action="store_true", help="final submission: also require presentation.pdf")
    p.add_argument("--run", action="store_true", help="smoke run with the real server (15 s)")
    p.add_argument("--json", action="store_true", help="print the findings as JSON")
    p.add_argument("--write-manifest", action="store_true", help="(maintainers) store hashes of the official files")
    a = p.parse_args()
    repo = Path(a.repo).resolve()
    if a.write_manifest:
        MANIFEST.write_text(json.dumps(file_hashes(repo), indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return
    findings = check_repo(repo, a.final)
    if a.run and not any(level == "ERROR" and not text.startswith("README") for level, text in findings):
        findings += smoke_run(repo)
    if a.json:
        print(json.dumps([{"level": lv, "message": m} for lv, m in findings], indent=1))
    else:
        for level, message in findings:
            print(f"{level:5} {message}")
        print("READY" if not any(lv == "ERROR" for lv, _ in findings) else "NOT READY")
    sys.exit(1 if any(lv == "ERROR" for lv, _ in findings) else 0)


if __name__ == "__main__":
    main()
