# Creature locomotion: ray-cast feet, two-bone IK, gait, wall and ceiling climbing

Use this when a creature has to walk procedurally over surfaces in a browser app: on the floor, up walls and
across ceilings, with feet that stay planted. The runnable example is
[assets/creature-locomotion](../assets/creature-locomotion/README.md).

## Method

Keep the simulation in a plain module with a fixed time step. It then runs under Node for tests, and the page can
replay any frame. Each step does the following.

1. **Move and turn the body.**
   - Probe straight ahead. When a wall comes within `lookAhead`, start a turn and **keep that target wall until the turn completes**.
   - Advance the turn by the distance travelled, but never behind the gap-based schedule `(lookAhead − gap)/(lookAhead − bodyHeight)`. That way the turn is finished by the time the body is `bodyHeight` from the wall.
   - Hold the body exactly `bodyHeight` off the surface it is on, and at least that far from every other wall.
2. **Pick foot targets.**
   - Cast rays from beside each hip along −up, forward-down and back-down. The hit nearest the hip wins.
   - If every hit is beyond comfortable reach, fall back to the closest point on any wall.
3. **Gait.**
   - A foot stays planted until its ideal target is more than `stepDistance` away, or its planted point nears the end of the leg's reach.
   - Feet step in diagonal pairs. A pair lifts only when the other pair is fully planted.
4. **Feet lead the body.** When a planted foot reaches 97 % of its leg length, translation and turning slow to a stop until that foot steps. This gate is what makes "no sliding" true at corners.
5. **Two-bone IK** with an analytic law-of-cosines solve. The knee is pushed up and outward.
6. **Tail.** Each point keeps its segment length to the one in front. In a convex room, drop the into-wall part of the segment's direction before restoring the length. Clamp the tail root inside the room.

Model the creature in Blender as one named node per part. Each segment is modelled along +Z from its pivot, which the exporter turns into +Y. The app then places a segment by putting its origin on one joint and turning +Y toward the next. Write the rig sizes to a JSON file that the app loads, so the geometry and the simulation share one set of numbers.

## What failed first (all measured)

- **The body walked through the wall.** Averaging the feet's hit normals alone did not stop it, so a forward probe was added.
- **A body floating off the averaged corner plane deadlocked** with its feet out of reach.
- **Distance-only turning made the body pivot in place** once it touched the wall, and planted feet slid up to 42 mm.
- **The turn reset mid-way** when the forward probe missed, then jumped by 0.8 in one frame.
- **Tail problems:** pushing tail points out of a wall stretched segments by 31 mm. Restoring the length afterwards pushed points 40 mm back through the wall. Just after a corner the tail root itself was inside the floor.

## Verification pattern

Judge the *rendered* scene, not the app's own state:
- Read every node's world matrix over CDP.
- With your own geometry, check:
  - segment lengths and that each segment points hip → knee → foot;
  - planted feet within 1 mm of a wall;
  - planted feet not moving, frame by frame, through the corner;
  - the body clear of every wall;
  - the body's rendered up axis on the floor, the wall and the ceiling at chosen frames;
  - the diagonal gait rule;
  - tail length, and the tail inside the room;
  - non-blank views;
  - exact replay.
- Inject a fault by removing the reach gate. The planted-foot checks must fail. They did, at 70 mm and 144 mm.

## Capture record

Captured 2026-12-09 from a learning track built on a short video of a procedurally animated lizard climbing walls. The method was rebuilt from scratch, with our own model and code.

**Comparison before extending** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| full-stack-app-creation | Has `real-world-physics.md` and a locomotion example for a humanoid without legs; playable 3D with a fixed step; CDP browser checks judged independently. It has no legged IK, foot planting or surface climbing. | 0.5, 0.5, 0.5, 0.75, 0.75 | 60 % | Extend it as a new asset and reference, as the plan directs. |
| 3d-modeling | Covers the runtime GLB with named pivots (`runtime-glb.md`), but the work here is browser simulation. | 0.25, 0.25, 0.25, 0.5, 0.25 | 30 % | Not chosen. The GLB recipe is in the asset's `tools/`. |

**Resource disposition.** Bundled: the app, vendored three.js (MIT), the GLB builder, the server, Node tests, browser checks and `reproduce.sh`. Kept outside the skill: the lab run's screenshots.

**Feedback.** Paraphrase: "verify against the completed work, not just by the agent's word."
- Response: the 17 browser checks read rendered transforms.
- The Node tests run the full walk.
- The no-gating fault fails as intended.
