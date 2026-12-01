#!/usr/bin/env python3
"""Report which of a skill's declared requirements are present. Never installs anything.

Run it with the Python interpreter you plan to use, because packages are checked in that interpreter:

    <python> scripts/check_requirements.py                       # the skill's own lists
    <python> scripts/check_requirements.py --for scripts/x.py    # only what x.py needs
    <python> scripts/check_requirements.py --requirements assets/<asset>/requirements.txt

Files read from the skill root (both optional):

requirements.txt        pip format, one pinned package per line. A trailing comment may carry
                        `import: <module>` (when the module name differs from the package),
                        `for: <glob>[, <glob>...]` (skill-relative files or topic tags that need it) and
                        `optional` (missing is a warning, not a failure).
requirements-tools.txt  one command-line tool per line: `name | minimum version or - | for: ... | get: ...`,
                        with `optional` allowed as an extra field.

Exit status: 0 when nothing required is missing, 1 otherwise. A version that differs from the pin is
reported but does not fail, because the pins record what was verified, not the only versions that work.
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
PIN = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*(?:==\s*([^\s;#]+))?")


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
        match = PIN.match(body)
        if not body.strip() or not match:
            continue
        name, pin = match.groups()
        extra = options(comment)
        module = extra["import"] or KNOWN_MODULES.get(name.lower()) or name.lower().replace("-", "_")
        packages.append({"name": name, "pin": pin, "module": module, **{k: extra[k] for k in ("for", "optional")}})
    return packages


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


def numbers(text):
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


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
                        help="pip-format file to check instead of the skill's requirements.txt (repeatable)")
    parser.add_argument("--tools", type=Path, help="tools file instead of the skill's requirements-tools.txt")
    parser.add_argument("--for", dest="targets", action="append", default=[],
                        help="skill-relative file or topic tag (e.g. printer) you are about to use; limits the check")
    parser.add_argument("--no-tool-versions", action="store_true", help="only check that tools are on PATH")
    args = parser.parse_args()

    package_files = args.requirements or [ROOT / "requirements.txt"]
    tool_file = args.tools or ROOT / "requirements-tools.txt"
    targets = [target.replace("\\", "/").lstrip("./") for target in args.targets]
    missing, notes = [], []

    print(f"Python: {sys.executable} ({sys.version.split()[0]})")
    for path in package_files:
        if not path.exists():
            continue
        for package in read_packages(path):
            if not applies(package, targets):
                continue
            label = f"{package['name']}" + (f"=={package['pin']}" if package["pin"] else "")
            if importlib.util.find_spec(package["module"]) is None:
                status = "optional, missing" if package["optional"] else "MISSING"
                (notes if package["optional"] else missing).append(("python", package["name"], package["pin"], ""))
            else:
                try:
                    installed = metadata.version(package["name"])
                except metadata.PackageNotFoundError:
                    installed = "unknown"
                status = "ok" if not package["pin"] or installed == package["pin"] else f"differs ({installed})"
            print(f"  [python] {label:42} {status}")

    if tool_file.exists():
        for tool in read_tools(tool_file):
            if not applies(tool, targets):
                continue
            label = tool["name"] + (f" >= {tool['minimum']}" if tool["minimum"] else "")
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
            print(f"  [tool]   {label:42} {status}")

    for heading, group in (("Required", missing), ("Optional (may need its own environment)", notes)):
        if not group:
            continue
        print(f"\n{heading}. Nothing was installed; ask the user before installing:")
        pip = [f"{name}=={pin}" if pin else name for kind, name, pin, _ in group if kind == "python"]
        if pip:
            print(f"  {sys.executable} -m pip install " + " ".join(pip))
        for kind, name, _, get in group:
            if kind == "tool":
                print(f"  {name}: {get or 'install from its official source'}")
    print("\nResult: " + ("missing required items" if missing else "all required items present"))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
