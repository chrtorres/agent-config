#!/usr/bin/env python3
"""Run a heavy job (usually Blender) in its own memory-capped systemd scope.

On desktops that run systemd-oomd, a job that pushes memory pressure high can
get a different cgroup killed, such as the editor or terminal session. Running
the job as a transient user unit with MemoryMax makes an overflow kill only
that job. The unit also survives the calling shell exiting.

    run_capped.py --memory 9G --workdir <dir> --log <dir>/logs/build.log -- \
        blender -b -t 6 --python-exit-code 1 --python build.py

Options:
  --wait        block until the job ends and return its exit status
  --unit NAME   name the unit so `systemctl --user status NAME` can find it
  --dry-run     print the command as JSON without running it

Paths are made absolute: `systemd-run --same-dir` is ignored together with
`--wait`, and a relative path would resolve against the home directory.
Without systemd-run the job runs directly with a warning, uncapped.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def build_command(job, memory="9G", swap="1G", workdir=".", log=None, unit=None, wait=False):
    """Return the systemd-run argument list for `job` (a list of strings)."""
    workdir = str(Path(workdir).resolve())
    cmd = ["systemd-run", "--user", "--collect", "-p", f"WorkingDirectory={workdir}",
           "-p", f"MemoryMax={memory}", "-p", f"MemorySwapMax={swap}"]
    if unit:
        cmd += ["--unit", unit]
    if wait:
        cmd += ["--wait"]
    if log:
        log = str(Path(log).resolve())
        cmd += ["-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}"]
    resolved = [job[0]] + [str(Path(workdir, a).resolve()) if a.endswith((".py", ".sh", ".blend")) and not os.path.isabs(a)
                           else a for a in job[1:]]
    return cmd + resolved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--memory", default="9G")
    parser.add_argument("--swap", default="1G")
    parser.add_argument("--workdir", default=".")
    parser.add_argument("--log")
    parser.add_argument("--unit")
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("job", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    job = args.job[1:] if args.job[:1] == ["--"] else args.job
    if not job:
        parser.error("give the job after --")
    cmd = build_command(job, args.memory, args.swap, args.workdir, args.log, args.unit, args.wait)
    if args.dry_run:
        print(json.dumps(cmd))
        return 0
    if args.log:
        Path(args.log).resolve().parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("systemd-run") is None:
        print("warning: systemd-run not found; running uncapped", file=sys.stderr)
        return subprocess.call(job, cwd=args.workdir)
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
