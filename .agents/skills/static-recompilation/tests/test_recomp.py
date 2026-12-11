"""Interpreter and recompiled C must end in the same state: registers, I, stack, timer, random numbers, memory, screen
and instruction count. python3 tests/test_recomp.py"""
import os, random, re, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.join(HERE, "..", "scripts"); PROG = os.path.join(HERE, "..", "assets", "programs")
sys.path.insert(0, TOOLS)
from chip8asm import assemble
from recompile import recompile
TMP = tempfile.mkdtemp(prefix="recomp-")


def cc(src, exe, opt="-O1"):
    subprocess.run(["gcc", opt, "-w", "-fwrapv", "-I", TOOLS, src, "-o", exe], check=True)
cc(os.path.join(TOOLS, "interp.c"), os.path.join(TMP, "interp"))


def both(rom, name, limit=300000, mutate=lambda c: c):
    p = os.path.join(TMP, name); open(p + ".ch8", "wb").write(rom); open(p + ".c", "w").write(mutate(recompile(rom))); cc(p + ".c", p)
    r = lambda exe: subprocess.run([exe, p + ".ch8", "1", str(limit)], capture_output=True, text=True, timeout=60)
    return r(os.path.join(TMP, "interp")), r(p)


def fuzz(seed):
    """A random program that always ends: forward skips and jumps only, all ALU ops, memory kept clear of code."""
    g = random.Random(seed); w = []; n = 160
    for k in range(n):
        x, y, kk = g.randrange(16), g.randrange(16), g.randrange(256); c = g.randrange(13)
        if c == 0: w.append(0x6000 | x << 8 | kk)
        elif c == 1: w.append(0x7000 | x << 8 | kk)
        elif c in (2, 3, 4): w.append(0x8000 | x << 8 | y << 4 | g.choice([0, 1, 2, 3, 4, 5, 6, 7, 14]))
        elif c == 5: w.append(g.choice([0x3000, 0x4000]) | x << 8 | kk)
        elif c == 6: w.append(g.choice([0x5000, 0x9000]) | x << 8 | y << 4)
        elif c == 7: w.append(0xC000 | x << 8 | kk)
        elif c == 8: w.append(0xD000 | x << 8 | y << 4 | g.randrange(16))
        elif c == 9: w.append(0xA000 | g.randrange(0x800, 0xE00))
        elif c == 10: w.append(0xF000 | x << 8 | g.choice([0x33, 0x55, 0x65]))
        elif c == 11: w.append(0xF000 | x << 8 | g.choice([0x07, 0x15, 0x18, 0x1E, 0x29]) if k % 3 else 0xA000 | g.randrange(0x800, 0xE00))
        else: w.append(0x1000 | 0x200 + 2 * g.randrange(k + 1, min(k + 6, n) + 1))
    w = [0xA900] + w[1:]          # I starts clear of the font and the code
    # a font or I-add can point I at low memory: reload I just before every store
    w = [0xA900 if i + 1 < len(w) and w[i + 1] & 0xF0FF in (0xF033, 0xF055) else v for i, v in enumerate(w)]
    w = [v if v & 0xF0FF not in (0xF033, 0xF055) or w[i - 1] == 0xA900 else 0x6000 for i, v in enumerate(w)]
    end = 0x200 + 2 * len(w); w += [0x1000 | end, 0x1000 | end]
    w[-1] = 0x1000 | end
    return b"".join(v.to_bytes(2, "big") for v in w)


class Recomp(unittest.TestCase):
    def same(self, rom, name, **k):
        a, b = both(rom, name, **k); self.assertEqual((a.returncode, a.stdout), (b.returncode, b.stdout), name + a.stderr + b.stderr); return a

    def test_programs_agree(self):
        for n in ("primes", "scatter", "jumptable"):
            a = self.same(assemble(open(os.path.join(PROG, n + ".asm")).read()), n, limit=10**8); self.assertEqual(a.returncode, 0, a.stderr)

    def test_primes_right(self):
        a, _ = both(assemble(open(os.path.join(PROG, "primes.asm")).read()), "pr", limit=10**8)
        want = sum(all(p % d for d in range(2, p)) for p in range(2, 250))
        self.assertEqual(int(re.search(r"V=([0-9A-F]+)", a.stdout)[1][24:26], 16), want)

    def test_150_random_programs(self):
        ended = sum(self.same(fuzz(s), f"fz{s}").returncode == 0 for s in range(150))
        self.assertGreater(ended, 100)

    def test_self_modifying_code_is_refused_not_guessed(self):
        a, b = both(assemble(open(os.path.join(PROG, "selfmod.asm")).read()), "sm")
        self.assertEqual(a.returncode, 0); self.assertEqual(b.returncode, 3); self.assertIn("self-modifying", b.stderr)

    def test_endless_loop_hits_the_limit_in_both(self):
        a, b = both(assemble("a: add v0 1\n jp a"), "loop"); self.assertEqual((a.returncode, b.returncode), (3, 3))

    def test_bad_instruction_traps(self):
        a, b = both(bytes.fromhex("f0ff"), "bad"); self.assertEqual((a.returncode, b.returncode), (3, 3))

    def test_mutations_are_caught(self):
        for name, old, new in (("carry", "= t >> 8", "= 0"), ("borrow", " >= ", " > ")):
            hits = 0
            for s in range(150):
                a, b = both(fuzz(s), f"mu{name}{s}", mutate=lambda c: c.replace(old, new)); hits += a.stdout != b.stdout
                if hits: break
            self.assertGreater(hits, 0, name)


if __name__ == "__main__":
    unittest.main()
