"""Keep the skill's requirement lists in step with what its Python code imports."""
import ast
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_requirements as checker  # noqa: E402

# Modules provided by Blender's bundled Python, not by pip.
BLENDER = {"bpy", "bmesh", "mathutils", "bpy_extras", "gpu", "gpu_extras", "addon_utils", "idprop", "bl_math"}
SKIP_DIRS = {"vendor", "node_modules", "__pycache__", ".venv"}


def own_requirement_dirs():
    """Asset folders that declare their own requirements are checked with their own file."""
    return [path.parent for path in ROOT.glob("assets/*/requirements.txt")]


def python_files():
    separate = own_requirement_dirs()
    for path in ROOT.rglob("*.py"):
        if SKIP_DIRS & set(path.relative_to(ROOT).parts):
            continue
        if any(folder in path.parents for folder in separate):
            continue
        yield path


def local_modules():
    names = set()
    for path in ROOT.rglob("*.py"):
        names.add(path.stem)
        names.update(part for part in path.relative_to(ROOT).parts[:-1])
    return names


def imported_modules(path):
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), str(path))):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


def requirement_files():
    """requirements.txt and requirements-<group>.txt, paired with constraints.txt / constraints-<group>.txt."""
    for path in sorted(ROOT.glob("requirements*.txt")):
        if path.name == "requirements-tools.txt":
            continue
        yield path, path.with_name(path.name.replace("requirements", "constraints", 1))


class RequirementListTests(unittest.TestCase):
    def test_every_third_party_import_is_declared(self):
        declared = {package["module"] for path, _ in requirement_files() for package in checker.read_packages(path)}
        ignore = set(sys.stdlib_module_names) | BLENDER | local_modules() | {"__future__"}
        undeclared = {}
        for path in python_files():
            for module in imported_modules(path) - ignore - declared:
                undeclared.setdefault(module, []).append(str(path.relative_to(ROOT)))
        self.assertEqual(undeclared, {}, "add these to requirements.txt")

    def test_ranges_with_matching_verified_constraints(self):
        for path, constraints in requirement_files():
            pins = checker.read_constraints(constraints)
            for package in checker.read_packages(path):
                with self.subTest(file=path.name, package=package["name"]):
                    self.assertNotIn("==", [op for op, _ in package["clauses"]],
                                     "requirements files hold ranges; exact versions go in the constraints file")
                    verified = pins.get(checker.canonical(package["name"]))
                    self.assertIsNotNone(verified, f"add the verified version to {constraints.name}")
                    self.assertTrue(checker.satisfies(verified, package["clauses"]),
                                    f"{constraints.name} pins {verified}, outside {package['spec']}")

    def test_lists_parse_and_checker_runs(self):
        if (ROOT / "requirements-tools.txt").exists():
            for tool in checker.read_tools(ROOT / "requirements-tools.txt"):
                self.assertTrue(tool["name"])
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_requirements.py"), "--no-tool-versions"],
                              capture_output=True, text=True, timeout=120)
        self.assertIn(done.returncode, (0, 1), done.stderr)
        self.assertIn("Result:", done.stdout)
        self.assertNotIn("Successfully installed", done.stdout)


if __name__ == "__main__":
    unittest.main()
