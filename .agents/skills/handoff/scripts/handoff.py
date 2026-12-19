#!/usr/bin/env python3
"""Two-file project handoff: a short live HANDOFF.md plus an append-only HANDOFF-ARCHIVE.md.

Subcommands (standard library only):
  init     create both files from the templates (refuses to overwrite)
  archive  copy the current HANDOFF.md, byte for byte, into a checksummed snapshot at the end of the archive
  check    verify the format rules; exit 0 = PASS, 1 = FAIL
  themes   TF-IDF + SVD ("PCA") over the handoff's sections, to find the themes for a reduction

Run `handoff.py <subcommand> -h` for options. Nothing here edits HANDOFF.md except `init`;
the agent rewrites the live file by hand, following references/format.md.
"""
import argparse
import collections
import datetime as dt
import hashlib
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / 'assets'
LIVE, ARCHIVE = 'HANDOFF.md', 'HANDOFF-ARCHIVE.md'
DATE = re.compile(r'\b(20\d\d-\d\d-\d\d)\b')
HEADING = re.compile(r'^(#{1,4})\s+(.*)$')
START = re.compile(r'^##\s+(?:▶\s*)?START HERE\b', re.I)   # the heading must BEGIN with START HERE
SNAP_OPEN = re.compile(r'^<!-- snapshot sha256=([0-9a-f]{64}) bytes=(\d+) -->$')
SNAP_CLOSE = '<!-- end snapshot -->'
# Labels the START HERE block must contain (case-insensitive substrings).
START_LABELS = ('where we are', 'waiting on', 'next steps')
REQUIRED = ('open decisions', 'maintaining this file')


def sections(text, level=2):
    """Split markdown into (heading, body) at headings of depth <= level (fenced code is ignored)."""
    out, head, buf, fence = [], None, [], False
    for line in text.splitlines():
        if line.lstrip().startswith('```'):
            fence = not fence
        m = None if fence else HEADING.match(line)
        if m and len(m.group(1)) <= level:
            if head is not None or any(b.strip() for b in buf):
                out.append((head, buf))
            head, buf = line, []
        else:
            buf.append(line)
    if head is not None or any(b.strip() for b in buf):
        out.append((head, buf))
    return out


# ------------------------------------------------------------------ init
def cmd_init(a):
    d = Path(a.project)
    today = a.date or dt.date.today().isoformat()
    made = []
    for name, tpl in ((LIVE, 'HANDOFF.template.md'), (ARCHIVE, 'HANDOFF-ARCHIVE.template.md')):
        p = d / name
        if p.exists():
            print(f'exists, left alone: {p}')
            continue
        p.write_text((ASSETS / tpl).read_text().replace('{{TITLE}}', a.title).replace('{{DATE}}', today))
        made.append(str(p))
    for m in made:
        print(f'created {m}')
    return 0


# ------------------------------------------------------------------ archive
def cmd_archive(a):
    d = Path(a.project)
    live, arc = d / LIVE, d / ARCHIVE
    if not live.exists():
        print(f'FAIL: no {live}'); return 1
    raw = live.read_bytes()
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        print('FAIL: HANDOFF.md is not UTF-8 text'); return 1
    sha = hashlib.sha256(raw).hexdigest()
    if arc.exists() and f'sha256={sha}' in arc.read_text():
        print('already archived (identical snapshot present); nothing appended'); return 0
    today = a.date or dt.date.today().isoformat()
    note = a.note or 'snapshot of HANDOFF.md before it was rewritten'
    if not arc.exists():
        title = a.title or 'Project'
        arc.write_text((ASSETS / 'HANDOFF-ARCHIVE.template.md').read_text().replace('{{TITLE}}', title).replace('{{DATE}}', today))
    body = arc.read_text()
    if not body.endswith('\n'):
        body += '\n'
    # The snapshot body is the original bytes; the newline after it is part of the closing marker line.
    block = (f'\n## Snapshot · {today} · {note}\n\n'
             f'<!-- snapshot sha256={sha} bytes={len(raw)} -->\n{text}'
             f'{"" if text.endswith(chr(10)) else chr(10)}{SNAP_CLOSE}\n')
    arc.write_text(body + block)
    print(f'archived {len(raw)} bytes ({text.count(chr(10))} lines) sha256={sha[:12]}… into {arc}')
    return 0


