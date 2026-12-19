"""Behavioural tests for scripts/handoff.py. Synthetic fixtures only (a fictional garden-shed project)."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import handoff as H  # noqa: E402

GOOD = """# Shed handoff

History is in `HANDOFF-ARCHIVE.md`.

## ▶ START HERE · 2030-01-02 — roof panels

**Where we are:** walls up.

**Active work:** roof.

**Waiting on the user:**
1. Shingle colour?

**Next steps:**
1. Cut rafters.

## Materials

- Pine 2x4, 40 pieces.

## Open decisions

| # | Decision | Blocks |
|---|---|---|
| 1 | Shingle colour | roof |

## Maintaining this file

Rewrite START HERE each session.
"""

ARCH = """# Shed handoff archive

## Log · 2030-01-02 — walls

- Walls raised.
"""


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = H.main(list(argv))
    return code, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, live=GOOD, arch=ARCH):
        if live is not None:
            (self.d / 'HANDOFF.md').write_text(live)
        if arch is not None:
            (self.d / 'HANDOFF-ARCHIVE.md').write_text(arch)


class CheckTests(Base):
    def test_good_pair_passes(self):
        self.write()
        code, out = run('check', str(self.d))
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith('PASS'))

    def test_missing_archive_fails(self):
        self.write(arch=None)
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('no HANDOFF-ARCHIVE.md', out)

    def test_over_budget_fails(self):
        self.write(live=GOOD + '\n'.join(f'- fact {i}' for i in range(200)))
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('budget is 150', out)

    def test_two_start_blocks_and_dated_log_heading_fail(self):
        extra = GOOD.replace('## Materials', '## ▶ START HERE · 2029-12-01 — old\n\nWhere we are. Waiting on. Next steps.\n\n## Prior · 2029-11-30 — older\n\n## Materials')
        self.write(live=extra)
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('more than one START HERE', out)
        self.assertIn('dated heading in the live file', out)

    def test_start_parts_and_required_sections(self):
        bad = GOOD.replace('**Waiting on the user:**', '**Questions:**').replace('## Open decisions', '## Questions')
        self.write(live=bad)
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('"waiting on"', out)
        self.assertIn('Open decisions', out)

    def test_archive_needs_entry_for_start_date(self):
        self.write(arch=ARCH.replace('2030-01-02', '2029-12-31'))
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('no heading dated 2030-01-02', out)

    def test_start_budget(self):
        self.write(live=GOOD.replace('**Next steps:**', '\n'.join(['- x'] * 40) + '\n**Next steps:**'))
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('START HERE is', out)

    def test_theme_heading_mentioning_start_here_is_a_theme(self):
        self.write(live=GOOD.replace('## Materials', '## Materials (details in the START HERE block)'))
        code, out = run('check', str(self.d))
        self.assertEqual(code, 0, out)
        self.assertIn('theme sections: 1', out)

    def test_stale_start_is_a_warning_only(self):
        self.write()
        code, out = run('check', str(self.d), '--today', '2030-03-01')
        self.assertEqual(code, 0, out)
        self.assertIn('days old', out)

    def test_headings_inside_code_fences_ignored(self):
        self.write(live=GOOD.replace('- Pine 2x4, 40 pieces.', '```\n## Log · 2020-01-01 — in a code sample\n```'))
        code, out = run('check', str(self.d))
        self.assertEqual(code, 0, out)


class ArchiveTests(Base):
    def test_snapshot_is_byte_exact_and_tamper_evident(self):
        original = 'line one\n## Prior · 2029-01-01 — x\ntrailing'      # no final newline on purpose
        self.write(live=original, arch=None)
        code, out = run('archive', str(self.d), '--title', 'Shed', '--date', '2030-01-02')
        self.assertEqual(code, 0, out)
        arch = (self.d / 'HANDOFF-ARCHIVE.md').read_text()
        self.assertIn(original, arch)
        self.assertTrue(all(ok for ok, _, _ in H.snapshots(arch)))
        # running it again appends nothing
        run('archive', str(self.d), '--date', '2030-01-02')
        self.assertEqual((self.d / 'HANDOFF-ARCHIVE.md').read_text(), arch)
        # now write a good live file; the archive (with the snapshot) must pass, then fail once edited
        (self.d / 'HANDOFF.md').write_text(GOOD)
        self.assertEqual(run('check', str(self.d))[0], 0)
        (self.d / 'HANDOFF-ARCHIVE.md').write_text(arch.replace('line one', 'line 1'))
        code, out = run('check', str(self.d))
        self.assertEqual(code, 1)
        self.assertIn('no longer matches', out)

    def test_archive_appends_to_existing(self):
        self.write()
        run('archive', str(self.d), '--date', '2030-01-03', '--note', 'before rewrite')
        arch = (self.d / 'HANDOFF-ARCHIVE.md').read_text()
        self.assertTrue(arch.startswith(ARCH.rstrip('\n')))
        self.assertIn('## Snapshot · 2030-01-03 · before rewrite', arch)
        self.assertIn(GOOD, arch)


class InitTests(Base):
    def test_init_scaffold_passes_and_does_not_overwrite(self):
        code, out = run('init', str(self.d), '--title', 'Shed', '--date', '2030-01-02')
        self.assertEqual(code, 0, out)
        code, out = run('check', str(self.d))
        self.assertEqual(code, 0, out)
        (self.d / 'HANDOFF.md').write_text('mine')
        run('init', str(self.d), '--title', 'Shed')
        self.assertEqual((self.d / 'HANDOFF.md').read_text(), 'mine')


class ThemesTests(unittest.TestCase):
    def test_two_topics_separate_on_pc1(self):
        a = 'roof rafter shingle nail ridge pitch flashing gutter'.split()
        b = 'invoice budget receipt payment quote supplier cost tax'.split()
        parts = ['# T']
        for i in range(6):
            words = a if i % 2 == 0 else b
            parts.append(f'## Section {i}\n' + ' '.join(words[j % 8] for j in range(i, i + 12)) + ' common words here')
        secs, comps = H.themes('\n\n'.join(parts), k=2)
        s = comps[0]['scores']
        roof = [s[i] for i in range(len(secs)) if 'Section' in secs[i][0] and int(secs[i][0].split()[-1]) % 2 == 0]
        money = [s[i] for i in range(len(secs)) if 'Section' in secs[i][0] and int(secs[i][0].split()[-1]) % 2 == 1]
        self.assertTrue(max(roof) < min(money) or min(roof) > max(money), (roof, money))
        ends = set(comps[0]['plus'][:4]) | set(comps[0]['minus'][:4])
        self.assertTrue(ends & set(a) and ends & set(b), ends)
        self.assertGreater(comps[0]['explained'], 0.5)

    def test_too_few_sections(self):
        with self.assertRaises(ValueError):
            H.themes('# a\n\n## b\nx y z')


if __name__ == '__main__':
    unittest.main()
