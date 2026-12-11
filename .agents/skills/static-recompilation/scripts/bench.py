"""bench.py OUT_DIR: time interpreter and recompiled builds of each program (median of 5, gcc -O2, CPU seconds)."""
import json, os, resource, statistics, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); out = os.path.abspath(sys.argv[1]); os.makedirs(out, exist_ok=True)
from chip8asm import assemble
from recompile import recompile
cc = lambda s, e: subprocess.run(["gcc", "-O2", "-w", "-fwrapv", "-I", H, s, "-o", e], check=True)
cc(f"{H}/interp.c", f"{out}/interp"); res = {}
for name, reps in (("primes", 200), ("scatter", 5000)):
    rom = assemble(open(f"{H}/../assets/programs/{name}.asm").read()); p = f"{out}/{name}"
    open(p + ".ch8", "wb").write(rom); open(p + ".c", "w").write(recompile(rom)); cc(p + ".c", p)
    def t(exe):
        a = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
        s = subprocess.run([exe, p + ".ch8", str(reps)], capture_output=True, text=True, check=True).stdout
        return resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - a, s
    I, R = [t(f"{out}/interp") for _ in range(5)], [t(p) for _ in range(5)]
    i, r = statistics.median(x[0] for x in I), statistics.median(x[0] for x in R); n = int(I[0][1].split(" n=")[1].split()[0]) * reps
    res[name] = {"instructions": n, "interp_s": round(i, 3), "recompiled_s": round(r, 3), "speedup": round(i / r, 2), "interp_M_per_s": round(n / i / 1e6), "recompiled_M_per_s": round(n / r / 1e6), "same_state": I[0][1] == R[0][1]}
    print(name, res[name])
json.dump(res, open(f"{out}/bench.json", "w"), indent=1); sys.exit(0 if all(v["same_state"] for v in res.values()) else 2)
