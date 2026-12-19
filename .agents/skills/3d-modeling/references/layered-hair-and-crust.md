# Long stylised hair that covers the neck, with a crust at the scalp

Use this when long hair on a figure shows daylight beside the neck, looks glued to the crown, or has a painted scalp that does not match the strands. For fur or a short coat use the coat workflow instead.

## Cause first

Hair that all starts on the crown keeps its backward speed and falls in an arc away from the neck. Making it thicker does not close that gap. Measure the gap before and after with [see_through.py](../../sketch-design/scripts/see_through.py) on a render with a clear background, same camera.

## Layers, inside to outside

1. **Nape strands.** Start along the nape hairline and grow down step by step. After each step, project the point back to a small set distance from the posed skin. Keeping strands out of the body is not enough: the neck curves away and they fall straight.
2. **Fill.** Blend between a nape strand and the part of an outer strand below the nape, at shares from 0 to 1, and push each point out of the body again.
3. **Drape.** Start behind and above the ears, fall nearly straight, cling to the side of the neck, then turn back over the shoulder. Ease that turn over about a third of the strand, or it kinks.
4. **Outer locks** as before. Strays only here.

## Crust and fade

- Cover the painted scalp with short pieces that lie the way the hair is combed, sampled by area where the texture is hair. Carry them to the hairline, but keep clear of brows and beard if the face is approved.
- Store the distance along each strand (0 scalp, 1 tip) as a UV coordinate. One colour ramp then fades crust and strands together, and a drawing pass can read it.
- For dark crystal, give each facet its own flat grey, a soft colour on about half, a bright edge, and a few facets that catch the light. Dark hatching over dark facets hides them, so thin it there.
- Colour in the dark parts looks much stronger than the same amount on white. If the owner's rule is "faint", halve the first try and look again.

## Check

Side, back and three-quarter views, a close-up of the hairline, see-through area, and the approved-face check. Count strands from the parameters for any caption. A drawing does not change the playable or printed model: say so, and update that separately after approval.

Capture record. The user named this skill as a target. Coverage before: outcome .25, invocation .25, procedure .25, resources .25, validation .5 = 27.5 %. Feedback: "the black hair should be crust crystalline as it lightens toward the end of the hair lines ... hair falling would fill the space between the hair and the neck", then "a little more full to cover the neck naturally, also, more crystalline and holo to match where the hairline is". Result: see-through area beside the neck went from about 7,700 pixels to 0 in the same view; the user had not yet approved the last sheet when this was written. The generator is tied to one private figure and is not bundled; the steps above are what transfers. Status: provisional, see [unseen-cases.json](unseen-cases.json).
