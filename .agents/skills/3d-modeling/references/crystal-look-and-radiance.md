# Crystal look, radiant light and phone review for a real-time effect

Use this when pieces of a real-time 3D character or object (transformation rubble, shards, held shapes) must look like crystal that belongs to that character, when a glowing form needs a brightness you can push very high for a test, or when the user wants to watch a live WebGL result on a phone. The motion side is [rubble shape-shift](../../full-stack-app-creation/references/rigid-rubble-shapeshift.md). For printed objects use the print and [material-variant](material-variants.md) workflows instead. Bloom code: [glow.js](../../full-stack-app-creation/assets/rubble-shapeshift/app/glow.js). Recorder: [record_page_clip.cjs](../scripts/record_page_clip.cjs).

## Method

1. **Colour from the source, not new gems.** Every piece takes the palette of the character's own skin: hyperwhite with a faint holo (HSL any hue, saturation 1, lightness 0.93 to 0.97), and the skin's darker parts and accent colours where those parts are. Body pieces keep the colour of the part they came from. In the originating run, a first pass gave the pieces gem colours (amethyst head, citrine handle and star). The user rejected it within the hour: "Crystalline as in the same color combo the character skin is". Ask, or default to the skin palette.
2. **Crystal material** (three.js `MeshPhysicalMaterial`, instanced, colour per instance):

   | Setting | Value |
   |---|---|
   | `transmission` | about 0.6 |
   | `thickness` | about the piece size |
   | `ior` | 1.55 (quartz) |
   | `dispersion` | 5 |
   | `iridescence` | 0.7 (film 220 to 560 nm) |
   | `clearcoat` | 1, with clearcoat roughness 0.03 |
   | `roughness` | 0.07 |
   | `flatShading` | on, so facets glint |

   Give the body's crystal parts the same gloss and rainbow film. **Leave likeness-critical materials alone** (an approved face, the eyes): do not let a style pass change them.
3. **HDR and bloom.** Render into a half-float target with 4× MSAA. Take a bright pass with a soft knee above 1.0, then a chain of six half-size blur and upsample steps. Add the result back and tone map with Khronos PBR Neutral, which leaves colours under about 0.8 as they were. Write the output to sRGB yourself. Rendering to a target skips three.js's own tone mapping and colour conversion.
4. **Light in real units, pre-exposed.** Make the glowing form a point light of L lumens, so candela = L / 4π, with decay 2. Compute an exposure E = (1 + glow · cd / 30)^-0.75, which adapts only part way like an eye, so more lumens still look brighter. Multiply every light, the environment intensity, the background and fog, and the unlit lines by E. The emissive term on the glowing pieces is 0.27 · glow · cd · E. Pre-exposing keeps values inside half-float range: 600k lm unexposed overflows to infinity.
5. **A test menu, not a guess.** Put the levels on the page (6k / 60k / 600k lm, with the requested value as the default) and show each one in the review clip. At 600k lm the screen whites out; say so, and ask which level to keep and whether the number meant lumens.
6. **Guard against NaN.** In the piece material, replace a NaN or near-zero normal, and replace a NaN or infinite final colour with the plain colour. In the bloom, zero any NaN, infinite or above-60k sample before blurring and before compositing. Without these guards, one bad pixel from a shrunken piece became a white ball with a black core during a leap.
7. **Phone review by clip.** A WebGL page with keyboard or controller input cannot be played on a phone. Send stills first if asked, then a short clip of the real page driven by real inputs:

   ```sh
   NODE_PATH=<playwright-core dir> node scripts/record_page_clip.cjs <url> <out> <steps.json> --chrome <exe> --setup "<camera js>"
   ```

   Encode with the command it prints. It uses the measured average frame rate, because screencast timestamps arrive out of order and per-frame durations go negative. Move the camera closer for the clip. With a fixed far camera the pieces read too small. Check a grid of frames from the clip before sending it.

## Checks

- The page's browser check still passes and the frame time holds (60 fps on an RTX 2070 at 1500 × 900 in the originating run, with transmission and bloom on).
- Stills of every form at every light level. Look at the hard moments, the leap and the stack-up, for white balls or black patches.
- The likeness check of any protected material is unchanged.

Capture record. The user named this skill as a target. Coverage before this addition: the code-video and browser-reel workflows covered deterministic reels, but not quick review clips, crystal materials, bloom or real-unit light: outcome .25, invocation .25, procedure .25, resources .25, validation .5 ≈ 30 %, so a new reference. Feedback, quoted in order:
- "give it like a 600k brightness to test";
- "Ditch the brown handle on the hammer it should be the same color crystalline and holo hints";
- "That looks amazing".

The brightness level to keep was still open when this was written. Status: provisional, see [unseen-cases.json](unseen-cases.json).
