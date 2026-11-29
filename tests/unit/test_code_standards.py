"""Enforce the code standards that linters do not: sizes, folder READMEs, no import cycles."""

import ast
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from tests.factories import ROOT

PACKAGE = ROOT / "src" / "buzztap"
MAX_FILE_LINES = 300
MAX_FUNCTION_LINES = 40


def modules() -> dict[str, Path]:
    found = {}
    for path in PACKAGE.rglob("*.py"):
        parts = list(path.relative_to(PACKAGE.parent).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        found[".".join(parts)] = path
    return found


def imports(path: Path, known: dict[str, Path]) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                submodule = f"{node.module}.{alias.name}"
                names.add(submodule if submodule in known else node.module)
    return names & set(known)


def test_no_circular_imports():
    known = modules()
    graph = {name: imports(path, known) - {name} for name, path in known.items()}
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as error:
        raise AssertionError(f"import cycle: {' -> '.join(error.args[1])}") from error


def test_files_stay_small():
    too_long = {}
    for path in PACKAGE.rglob("*.py"):
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > MAX_FILE_LINES:
            too_long[path.relative_to(ROOT).as_posix()] = lines
    assert too_long == {}


def test_functions_stay_small():
    too_long = []
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                if length > MAX_FUNCTION_LINES:
                    too_long.append(f"{path.name}:{node.name} ({length} lines)")
    assert too_long == []


def test_every_folder_has_a_readme():
    folders = [PACKAGE, ROOT / "config", ROOT / "docs", ROOT / "tests"]
    folders += [init.parent for init in PACKAGE.glob("*/__init__.py")]
    missing = [str(f.relative_to(ROOT)) for f in folders if not (f / "README.md").is_file()]
    assert missing == []
