import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from transfer import RECORD, record, skill_status


def case(kind, **changes):
    return {'kind': kind, 'role': 'unseen', 'origin': 'other project', 'input': 'a file', 'expected': 'an outcome',
            'used_while_writing': False, 'synthetic': False, 'result': 'pending', **changes}


class TransferTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.skill = Path(temp.name) / 'example-skill'
        (self.skill / 'references').mkdir(parents=True)
        (self.skill / 'SKILL.md').write_text('---\nname: example-skill\ndescription: Fixture.\n---\n')
        (self.skill / 'tool.py').write_text('original')
        (self.skill / 'notes.md').write_text('original')

    def write(self, good=None, bad=None, files=('tool.py',)):
        data = {'format_version': 1, 'workflows': {'flow': {
            'captured_from': 'First project', 'files': list(files),
            'cases': {'good': good or case('should-pass'), 'bad': bad or case('should-fail')}}}}
        (self.skill / RECORD).write_text(json.dumps(data))

    def run_both(self, fresh=True):
        for key in ('good', 'bad'):
            record(self.skill, 'flow', key, 'pass', 'as expected', fresh)

    def status(self):
        return skill_status(self.skill)['workflows']['flow']['status']

    def test_missing_record_is_not_proven(self):
        self.assertFalse(skill_status(self.skill)['proven'])

    def test_both_unseen_cases_prove_it(self):
        self.write()
        self.assertEqual(self.status(), 'provisional')
        record(self.skill, 'flow', 'good', 'pass', 'ok', True)
        self.assertEqual(self.status(), 'provisional')
        record(self.skill, 'flow', 'bad', 'pass', 'rejected', True)
        self.assertEqual(self.status(), 'proven')

    def test_weak_cases_do_not_count(self):
        for change in ({'origin': ' first PROJECT '}, {'synthetic': True}, {'used_while_writing': True},
                       {'role': 'regression'}):
            with self.subTest(change):
                self.write(good=case('should-pass', **change))
                self.run_both()
                self.assertEqual(self.status(), 'provisional')

    def test_tester_with_context_does_not_count(self):
        self.write()
        self.run_both(fresh=False)
        self.assertEqual(self.status(), 'provisional')

    def test_only_listed_file_changes_make_it_stale(self):
        self.write()
        self.run_both()
        (self.skill / 'notes.md').write_text('changed')
        self.assertEqual(self.status(), 'proven')
        (self.skill / 'tool.py').write_text('changed')
        self.assertEqual(self.status(), 'provisional')

    def test_failed_case_becomes_regression_and_needs_a_new_one(self):
        self.write()
        self.run_both()
        record(self.skill, 'flow', 'good', 'fail', 'wrong', True)
        self.assertEqual(self.status(), 'failing')
        result = record(self.skill, 'flow', 'good', 'pass', 'fixed', True)
        self.assertEqual((result['role'], result['status']), ('regression', 'provisional'))

    def test_invalid_records_are_rejected(self):
        for good, files in ((case('maybe'), ['tool.py']), (case('should-pass', expected=''), ['tool.py']),
                            (case('should-pass', synthetic='no'), ['tool.py']),
                            (case('should-pass', result='pass'), ['tool.py']),
                            (None, ['../outside']), (None, ['missing.py']), (None, [RECORD]), (None, [])):
            with self.subTest(good=good, files=files):
                self.write(good=good, files=files)
                with self.assertRaises(ValueError):
                    skill_status(self.skill)

    def test_command_exit_codes(self):
        def run(*args):
            return subprocess.run([sys.executable, '-B', str(SCRIPTS / 'transfer.py'), *args],
                                  capture_output=True, text=True).returncode
        self.write()
        self.assertEqual(run('status', str(self.skill)), 0)
        self.assertEqual(run('status', str(self.skill), '--require-proven'), 1)
        for key in ('good', 'bad'):
            self.assertEqual(run('record', str(self.skill), 'flow', key, '--result', 'pass', '--observed', 'ok',
                                 '--fresh-session'), 0)
        self.assertEqual(run('status', str(self.skill), '--require-proven'), 0)
        self.assertEqual(run('record', str(self.skill), 'flow', 'absent', '--result', 'pass', '--observed', 'ok'), 2)


if __name__ == '__main__':
    unittest.main()
