#!/usr/bin/env python3
"""Build and prove a scoped work brief.

draft     split source line ranges into a ledger of verbatim requirement items
assemble  header text + every in-scope ledger item, verbatim, with its ID
check     prove the brief against the ledger and the source (exit 1 on any gap)

Standard library only. Token figures are estimates (characters / 4).
"""
import argparse, json, re, sys
from pathlib import Path

MARK = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def section_lines(sec):
    lines = Path(sec["file"]).read_text().splitlines()
    return lines[sec["start"] - 1 : sec["end"]]


def split_items(lines):
    """One item per bullet, numbered entry, table row or paragraph."""
    items, cur = [], []
    def flush():
        if cur:
            items.append(norm(" ".join(cur)))
            cur.clear()
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#"):
            flush()
        elif s.startswith("|"):
            flush()
            if not re.fullmatch(r"[|\s:-]+", s):
                items.append(norm(s))
        elif MARK.match(ln):
            flush()
            cur.append(MARK.sub("", ln))
        else:
            cur.append(s)
        if ln.endswith("  ") and cur:  # markdown hard line break ends an item
            flush()
    flush()
    return items


def draft(a):
    secs = []
    for spec in a.section:
        f, rng = spec.rsplit(":", 1)
        start, end = (int(x) for x in rng.split("-"))
        secs.append({"file": f, "start": start, "end": end})
    items, n = [], 0
    for sec in secs:
        for text in split_items(section_lines(sec)):
            n += 1
            items.append({"id": f"{a.package}-{n:02d}", "scope": "in", "text": text})
    Path(a.ledger).write_text(json.dumps(
        {"package": a.package, "sections": secs, "items": items}, indent=1) + "\n")
    print(f"drafted {n} items from {len(secs)} sections -> {a.ledger}")
    print("next: set scope to \"out\" with a \"reason\" for items this package does not need")


def assemble(a):
    led = json.loads(Path(a.ledger).read_text())
    body = [Path(a.header).read_text().rstrip(), "",
            "## Requirements (exact source wording; cite IDs in your report)", ""]
    body += [f"- [{i['id']}] {i['text']}" for i in led["items"] if i["scope"] == "in"]
    Path(a.brief).write_text("\n".join(body) + "\n")
    print(f"assembled {a.brief}")


def check(a):
    led = json.loads(Path(a.ledger).read_text())
    brief_raw = Path(a.brief).read_text()
    brief = norm(brief_raw)
    fails, ids = [], set()
    files = sorted({s["file"] for s in led["sections"]})
    src = {f: norm(Path(f).read_text()) for f in files}

    for it in led["items"]:
        i, t = it.get("id"), norm(it.get("text", ""))
        if not i or i in ids:
            fails.append(f"{i}: missing or duplicate id")
        ids.add(i)
        if not t or not any(t in s for s in src.values()):
            fails.append(f"{i}: text is not verbatim in any source file")
        if it.get("scope") == "in":
            if t not in brief:
                fails.append(f"{i}: in scope but its exact text is not in the brief")
            if f"[{i}]" not in brief_raw:
                fails.append(f"{i}: ID tag missing from the brief")
        elif it.get("scope") == "out":
            if not norm(it.get("reason", "")):
                fails.append(f"{i}: out of scope without a reason")
        else:
            fails.append(f"{i}: scope must be \"in\" or \"out\"")

    # Every word of every declared source range must be owned by some item.
    for sec in led["sections"]:
        rest = norm(" ".join(l for l in section_lines(sec) if not l.strip().startswith("#")))
        for it in sorted(led["items"], key=lambda x: -len(x.get("text", ""))):
            t = norm(it.get("text", ""))
            if t:
                rest = rest.replace(t, " ")
        left = norm(re.sub(r"(?:^|\s)(?:[-*+|]|\d+[.)]|[|\s:-]+)(?=\s|$)", " ", rest))
        if re.search(r"[A-Za-z]", left):
            fails.append(f"{sec['file']}:{sec['start']}-{sec['end']}: source text owned by no item: {left[:160]!r}")

    if not a.allow_source_refs:
        for f in files:
            if Path(f).name in brief_raw:
                fails.append(f"brief names source file {Path(f).name}; the agent should not need to open it")

    n_in = sum(i.get("scope") == "in" for i in led["items"])
    n_out = len(led["items"]) - n_in
    src_chars = sum(len(Path(f).read_text()) for f in files + list(a.also_replaces or []))
    saved = 100 * (1 - len(brief_raw) / src_chars) if src_chars else 0
    print(f"{led['package']}: {n_in} in scope, {n_out} out of scope")
    print(f"size (estimate): sources ~{src_chars // 4} tokens -> brief ~{len(brief_raw) // 4} tokens ({saved:.0f}% smaller)")
    if a.verbose:
        for it in led["items"]:
            if it.get("scope") == "out":
                print(f"  out {it['id']}: {it.get('reason')}")
    for f in fails:
        print("FAIL", f)
    print("PROVEN" if not fails else f"NOT PROVEN ({len(fails)} gaps)")
    return 1 if fails else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft")
    d.add_argument("--package", required=True)
    d.add_argument("--section", action="append", required=True, metavar="FILE:START-END")
    d.add_argument("--ledger", required=True)
    d.set_defaults(fn=draft)
    s = sub.add_parser("assemble")
    s.add_argument("--ledger", required=True)
    s.add_argument("--header", required=True)
    s.add_argument("--brief", required=True)
    s.set_defaults(fn=assemble)
    c = sub.add_parser("check")
    c.add_argument("--ledger", required=True)
    c.add_argument("--brief", required=True)
    c.add_argument("--also-replaces", action="append", metavar="FILE",
                   help="other documents the agent no longer reads (size comparison only)")
    c.add_argument("--allow-source-refs", action="store_true")
    c.add_argument("-v", "--verbose", action="store_true")
    c.set_defaults(fn=check)
    a = p.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == "__main__":
    main()
