# Assembly audit and visual explanation

## Establish what is actually assembled

Read the authored build script, dimensions, exported part identities and reported hardware, not only a prose guide. Separate repeated segments from completed subassemblies: a collection of segments can form two rails while a collection of paired halves forms three bridges. A wrong count in the narration can be more confusing than a missing detail.

For each distinct joint, record a task-local table:

| Joint | Input pieces | Screw and nut | Head seat / pocket | Direction / access | Evidence / limit |
|---|---|---|---|---|---|
| Caller-defined joint | Actual part IDs | Actual purchased lengths and quantities | Top, underside, recess or slot | Entry, transit and final placement | CAD dimensions versus physical test |

Calculate the stack from the head's actual seat to the nut's first and last engaged threads. Include washers, gaps and whether a captured nut can lift against the lip. Check tip protrusion, bottoming, nearby components and the bearing surface under the head. Do not prescribe a universal engagement threshold from the historical example. A longer screw can bottom out, a washer can remove needed reach, and a slot can block a plausible-looking final pose.

When documentation is wrong, record an erratum and show it clearly. If demonstrating an alternative using already owned hardware, identify it as a trial, state the nominal dimensions and require the relevant real fit check before loading. Never silently change the design or depict an untested alternative as an approved fix.

## Make motion legible

- Begin wide enough to identify the assembly; isolate the confusing joint, then return to the full relationship.
- Distinguish printed parts, metal nuts and screws by both labels and color. Keep the mapping stable throughout.
- Show nut loading before the pocket becomes inaccessible. Show where a screw head remains after seating.
- Use the actual insertion direction: upward from underneath is a different operation from downward through a slot. Show head/shaft clearance along the whole path.
- Keep spares and waiting parts away from the active work area. Avoid unexplained floating nuts next to another joint.
- Put leaders at the actual moving part, not a fixed screen position. Recompute them for every frame, including resumed frames.
- Use a labeled schematic section for hidden internals. Keep schematic colors consistent with the real meshes, and identify omitted threads/clearances.
- Judge framing inside the region left after overlays. A mathematically centered camera may crop a screw head or hide it behind the title.

A continuous shot may have multiple close-up targets and changing chapter captions. Ease position, orientation and scale through stage boundaries; evaluate motion across the entire timeline. Hold a final assembled view long enough to understand what repeats and which supports remain independent.

## Narration and caption semantics

Narration should name the part, action, direction and fastener size before or as it moves. Prefer one distinct instruction per sentence. Sentence boundaries are the starter's caption unit. Preserve negations with their action. If a sentence does not fit two readable lines, shorten it or deliberately split it at a meaningful clause; do not silently truncate.

Word-weighted caption timing is approximate alignment, not forced alignment. Listen/inspect samples around important actions and adjust the timeline if needed. A speech library reporting success does not prove intelligible speech; decoded audio non-silence is only a technical check. The starter's synthetic body, bolt and nut demonstrate the pipeline; they do not certify a real hardware joint.
