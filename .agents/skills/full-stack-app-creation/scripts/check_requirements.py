#!/usr/bin/env python3
"""Report which of a skill's declared requirements are present. Never installs anything.

Run it with the Python interpreter you plan to use, because packages are checked in that interpreter:

    <python> scripts/check_requirements.py                       # the skill's own lists
    <python> scripts/check_requirements.py --for scripts/x.py    # only what x.py (or a topic tag) needs
    <python> scripts/check_requirements.py --requirements requirements-mocap.txt --constraints constraints-mocap.txt
    <python> scripts/check_requirements.py --requirements assets/<asset>/requirements.txt

Files read from the skill root (all optional), following pip's requirements + constraints convention:

requirements.txt        what is allowed: one package per line with a tested minimum (`numpy>=1.26.4`) and
                        an upper bound only where a real incompatibility is known. A trailing comment may
                        carry `import: <module>` (module name differs from the package), `for: <glob>[, ...]`
                        (skill-relative files or topic tags that need it) and `optional`.
constraints.txt         what was verified: exact `name==version` pins from the last full verification.
                        Use with pip's -c option to reproduce that environment exactly.
requirements-tools.txt  command-line tools: `name | minimum version or - | for: ... | get: ... | optional`.

Exit status: 0 when every required item is present and satisfies its requirement, 1 otherwise. A version
that satisfies the requirement but differs from constraints.txt is reported as a note, not a failure.
If anything is missing, show the list to the user and ask before installing; this script only suggests.
"""
import argparse
import fnmatch
import importlib.metadata as metadata
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Packages whose import name differs from the distribution name, so plain asset files need no annotation.
KNOWN_MODULES = {
    "pillow": "PIL", "scikit-image": "skimage", "pyserial": "serial", "websocket-client": "websocket",
    "opencv-python": "cv2", "opencv-python-headless": "cv2", "opencv-contrib-python": "cv2",
    "opencv-contrib-python-headless": "cv2", "onnxruntime-gpu": "onnxruntime", "absl-py": "absl",
    "protobuf": "google.protobuf", "python-dateutil": "dateutil", "fonttools": "fontTools", "pyyaml": "yaml",
    "beautifulsoup4": "bs4",
}
NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)$")
CLAUSE = re.compile(r"^(==|!=|>=|<=|>|<|~=)\s*([0-9][^\s]*)$")


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def numbers(text):
    """Release numbers of a version string, padded so 2.5 and 2.5.0 compare equal."""
    parts = [int(part) for part in re.findall(r"\d+", text.split("+")[0])[:4]]
    return tuple(parts + [0] * (4 - len(parts)))


def satisfies(version, clauses):
    found = numbers(version)
    for op, wanted in clauses:
        target = numbers(wanted)
        if op == "~=":
            # Compatible release: >= wanted and same leading release segments except the last one.
            keep = max(1, len(re.findall(r"\d+", wanted)) - 1)
            if found < target or found[:keep] != target[:keep]:
                return False
            continue
        ok = {"==": found == target, "!=": found != target, ">=": found >= target,
              "<=": found <= target, ">": found > target, "<": found < target}[op]
        if not ok:
            return False
    return True


def options(comment):
    """Parse `import: x; for: a, b; optional` style annotations from a trailing comment."""
    found = {"import": None, "for": [], "optional": False}
    for part in re.split(r"[;|]", comment):
        part = part.strip()
        if part == "optional":
            found["optional"] = True
        elif part.startswith("import:"):
            found["import"] = part.split(":", 1)[1].strip()
        elif part.startswith("for:"):
            found["for"] = [glob.strip() for glob in part.split(":", 1)[1].split(",") if glob.strip()]
    return found


def read_packages(path):
    packages = []
    for line in path.read_text().splitlines():
        body, _, comment = line.partition("#")
        body = body.split(";", 1)[0].strip()  # drop environment markers
        if not body or body.startswith("-"):
            continue
        match = NAME.match(body)
        if not match:
            continue
        name, _, spec = match.groups()
        clauses = []
        for clause in filter(None, (part.strip() for part in spec.split(","))):
            parsed = CLAUSE.match(clause)
            if not parsed:
                raise ValueError(f"{path.name}: cannot read version clause {clause!r} for {name}")
            clauses.append(parsed.groups())
        extra = options(comment)
        module = extra["import"] or KNOWN_MODULES.get(name.lower()) or name.lower().replace("-", "_")
        packages.append({"name": name, "clauses": clauses, "spec": spec.replace(" ", ""), "module": module,
                         "for": extra["for"], "optional": extra["optional"]})
    return packages


def read_constraints(path):
    """Map canonical package name to its exact verified version."""
    pins = {}
    if path and path.exists():
        for package in read_packages(path):
            exact = [wanted for op, wanted in package["clauses"] if op == "=="]
            if exact:
                pins[canonical(package["name"])] = exact[0]
    return pins


