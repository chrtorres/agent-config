"""Tiny CHIP-8 assembler: chip8asm.py in.asm out.ch8. One instruction a line, `label:`, `; comment`, `db 1 2 3`.
Mnemonics: cls ret jp call se sne ld add or and xor sub shr subn shl rnd drw bcd save load addi font getdt setdt setst seti jp0."""
import re, sys

def assemble(text):
    lines, labels, pc = [], {}, 0x200
    for raw in text.splitlines():
        s = raw.split(";")[0].strip().lower()
        m = re.match(r"(\w+):\s*(.*)", s)
        if m:
            if m[1] in labels: raise ValueError(f"duplicate label {m[1]}")
            labels[m[1]] = pc; s = m[2]
        if not s: continue
        t = s.replace(",", " ").split(); lines.append(t); pc += len(t) - 1 if t[0] == "db" else 2
    out = bytearray()
    R = lambda t: int(t[1:], 16) if re.fullmatch(r"v[0-9a-f]", t) else None
    def N(t, hi):
        v = labels[t] if t in labels else int(t, 0)
        if not 0 <= v <= hi: raise ValueError(f"{t} is out of range")
        return v
    XY = {"or": 1, "and": 2, "xor": 3, "sub": 5, "shr": 6, "subn": 7, "shl": 14}
    F = {"getdt": 0x07, "setdt": 0x15, "setst": 0x18, "addi": 0x1E, "font": 0x29, "bcd": 0x33, "save": 0x55, "load": 0x65}
    for t in lines:
        o, a = t[0], t[1:]
        if o == "db":
            out += bytes(N(x, 255) for x in a); continue
        if o == "cls": w = 0x00E0
        elif o == "ret": w = 0x00EE
        elif o in ("jp", "call", "jp0", "seti"): w = {"jp": 1, "call": 2, "seti": 10, "jp0": 11}[o] << 12 | N(a[0], 0xFFF)
        elif o in ("se", "sne"):
            x, y = R(a[0]), R(a[1])
            w = ({"se": 5, "sne": 9}[o] << 12 | x << 8 | y << 4) if y is not None else ({"se": 3, "sne": 4}[o] << 12 | x << 8 | N(a[1], 255))
        elif o in ("ld", "add"):
            x, y = R(a[0]), R(a[1])
            w = (8 << 12 | x << 8 | y << 4 | (4 if o == "add" else 0)) if y is not None else ((6 if o == "ld" else 7) << 12 | x << 8 | N(a[1], 255))
        elif o in XY: w = 8 << 12 | R(a[0]) << 8 | (R(a[1]) if len(a) > 1 else R(a[0])) << 4 | XY[o]
        elif o == "rnd": w = 0xC000 | R(a[0]) << 8 | N(a[1], 255)
        elif o == "drw": w = 0xD000 | R(a[0]) << 8 | R(a[1]) << 4 | N(a[2], 15)
        elif o in F: w = 0xF000 | R(a[0]) << 8 | F[o]
        else: raise ValueError(f"unknown instruction {o}")
        out += w.to_bytes(2, "big")
    return bytes(out)

if __name__ == "__main__":
    open(sys.argv[2], "wb").write(assemble(open(sys.argv[1]).read()))