def snapshots(arc_text):
    """Yield (ok, sha, recorded_bytes) for every snapshot block in the archive."""
    lines = arc_text.split('\n')
    i = 0
    while i < len(lines):
        m = SNAP_OPEN.match(lines[i])
        if m:
            j = i + 1
            while j < len(lines) and lines[j] != SNAP_CLOSE:
                j += 1
            content = '\n'.join(lines[i + 1:j])
            n = int(m.group(2))
            enc = content.encode('utf-8')
            # archive adds a newline before the closing marker when the original lacked one
            ok = any(hashlib.sha256(c).hexdigest() == m.group(1) for c in (enc + b'\n', enc) if len(c) == n)
            yield ok, m.group(1), n
            i = j
        i += 1


# ------------------------------------------------------------------ check
def cmd_check(a):
    d = Path(a.project)
    live, arc = d / LIVE, d / ARCHIVE
    errs, warns = [], []
    if not live.exists():
        print(f'FAIL\n- no {LIVE} in {d}'); return 1
    text = live.read_text()
    lines = text.splitlines()
    if len(lines) > a.budget:
        errs.append(f'{LIVE} is {len(lines)} lines; budget is {a.budget}. Move superseded detail to {ARCHIVE}.')
    secs = sections(text, level=2)
    heads = [(h or '') for h, _ in secs]
    starts = [i for i, h in enumerate(heads) if START.match(h)]
    date = None
    if not starts:
        errs.append('no "## ▶ START HERE · <YYYY-MM-DD> — …" section')
    else:
        if len(starts) > 1:
            errs.append('more than one START HERE section (replace it each session; do not stack them)')
        i = starts[0]
        h, body = secs[i]
        m = DATE.search(h)
        date = m.group(1) if m else None
        if not date:
            errs.append('START HERE heading has no YYYY-MM-DD date')
        n = 1 + len(body)
        while body and not body[-1].strip():
            n -= 1; body = body[:-1]
        if n > a.start_budget:
            errs.append(f'START HERE is {n} lines; budget is {a.start_budget}')
        low = '\n'.join(body).lower()
        for lab in START_LABELS:
            if lab not in low:
                errs.append(f'START HERE is missing a "{lab}" part')
        if i != next((k for k, hh in enumerate(heads) if hh.startswith('## ')), i):
            errs.append('START HERE must be the first "## " section')
        if date and a.today:
            age = (dt.date.fromisoformat(a.today) - dt.date.fromisoformat(date)).days
            if age > a.max_age:
                warns.append(f'START HERE is dated {date}, {age} days old')
    low_heads = [h.lower() for h in heads]
    for req in REQUIRED:
        if not any(h.startswith('## ') and req in h for h in low_heads):
            errs.append(f'missing required section "## {req.capitalize()}"')
    themes = [h for h in heads if h.startswith('## ') and not START.match(h) and not any(r in h.lower() for r in REQUIRED)]
    if not themes:
        errs.append('no theme sections between START HERE and Open decisions')
    for h in heads:
        if h.startswith('#') and not START.match(h) and DATE.search(h):
            errs.append(f'dated heading in the live file (a log entry? move it to {ARCHIVE}): {h.strip()[:80]}')
    if not arc.exists():
        errs.append(f'no {ARCHIVE} (run: handoff.py archive {d} or init)')
    else:
        at = arc.read_text()
        if ARCHIVE not in text:
            errs.append(f'{LIVE} never points to {ARCHIVE}')
        if date and not any(HEADING.match(l) and date in l for l in at.splitlines()):
            errs.append(f'{ARCHIVE} has no heading dated {date} (add that session\'s log entry)')
        for ok, sha, n in snapshots(at):
            if not ok:
                errs.append(f'archive snapshot sha256={sha[:12]}… ({n} bytes) no longer matches its content: the archive was edited')
    print('PASS' if not errs else 'FAIL')
    print(f'  {LIVE}: {len(lines)} lines / budget {a.budget}; START HERE date: {date or "-"}; theme sections: {len(themes)}')
    for e in errs:
        print('- ' + e)
    for w in warns:
        print('~ ' + w)
    return 0 if not errs else 1


# ------------------------------------------------------------------ themes (PCA over sections)
STOP = set('''the a an and or of to in on for is are be by with at from as it this that was were not no but if then so into
than its all any can will we you i our their more less per each one two only also new now still use used via up down out
has have had do does did there here what when which who how why should would could may might must just about over after
before under same other some most much very yes'''.split())


def _tokens(t):
    return [w for w in re.findall(r'[a-z][a-z0-9_]{2,}', t.lower()) if w not in STOP and not w.isdigit()]