def read_tools(path):
    tools = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        fields = [field.strip() for field in line.split("|")]
        tool = {"name": fields[0], "minimum": None, "for": [], "get": "", "optional": False}
        if len(fields) > 1 and fields[1] not in ("", "-"):
            tool["minimum"] = fields[1]
        for field in fields[2:]:
            if field == "optional":
                tool["optional"] = True
            elif field.startswith("for:"):
                tool["for"] = [glob.strip() for glob in field[4:].split(",") if glob.strip()]
            elif field.startswith("get:"):
                tool["get"] = field[4:].strip()
        tools.append(tool)
    return tools


def applies(entry, targets):
    if not targets or not entry["for"]:
        return True
    return any(fnmatch.fnmatch(target, glob) for target in targets for glob in entry["for"])


def tool_version(name):
    for flag in ("--version", "version", "-V"):
        try:
            done = subprocess.run([name, flag], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            continue
        match = re.search(r"\d+(?:\.\d+)+", done.stdout + done.stderr)
        if match:
            return match.group(0)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--requirements", type=Path, action="append", default=[],
                        help="requirements file to check instead of the skill's requirements.txt (repeatable)")
    parser.add_argument("--constraints", type=Path,
                        help="exact verified versions (default: constraints.txt beside the first requirements file)")
    parser.add_argument("--tools", type=Path, help="tools file instead of the skill's requirements-tools.txt")
    parser.add_argument("--for", dest="targets", action="append", default=[],
                        help="skill-relative file or topic tag (e.g. printer) you are about to use; limits the check")
    parser.add_argument("--no-tool-versions", action="store_true", help="only check that tools are on PATH")
    args = parser.parse_args()

    package_files = args.requirements or [ROOT / "requirements.txt"]
    constraint_file = args.constraints or package_files[0].with_name("constraints.txt")
    pins = read_constraints(constraint_file)
    tool_file = args.tools or ROOT / "requirements-tools.txt"
    targets = [target.replace("\\", "/").lstrip("./") for target in args.targets]
    missing, notes = [], []

    print(f"Python: {sys.executable} ({sys.version.split()[0]})")
    if pins:
        print(f"Verified versions: {constraint_file.name}")
    for path in package_files:
        if not path.exists():
            continue
        for package in read_packages(path):
            if not applies(package, targets):
                continue
            label = package["name"] + package["spec"]
            verified = pins.get(canonical(package["name"]))
            group = notes if package["optional"] else missing
            if importlib.util.find_spec(package["module"]) is None:
                status = "optional, missing" if package["optional"] else "MISSING"
                group.append(("python", package["name"], package["spec"], ""))
            else:
                try:
                    installed = metadata.version(package["name"])
                except metadata.PackageNotFoundError:
                    installed = None  # provided under another distribution name, e.g. another OpenCV build
                if installed and not satisfies(installed, package["clauses"]):
                    status = f"{'optional, ' if package['optional'] else ''}DOES NOT SATISFY ({installed})"
                    group.append(("python", package["name"], package["spec"], ""))
                elif installed and verified and installed != verified:
                    status = f"ok ({installed}; verified {verified})"
                else:
                    status = f"ok ({installed or 'provided by another package'})"
            print(f"  [python] {label:36} {status}")

    if tool_file.exists():
        for tool in read_tools(tool_file):
            if not applies(tool, targets):
                continue
            label = tool["name"] + (f">={tool['minimum']}" if tool["minimum"] else "")
            if shutil.which(tool["name"]) is None:
                status = "optional, missing" if tool["optional"] else "MISSING"
                (notes if tool["optional"] else missing).append(("tool", tool["name"], tool["minimum"], tool["get"]))
            elif tool["minimum"] and not args.no_tool_versions:
                found = tool_version(tool["name"])
                if found is None:
                    status = "found (version unknown)"
                elif numbers(found) < numbers(tool["minimum"]):
                    status = f"TOO OLD ({found})"
                    missing.append(("tool", tool["name"], tool["minimum"], tool["get"]))
                else:
                    status = f"ok ({found})"
            else:
                status = "ok"
            print(f"  [tool]   {label:36} {status}")

    constraint_arg = f" -c {constraint_file}" if pins else ""
    for heading, group in (("Required", missing), ("Optional (may need its own environment)", notes)):
        if not group:
            continue
        print(f"\n{heading}. Nothing was installed; ask the user before installing:")
        pip = [f"'{name}{spec}'" for kind, name, spec, _ in group if kind == "python"]
        if pip:
            print(f"  {sys.executable} -m pip install " + " ".join(pip) + constraint_arg)
        for kind, name, _, get in group:
            if kind == "tool":
                print(f"  {name}: {get or 'install from its official source'}")
    print("\nResult: " + ("missing or unsatisfied required items" if missing else "all required items present"))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
