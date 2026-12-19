# A body that dissolves, travels as a swarm and takes other shapes

Use this for a playable or interactive figure that must come apart into particles (leaves, petals, shards), move as a swarm, and settle into a shape it keeps. For an ordinary panel or button transition use CSS instead. Runnable example: [assets/swarm-shapeshift](../assets/swarm-shapeshift/README.md). When the look comes from a clip, study it first with [learn an effect from a clip](../../3d-modeling/references/effect-from-clip.md).

## Method

1. **Build the body from the particles.** Do not fade a mesh out and particles in. Sample points evenly by area over the skin, keep each point's bone weights, and recompute every place from the posed skin each step. Hide the mesh.
2. **One rule for flight.** Give each particle its own delay. It chases where the head was that long ago, plus its own offset. A fast head gives a snake; a head at rest gives a ball, with no separate state. Bend the delays so most are short: dense in front, ragged behind. Shrink the delays with speed, or the ball never closes.
3. **Order by height.** Release from the top down and rebuild from the top down, each with a little random scatter. Pile up where it lands, then settle each particle over about 0.2 s and lock it to its place, so a whole shape cannot lag behind its own motion.
4. **Loose particles are a separate pool** with gravity, drag, flutter and a short life: crumbs in flight, a skirt on a leap, a burst on landing.
5. **A shape is only a list of places.** Write each as points with normals and a height from 0 to 1. Match particles to places by height rank, so the top of one shape becomes the top of the next. Change shape in the middle of a short gathering (about 0.4 s), never while particles are locked.
6. **Held shapes.** Keep the chosen shape in one variable that only a request changes. Dashing, leaping and landing must all return to it. The latest request wins when several arrive quickly. Give each shape its own way to stand and travel (a hammer hops, a star floats) and one action.
7. **Read at a glance.** Lay particles flatter on hard objects than on foliage, drift each particle's colour to the new shape, and for a light source dim the scene as well as adding glow. Keep the added light low enough that the ground does not burn out.

Keep the simulation and the shape mathematics free of drawing. They then run in Node, and the renderer only copies places into instances.

## Checks that found real faults

- Whole when standing; head released before feet; all released in time; ball radius and centre; rebuild time and order; loose pool empties.
- Shape geometry: points inside the outline, normals outward, every part covered, and tips and notches at the right angles. Counting particles per sector does not catch a star with the wrong number of points.
- A swing: compute the lowest corner of the rigid shape at every step. In the originating run the hammer head passed 0.37 m under the ground for a few frames, which no still showed. Limit the height by that corner.
- Particles that stream and wrap around may only jump while nearly invisible.
- In the browser with real keys: take each shape, wait, move, dash, leap, act, and assert the shape is still held; press several shapes quickly; switch fast for a few seconds; measure frame times.
- Plant a fault in a copy for each rule and confirm the check fails.

## Pitfalls

- An action tested with "is it in the air" fails on the first step if the swarm starts slightly above its hover height. Start actions from the body too, not only from the swarm.
- In GLSL write `22.0`, not `22`. A blade or leaf lit from one side only: double-sided materials flip the normal, so half of flat foliage goes black.
- Disposing an effect's last material throws its shader away and the next use stalls. Keep one of each alive and compile at start.
- A test stepper must also advance effects and colours, or stills show frozen flashes that the live page does not have.
- Additive halos clip in a hard line at the ground unless depth testing is off; then leave their centre nearly clear so the shape stays readable.

Capture record. The user named this skill as a target. Coverage before this addition: outcome .25, invocation .5, procedure .25, resources .25, validation .5 = 31.25 %, so without that direction it would have been a separate skill. Feedback: "the leaf clip works GREAT!" after four side-by-side rounds; then a request for shapes "I can maintain". The held shapes passed the checks above; the user had not yet reviewed them when this was written. Excluded: the reference clips, the project's figure, scene and names. Status: provisional, see [unseen-cases.json](unseen-cases.json).
