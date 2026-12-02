# Owner likeness and a realism pass on a runtime character

Use when a game character was reviewed as "cartoonish", needs believable period clothing, richer cloth motion, and the owner's own face. It extends [runtime character fit](runtime-character-fit.md), [one cloth style across a whole outfit](runtime-outfit-cloth.md) and [photo-based refinement](photo-based-refinement.md); read those first. Values below are placeholders.

## 1. Turn the complaint into graded checks

Write the owner's complaints verbatim as a list (for example: cartoonish; garment design; patterns and regalia; curvature; motion). The report grades each one **fixed, improved or still weak**, with the image that shows it. Passing browser checks establish that the asset loads, plays clips and moves; they say nothing about whether it looks right. State the weak items first in the hand-off; an honest "face reads as a projected photo" beats a green check count.

## 2. Garment and regalia research

- Research each real garment's construction and cite a source per correction in a ledger (claim, source, supported or not confirmed). Examples of facts worth checking: which side a robe closes over, pleat counts and which leg carries the extra one, how a stiff back board sits, how sword wraps and cords run, how strap sandals tie, how layered armour plates are laced.
- Mark inferred dimensions as inferred. Mark conflicting sources and say which you followed.
- Design an **original** crest and original textile patterns. Third-party style references are direction only: never reproduce one character, and keep the references' file names and source names out of project files and metadata (call them "owner-supplied style references").
- Patterns belong where a real garment carries them, subtle and worn; check which read at game distance and say which do not.
- Curvature needs real anatomy under the cloth and designed folds; procedural ripples read as regular. Say whether folds are simulated, sculpted or designed functions, and whether normal maps come from a high-to-low bake or from height fields.

## 3. The owner's face from a photo

- Process the photo **locally only**. Keep only the derived textures (albedo, normal, brows) in the version directory. Record the photo's path and SHA-256 in the manifest as an input and state that the version cannot be rebuilt without it. Keep the one image that shows the photo (a landmark overlay comparison) in the evidence folder, never in the version.
- Fit a neutral base head to detected landmarks; scale the head from the base mesh's eye spacing and cross-check against iris diameter (a human mean is a sanity bound). Report residuals as fit residuals, not independent holdouts.
- A single frontal photo cannot establish the profile: say what was inferred, and ask for side and three-quarter photos.
- Expect these defects and look for them in close-up renders: a hairline seam where the projected texture ends, pale patches from uneven light in the photo, glassy eyes, blotchy beard edges. If the face is not ready, cover it: make the face wrap a separate node, default it visible by setting visibility in game code, and keep a second node for the lowered state. Do not rebuild the asset to hide a weak face.

## 4. Keep the game contract

- Keep every node name, anchor, grip, blink target and toggle the game uses; verify with a script that lists them and reports zero missing. Move positions only when the design requires and list what moved.
- Keep the skeleton and rest proportions so existing clips still play; prove idle, walk and run play on the new model with finite transforms and feet on the floor.
- Add new cloth anchors for new chains (tails, cords, panels, sleeves) and document them in a machine-readable file for the integration package. Show motion in the review with the game's own cloth engine under walk, run, turn and stop; say what the review simulates and what the game does today.

## 5. Budgets and file size

- State triangles, primitives, materials, texture count and approximate GPU texture memory (RGBA8 with mipmaps), and the file size.
- A file-size cap in a test measures download time, not play experience. If the owner raises the cap, change the one assertion and keep the protection where it belongs: runtime budgets (draw calls, triangles, texture memory, frame time) and a recorded load time before and after.
- Hard-coded scale constants in old browser checks tie tests to the retired model; derive the expected value from the asset's own metadata.

## 6. Machine discipline

Heavy Blender jobs (bakes, subdivided copies, path-traced stills) run under the memory cap with `run_capped.py` and under a shared lock file when another job uses the machine, after `free -h`. Use Workbench or EEVEE previews and low subdivision for iteration. Stop the review server when finished and confirm with `ss -ltnp`.

## Capture record

- **Comparison:** the user directed that this skill be updated; extension was chosen, with no duplication score recorded. The existing character-fit and outfit-cloth references cover fit and cloth mechanics; this reference adds the complaint-driven realism loop, likeness handling and budget/file-size guidance.
- **User feedback preserved (paraphrased):** the character looked cartoonish and the clothes unrealistic (design, patterns, regalia, curvature, movement, elegant yet chaotic); use the owner's face from a photo; cover the face with the mask for now and refine later; raise the file-size cap without affecting play.
- **Observed results as examples, not current passes:** a rebuilt character at roughly three times the triangle count passed its browser checks and was approved with the face covered; the face close-up and procedural folds were graded still weak.
- **Generalized categories:** project, character and file names, paths, ports, hashes, counts specific to the run.
- **Limits:** likeness quality was judged by eye against one frontal photo only.
