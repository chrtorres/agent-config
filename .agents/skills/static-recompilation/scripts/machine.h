/* The machine both builds run on: memory, screen, timer, random numbers, and the final state they print.
   Choices where CHIP-8s differ: shifts use Vx; save/load leave I alone; or/and/xor leave VF alone; sprites clip.
   The delay timer drops by 1 every TICK instructions, so runs are repeatable. `jp self` halts. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define TICK 1000
static uint8_t M[4096], SCR[64 * 32]; static uint32_t rng; static uint64_t dt_at; static uint8_t dt_val;
static const uint8_t FONT[80] = {0xF0,0x90,0x90,0x90,0xF0,0x20,0x60,0x20,0x20,0x70,0xF0,0x10,0xF0,0x80,0xF0,0xF0,0x10,0xF0,0x10,0xF0,0x90,0x90,0xF0,0x10,0x10,0xF0,0x80,0xF0,0x10,0xF0,0xF0,0x80,0xF0,0x90,0xF0,0xF0,0x10,0x20,0x40,0x40,0xF0,0x90,0xF0,0x90,0xF0,0xF0,0x90,0xF0,0x10,0xF0,0xF0,0x90,0xF0,0x90,0x90,0xE0,0x90,0xE0,0x90,0xE0,0xF0,0x80,0x80,0x80,0xF0,0xE0,0x90,0x90,0x90,0xE0,0xF0,0x80,0xF0,0x80,0xF0,0xF0,0x80,0xF0,0x80,0x80};
static void trap(const char *why, unsigned pc) { fprintf(stderr, "TRAP: %s at 0x%03X\n", why, pc); exit(3); }
static void boot(const uint8_t *rom, size_t n) {
  memset(M, 0, sizeof M); memset(SCR, 0, sizeof SCR); memcpy(M, FONT, 80); memcpy(M + 512, rom, n);
  rng = 0x2545F491u; dt_at = 0; dt_val = 0; }
static uint8_t rnd8(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng >> 24; }
static uint8_t dt_get(uint64_t now) { uint64_t d = (now - dt_at) / TICK; return d >= dt_val ? 0 : dt_val - d; }
static void dt_set(uint8_t v, uint64_t now) { dt_val = v; dt_at = now; }
static uint8_t draw(unsigned x, unsigned y, unsigned n, unsigned I) {
  uint8_t hit = 0; x &= 63; y &= 31;
  for (unsigned r = 0; r < n && y + r < 32; r++) for (unsigned c = 0; c < 8 && x + c < 64; c++)
    if (M[(I + r) & 4095] >> (7 - c) & 1) { uint8_t *p = &SCR[(y + r) * 64 + x + c]; hit |= *p; *p ^= 1; }
  return hit; }
static uint32_t fnv(const uint8_t *p, size_t n) { uint32_t h = 2166136261u; while (n--) h = (h ^ *p++) * 16777619u; return h; }
static void dump(const uint8_t *V, unsigned I, unsigned sp, uint64_t n, int show) {
  printf("V="); for (int i = 0; i < 16; i++) printf("%02X", V[i]);
  printf(" I=%03X sp=%u n=%llu dt=%u rng=%08X mem=%08X scr=%08X\n", I, sp, (unsigned long long)n, dt_get(n), rng, fnv(M, 4096), fnv(SCR, 2048));
  if (show) for (int y = 0; y < 32; y++) { for (int x = 0; x < 64; x++) putchar(SCR[y * 64 + x] ? '#' : '.'); putchar('\n'); } }
