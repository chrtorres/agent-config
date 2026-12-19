# A body that breaks into rubble, travels as a rockslide and stacks back up

Use this for a playable or interactive figure that must come apart into **rigid pieces that obey gravity** (stones, crystal, bricks, ice), pile up, move as a rockslide, leap as a cloud and rebuild itself as the body or as other held shapes. For light pieces that float and swarm (leaves, petals) use [swarm shape-shift](swarm-shapeshift.md); this workflow reuses its shapes, height matching and held-shape rules. For a pre-rendered shatter (an advert, a film shot) use Blender rigid bodies and the [3d-modeling](../../3d-modeling/SKILL.md) video workflows instead. Runnable example: [assets/rubble-shapeshift](../assets/rubble-shapeshift/README.md). The look, colour and brightness are covered in [crystal look and radiance](../../3d-modeling/references/crystal-look-and-radiance.md).

## Method

1. **Chunks sit on the real skin.** Spread chunks evenly by area over the posed mesh. Sample dense secondary parts such as layered hair at a fraction of their area, or most chunks land there. Each chunk keeps its triangle and barycentric weights, so its place (`goal`) and facing (`goalQ`) are recomputed from the posed skin every step. Size the chunks so together they cover the body.
2. **Four states per chunk.**
   - **LOCK:** sits on its place.
   - **FREE:** real physics: gravity, bounce, ground drag, stone-on-stone pushes, sleep.
   - **FLY:** thrown, with gravity and a light correction toward a moving target.
   - **HOME:** an arc from where it lies back to its place.

   Loose debris (slam spray, landing dust) is a separate FREE-only pool with a life and a shrink.
3. **Break top first.** A jagged edge (a hash of a 12.5 cm cell) runs from the top of the shape to the bottom in about 0.25 s. Above it, cut the mesh away in its fragment shader, using the same hash as the physics, and let those chunks go. Give each chunk a small outward push, the body's speed, and a slump inward so the heap has no hollow middle.
4. **A heap that stands.** Sleeping stones do not give way. Stones that roll off are tossed back on top once.
5. **Rockslide by throwing, not floating.** A stone that has rested for 0.03 to 0.14 s is thrown so it lands where the head will be in 0.2 to 0.4 s. The rubble then keeps up at 15 m/s by hopping.
6. **Leap.** Throw every stone with the head, the higher ones a little later and slower, so they come down as a column and crash. Spray debris and shake the camera on a hard landing.
7. **Stack up bottom first.** Stones arc home over about 0.5 s of staggered start times, about 0.9 s in all. Reveal the mesh only below the lowest stone not yet home, with a cold glow at the edge. Hide LOCK chunks under the revealed mesh.
8. **Change shape through the heap.** The current shape breaks, the heap lies for about 0.5 s, then the stones stack up as the new shape (matched by height rank). A shape stays until changed.

Keep `rubble.js` free of drawing so the checks run in Node. Run its physics at a fixed step (1/60 s) apart from the variable frame time.

## Checks that found real faults

- Node, with a stand-in column of the page's chunk count:
  - breaks head before feet;
  - the heap rests within 4 s, low and wide, with many stones on others;
  - no chunk under the ground and no NaN;
  - rebuild under 1.3 s, bottom before top;
  - the mesh edge never shows a place whose chunk is not home;
  - all chunks keep up with a 15 m/s rockslide;
  - a leap lands together; debris expires; worst step time.
- Planted faults (`tests/faults.test.mjs`): breaking from the feet, rebuilding all at once and no gravity are each caught. In the originating run, removing the ground clamp was **not** caught, because the collision pass clamps too. Say which faults a check misses.
- Browser, with real keys:
  - run, break, rockslide distance, heap, stack up, leap and land whole;
  - each shape whole, travelling, breaking and coming back;
  - the last of several quick shape requests wins;
  - 25 quick Shift taps leave it whole;
  - no page errors;
  - frame times while stones fly.

## Pitfalls

- Stones collide as balls of half their width, so they sink into each other: 38 % of their reach in the worst 5 % of contacts. Stills hide it. More push passes cost frame time.
- The worst physics step comes right after a break, with everything awake plus full debris: 6 to 6.5 ms in Node for 2,720 bodies. Test slower machines before raising the count.
- A chunk scaled almost to zero has no usable facet normal. Its pixel shades as NaN, which is harmless alone but becomes a white ball once bloom blurs it. Guard both the material and the bloom.

Capture record. The user named this skill as a target. Coverage before this addition: the swarm workflow already covered held shapes, height matching and Node checks, but not rigid physics, the mesh cut, the rockslide throw or the bloom: outcome .5, invocation .5, procedure .5, resources .5, validation .75 ≈ 52 %, so a new reference beside the swarm one. Feedback, quoted in order:
- "lovwe the moves" (on a phone clip of the rubble);
- "Crystalline as in the same color combo the character skin is";
- "Ditch the brown handle on the hammer";
- "That looks amazing" (on the reworked clip).

Excluded: the project's figure, its scene, its reference clip and its names. Status: provisional, see [unseen-cases.json](unseen-cases.json).
