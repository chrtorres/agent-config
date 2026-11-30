"""Synthetic execution tests; no downloaded repository or service required."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('run_check', ROOT / 'scripts/run_check.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class RunnerTests(unittest.TestCase):
    def run_synthetic(self, code, **kwargs):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        cwd = Path(temporary.name)
        result = m.run_check([sys.executable, '-c', code], cwd, cwd / 'evidence', **kwargs)
        retained = json.loads((cwd / 'evidence/result.json').read_text())
        self.assertEqual(retained, result)
        return result, cwd

    def test_success_retains_separate_streams_and_artifact(self):
        result, cwd = self.run_synthetic("from pathlib import Path; import sys; print('synthetic stdout'); print('synthetic stderr', file=sys.stderr); Path('report.json').write_text('{\"synthetic\": true}')", artifacts=['report.json'])
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['exit_code'], 0)
        self.assertIn('synthetic stdout', (cwd / 'evidence/stdout.log').read_text())
        self.assertIn('synthetic stderr', (cwd / 'evidence/stderr.log').read_text())
        self.assertEqual(len(result['artifacts'][0]['sha256']), 64)
        self.assertIn('not performed', result['semantic_validation'])

    def test_zero_exit_without_output_fails(self):
        result, _ = self.run_synthetic("print('wrapper says done')", artifacts=['missing.json'])
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(result['status'], 'fail')

    def test_nonzero_exit_with_output_still_fails(self):
        result, _ = self.run_synthetic("from pathlib import Path; Path('report').write_text('synthetic'); raise SystemExit(7)", artifacts=['report'])
        self.assertEqual(result['exit_code'], 7)
        self.assertEqual(result['status'], 'fail')

    def test_missing_executable_is_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            result = m.run_check([str(Path(d) / 'synthetic-missing-executable')], d, Path(d) / 'evidence')
            self.assertEqual(result['status'], 'blocked')
            self.assertIsNone(result['exit_code'])

    def test_timeout_is_failure_and_retained(self):
        result, _ = self.run_synthetic('import time; time.sleep(30)', timeout=0.15)
        self.assertEqual(result['status'], 'fail')
        self.assertTrue(result['timed_out'])
        self.assertIsNotNone(result['exit_code'])

    @unittest.skipUnless(os.name == 'posix', 'process-group cleanup is POSIX-specific')
    def test_timeout_terminates_child_process_group(self):
        child = "import time; from pathlib import Path; time.sleep(0.5); Path('escaped').write_text('child survived')"
        code = "import subprocess,sys,time; from pathlib import Path; child=subprocess.Popen([sys.executable,'-c'," + repr(child) + "]); Path('spawned').write_text(str(child.pid)); time.sleep(30)"
        result, cwd = self.run_synthetic(code, timeout=0.2)
        self.assertEqual(result['status'], 'fail')
        self.assertTrue((cwd / 'spawned').is_file())
        time.sleep(0.65)
        self.assertFalse((cwd / 'escaped').exists())

    def test_only_allowlisted_environment_and_explicit_overrides(self):
        with patch.dict(os.environ, {'SYNTHETIC_REVIEW_SECRET': 'synthetic-sensitive-value', 'SYNTHETIC_LIVE_OPT_IN': '1'}):
            result, cwd = self.run_synthetic("import os,json; print(json.dumps({k:os.environ.get(k) for k in ['SYNTHETIC_REVIEW_SECRET','SYNTHETIC_LIVE_OPT_IN','SYNTHETIC_REVIEW_MARKER']}))", overrides={'SYNTHETIC_REVIEW_MARKER': 'fixture'})
        child = json.loads((cwd / 'evidence/stdout.log').read_text())
        self.assertIsNone(child['SYNTHETIC_REVIEW_SECRET'])
        self.assertIsNone(child['SYNTHETIC_LIVE_OPT_IN'])
        self.assertEqual(child['SYNTHETIC_REVIEW_MARKER'], 'fixture')
        self.assertEqual(result['environment']['SYNTHETIC_REVIEW_MARKER'], 'fixture')

    def test_does_not_overwrite_evidence_or_accept_stale_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            (cwd / 'stale').write_text('synthetic old output')
            with self.assertRaises(ValueError):
                m.run_check([sys.executable, '-c', 'pass'], cwd, cwd / 'evidence', artifacts=['stale'])
            self.assertFalse((cwd / 'evidence').exists())
            (cwd / 'evidence').mkdir()
            (cwd / 'evidence/keep').write_text('synthetic prior evidence')
            with self.assertRaises(FileExistsError):
                m.run_check([sys.executable, '-c', 'pass'], cwd, cwd / 'evidence')
            self.assertEqual((cwd / 'evidence/keep').read_text(), 'synthetic prior evidence')

    def test_rejects_unbounded_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            for timeout in (0, -1, float('inf'), float('nan')):
                with self.assertRaises(ValueError):
                    m.run_check([sys.executable, '-c', 'pass'], d, Path(d) / 'evidence', timeout=timeout)
