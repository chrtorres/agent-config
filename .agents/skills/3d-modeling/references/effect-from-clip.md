# Learn an effect from a clip and rebuild it

Use this when someone shows a clip of a visual effect or transformation and wants the same thing in their own scene, in a browser or in Blender. To re-render a whole filmed shot, use [recreate a shot from a clip](recreate-from-clip.md). Do not copy protected characters, logos or branding: rebuild the behaviour on the user's own or an original figure.

1. **Identify the source.** Compare the paths you were given: two can be the same file. Look in the folder for related takes (a maker's prototype often shows the mechanism more clearly than the finished version). Say which files you used.
2. **Look before explaining.** [clip_sheets.py](../scripts/clip_sheets.py) `overview` for the whole clip, then `window` for each change of state at 12 to 18 frames per half second to second, and one or two large crops for particle shape and size. Keep sheets in scratch space.
3. **Write the rules, not the pictures.** List the states, what starts and ends each, its duration, what moves first, and what is left behind. Ask what single rule could give several states. In the originating run a delayed chase of the head's path explained both the snake and the ball.
4. **Measure what you can:** durations from timestamps, sizes against a known length such as the figure's height, colours with `colours`. Displayed colours include the clip's light, so use them as targets for your render, not as material values.
5. **Script the same journey.** Give the rebuild a replay with the same beats at the same seconds, driven through the same controls the user will have. Step it in fixed time so any moment can be rendered again.
6. **Compare at the same moments.** Render `t<seconds>.png` at 20 to 30 times and use `compare`. Fix the largest difference first; in the originating run the order was element size and colour, then timing, then shape, then camera. Four rounds were enough. Judge by eye and say so; this is not a score.
7. **Deliver with the differences.** Name what still differs. Offer slow motion and a replay button. Wait for the user's verdict before extending the effect.

For the swarm itself see [a body that dissolves and takes other shapes](../../full-stack-app-creation/references/swarm-shapeshift.md).

Capture record. The user named this skill as a target. Coverage before: [recreate-from-clip.md](recreate-from-clip.md) is closest: outcome .5, invocation .5, procedure .5, resources .25, validation .5 = 46.25 % (it recreates a shot with its camera and look, not the behaviour of an effect). Feedback: "the leaf clip works GREAT!". Excluded: the clips, their frames and the project scene. Needs OpenCV and NumPy, already in [requirements.txt](../requirements.txt). Status: provisional, see [unseen-cases.json](unseen-cases.json).
