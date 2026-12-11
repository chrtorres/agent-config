---
name: static-recompilation
description: Build and check a small static recompiler (program for one machine translated ahead of time into C) against an interpreter, using your own code on an openly documented machine. Use to explain or demonstrate emulators, JITs and native ports, or to test a translator against a reference implementation. Not for commercial games, firmware, keys or copy protection.
---

# Static recompilation, as a checked exercise

Translate a program for a simple machine into C, compile it, and prove it behaves exactly like an interpreter. The worked example is CHIP-8.

## Scope

Use only programs the user wrote or may freely use, on a machine with public documentation. Stop if the request involves commercial games, console firmware, encryption keys or getting around copy protection. For investigating a real device the user owns, use [device-customization-research](../device-customization-research/SKILL.md).

## Procedure

1. Write down every choice the machine leaves open (shift source, flag order, sprite clipping) and share it between both builds. [machine.h](scripts/machine.h) does this. Make time and random numbers repeatable: count instructions, do not read a clock.
2. Write the interpreter first. It is the reference ([interp.c](scripts/interp.c)).
3. Find the code by following every path from the entry point: jumps, calls, and both sides of each skip. Translate each instruction under a label and keep registers in C locals ([recompile.py](scripts/recompile.py)).
4. Send returns and computed jumps through a switch over translated addresses.
5. **Trap what cannot be known ahead of time.** Jumping to untranslated code and writing over translated code must stop the program with a clear message. Never guess.
6. Compare the **whole final state**: registers, stack depth, timer, random state, memory, screen and instruction count. Run real programs and random ones.
7. Break the translator on purpose (wrong carry, wrong borrow). The comparison must notice.
8. Time both builds at the same compiler setting, and report a compute-heavy and a drawing-heavy program. They differ a lot.

## Run

Needs Python 3 and gcc.

```sh
python3 <skill>/tests/test_recomp.py
python3 <skill>/scripts/bench.py <output-dir>
python3 <skill>/scripts/chip8asm.py in.asm out.ch8 && python3 <skill>/scripts/recompile.py out.ch8 out.c
gcc -O2 -fwrapv -I <skill>/scripts out.c -o out && ./out - 1 100000000 --show
```

Example programs are in [assets/programs](assets/programs/). Success is: all tests pass, and `bench.py` reports `same_state: True`.

## Limits

No keyboard or sound. Writing over translated code is refused, not supported. A speedup comes partly from the C compiler merging whole loops, so it does not predict another program's gain.

The capture record is in [references/provenance.md](references/provenance.md).
