"""Run one inspected command with retained evidence; this is not an OS sandbox."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

# Keep credentials and live-test opt-ins out of inherited process environments.
INHERITED = ('PATH', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR')
RESERVED = {'HOME', 'CODEX_HOME'}


def run_check(command, cwd, evidence_dir, timeout=60, overrides=None, artifacts=()):
    cwd = Path(cwd).resolve(strict=True)
    if not cwd.is_dir() or not command:
        raise ValueError('A working directory and nonempty command are required')
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Timeout must be finite and positive')
    overrides = dict(overrides or {})
    if RESERVED.intersection(overrides):
        raise ValueError('Use application-specific state overrides rather than reserved home variables')
    paths = [Path(p) if Path(p).is_absolute() else cwd / p for p in artifacts]
    if any(p.exists() or p.is_symlink() for p in paths):
        raise ValueError('Expected artifacts must be absent before execution; use fresh output paths')
    evidence = Path(evidence_dir).resolve()
    evidence.mkdir(parents=True, exist_ok=False)
    environment = {k: os.environ[k] for k in INHERITED if k in os.environ}
    environment.update(overrides)
    result = {'command': list(command), 'cwd': str(cwd), 'timeout_seconds': timeout,
              'environment': environment, 'exit_code': None, 'status': 'fail',
              'stdout': 'stdout.log', 'stderr': 'stderr.log', 'artifacts': [],
              'semantic_validation': 'not performed by this helper'}
    started = time.monotonic()
    with (evidence / 'stdout.log').open('wb') as stdout, (evidence / 'stderr.log').open('wb') as stderr:
        try:
            process = subprocess.Popen(command, cwd=cwd, env=environment, stdout=stdout,
                                       stderr=stderr, start_new_session=(os.name == 'posix'))
        except FileNotFoundError as exc:
            result.update(status='blocked', reason='executable not found', error=str(exc))
        except OSError as exc:
            result.update(reason='process launch error', error=str(exc))
        else:
            try:
                result['exit_code'] = process.wait(timeout=timeout)
                result.update(status='pass' if process.returncode == 0 else 'fail',
                              reason='command completed' if process.returncode == 0 else 'command failed')
            except subprocess.TimeoutExpired:
                if os.name == 'posix':
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    process.kill()
                result.update(exit_code=process.wait(), reason='timeout', timed_out=True)
    result['elapsed_seconds'] = round(time.monotonic() - started, 6)
    for path in paths:
        item = {'path': str(path), 'nonempty_file': path.is_file() and path.stat().st_size > 0}
        if item['nonempty_file']:
            item['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif result['status'] == 'pass':
            result.update(status='fail', reason='expected nonempty output missing')
        result['artifacts'].append(item)
    (evidence / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cwd', required=True, type=Path)
    parser.add_argument('--evidence-dir', required=True, type=Path)
    parser.add_argument('--timeout', type=float, default=60)
    parser.add_argument('--env', action='append', default=[], metavar='NAME=NONSECRET_VALUE')
    parser.add_argument('--artifact', action='append', default=[])
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    overrides = {}
    for entry in args.env:
        key, sep, value = entry.partition('=')
        if not sep or not key:
            parser.error('--env requires NAME=NONSECRET_VALUE')
        overrides[key] = value
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    try:
        result = run_check(command, args.cwd, args.evidence_dir, args.timeout, overrides, args.artifact)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))
    return {'pass': 0, 'fail': 1, 'blocked': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