def _top_eig(M, k, iters=500):
    """Top-k eigenpairs of a symmetric PSD matrix (list of lists) by power iteration + deflation."""
    n = len(M); M = [row[:] for row in M]; pairs = []
    for c in range(min(k, n)):
        v = [1.0 / math.sqrt(n) + 1e-3 * ((i * 7919 + c) % 13) for i in range(n)]
        lam = 0.0
        for _ in range(iters):
            w = [sum(M[i][j] * v[j] for j in range(n)) for i in range(n)]
            nw = math.sqrt(sum(x * x for x in w))
            if nw < 1e-12:
                break
            v2 = [x / nw for x in w]
            done = max(abs(x - y) for x, y in zip(v, v2)) < 1e-10
            v, lam = v2, nw
            if done:
                break
        if lam < 1e-12:
            break
        pairs.append((lam, v))
        for i in range(n):
            for j in range(n):
                M[i][j] -= lam * v[i] * v[j]
    return pairs


def themes(text, k=5, level=3, min_df=2):
    secs = [(h or '(preamble)', '\n'.join(b)) for h, b in sections(text, level) if '\n'.join(b).strip()]
    docs = [collections.Counter(_tokens(h + '\n' + b)) for h, b in secs]
    n = len(docs)
    if n < 3:
        raise ValueError('need at least 3 sections to find themes')
    df = collections.Counter(w for d in docs for w in d)
    vocab = sorted(w for w, c in df.items() if c >= min_df and c < n)
    X = []
    for d in docs:
        row = [(1 + math.log(d[w])) * math.log(n / df[w]) if d[w] else 0.0 for w in vocab]
        nr = math.sqrt(sum(x * x for x in row)) or 1.0
        X.append([x / nr for x in row])
    mean = [sum(X[i][j] for i in range(n)) / n for j in range(len(vocab))]
    Xc = [[X[i][j] - mean[j] for j in range(len(vocab))] for i in range(n)]
    G = [[sum(a * b for a, b in zip(Xc[i], Xc[j])) for j in range(n)] for i in range(n)]
    total = sum(G[i][i] for i in range(n)) or 1.0
    comps = []
    for lam, u in _top_eig(G, k):
        s = math.sqrt(lam)
        load = [sum(Xc[i][j] * u[i] for i in range(n)) / s for j in range(len(vocab))]
        order = sorted(range(len(vocab)), key=lambda j: load[j])
        comps.append(dict(explained=lam / total, plus=[vocab[j] for j in order[::-1][:10]],
                          minus=[vocab[j] for j in order[:10]], scores=[u[i] * s for i in range(n)]))
    return secs, comps


def cmd_themes(a):
    text = Path(a.file).read_text()
    secs, comps = themes(text, a.k, a.level)
    cum = 0.0
    print(f'{len(secs)} sections. Component, variance explained (cumulative), top terms at each end:')
    for i, c in enumerate(comps, 1):
        cum += c['explained']
        print(f'PC{i}  {c["explained"]:.1%} ({cum:.1%})\n   + {", ".join(c["plus"])}\n   - {", ".join(c["minus"])}')
    if comps and comps[0]['explained'] < 0.15:
        print('Note: the top component explains little: many separate topics. Group by the readable ends above, not by the numbers.')
    print('\nSection scores (PC1 PC2 PC3) · lines · heading')
    for idx, (h, b) in enumerate(secs):
        sc = ' '.join(f'{c["scores"][idx]:+.2f}' for c in comps[:3])
        print(f'{sc}  {b.count(chr(10)) + 1:4d}  {h.strip()[:90]}')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('init', help='create HANDOFF.md + HANDOFF-ARCHIVE.md from the templates')
    s.add_argument('project'); s.add_argument('--title', required=True); s.add_argument('--date')
    s.set_defaults(f=cmd_init)
    s = sub.add_parser('archive', help='snapshot the current HANDOFF.md into the archive (byte for byte, checksummed)')
    s.add_argument('project'); s.add_argument('--note'); s.add_argument('--title'); s.add_argument('--date')
    s.set_defaults(f=cmd_archive)
    s = sub.add_parser('check', help='verify the two-file format; exit 0 = PASS')
    s.add_argument('project'); s.add_argument('--budget', type=int, default=150)
    s.add_argument('--start-budget', type=int, default=30); s.add_argument('--today')
    s.add_argument('--max-age', type=int, default=14, help='warn when START HERE is older than this many days (needs --today)')
    s.set_defaults(f=cmd_check)
    s = sub.add_parser('themes', help='PCA over the sections of a (long) handoff to find its themes')
    s.add_argument('file'); s.add_argument('-k', type=int, default=5); s.add_argument('--level', type=int, default=3)
    s.set_defaults(f=cmd_themes)
    a = p.parse_args(argv)
    return a.f(a)


if __name__ == '__main__':
    sys.exit(main())
