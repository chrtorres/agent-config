/* Interpreter: fetch, decode and run one instruction at a time.  interp ROM [repeats] [limit] [--show] */
#include "machine.h"
static uint8_t V[16]; static unsigned I, sp; static uint16_t S[16]; static uint64_t n;
static void run(uint64_t limit) {
  unsigned pc = 0x200; memset(V, 0, 16); I = sp = 0; n = 0;
  while (n < limit) {
    if (pc > 4094) trap("ran off the end of memory", pc);
    unsigned w = M[pc] << 8 | M[pc + 1], at = pc, nnn = w & 0xFFF, kk = w & 255, N = w & 15;
    uint8_t *x = &V[w >> 8 & 15], y = V[w >> 4 & 15], f; pc += 2; n++;
    switch (w >> 12) {
    case 0: if (w == 0x00E0) memset(SCR, 0, sizeof SCR); else if (w == 0x00EE) { if (!sp) trap("return with an empty stack", at); pc = S[--sp]; } else trap("unsupported instruction", at); break;
    case 1: if (nnn == at) return; pc = nnn; break;
    case 2: if (sp == 16) trap("stack overflow", at); S[sp++] = pc; pc = nnn; break;
    case 3: if (*x == kk) pc += 2; break;
    case 4: if (*x != kk) pc += 2; break;
    case 5: if (N) trap("unsupported instruction", at); if (*x == y) pc += 2; break;
    case 6: *x = kk; break;
    case 7: *x += kk; break;
    case 8: switch (N) {
      case 0: *x = y; break; case 1: *x |= y; break; case 2: *x &= y; break; case 3: *x ^= y; break;
      case 4: f = *x + y > 255; *x += y; V[15] = f; break;
      case 5: f = *x >= y; *x -= y; V[15] = f; break;
      case 6: f = *x & 1; *x >>= 1; V[15] = f; break;
      case 7: f = y >= *x; *x = y - *x; V[15] = f; break;
      case 14: f = *x >> 7; *x <<= 1; V[15] = f; break;
      default: trap("unsupported instruction", at); } break;
    case 9: if (N) trap("unsupported instruction", at); if (*x != y) pc += 2; break;
    case 10: I = nnn; break;
    case 11: pc = (nnn + V[0]) & 0xFFF; break;
    case 12: *x = rnd8() & kk; break;
    case 13: f = draw(*x, y, N, I); V[15] = f; break;
    case 15: switch (kk) {
      case 0x07: *x = dt_get(n); break; case 0x15: dt_set(*x, n); break; case 0x18: break;
      case 0x1E: I = (I + *x) & 0xFFF; break; case 0x29: I = (*x & 15) * 5; break;
      case 0x33: M[I & 4095] = *x / 100; M[(I + 1) & 4095] = *x / 10 % 10; M[(I + 2) & 4095] = *x % 10; break;
      case 0x55: for (unsigned k = 0; k <= (w >> 8 & 15); k++) M[(I + k) & 4095] = V[k]; break;
      case 0x65: for (unsigned k = 0; k <= (w >> 8 & 15); k++) V[k] = M[(I + k) & 4095]; break;
      default: trap("unsupported instruction", at); } break;
    default: trap("unsupported instruction", at); }
  }
  trap("instruction limit", pc);
}
int main(int c, char **a) {
  static uint8_t rom[3584]; if (c < 2) return 1;
  FILE *fp = fopen(a[1], "rb"); if (!fp) return 1; size_t len = fread(rom, 1, sizeof rom, fp); fclose(fp);
  long reps = c > 2 ? atol(a[2]) : 1; uint64_t lim = c > 3 ? strtoull(a[3], 0, 10) : 1000000000ull;
  for (long r = 0; r < reps; r++) { boot(rom, len); run(lim); }
  dump(V, I, sp, n, c > 4); return 0; }
