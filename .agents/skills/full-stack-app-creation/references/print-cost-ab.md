# Print cost and profile A/B

Use this when someone needs to compare sliced print jobs. The usual questions are what a part costs, what the batch
costs, and which settings actually differ between two slices. The runnable example is
[assets/print-cost-ab](../assets/print-cost-ab/README.md).

## Product decisions that carried weight

- **Local and private by construction.** Files are read in the page with FileReader. The app has no backend and makes no network call. A static test checks that the app contains no URL, `fetch` or beacon. Only the user's four numbers are kept between visits. The files are not.
- **Separate the rules from the page.** `gcode.js` holds the parsing and the cost arithmetic. Node can import it directly, which means the asset's static test can check the rules without a browser.
- **Price what will actually happen.** Energy uses the buffered time. Real prints overrun the slicer estimate by 10–15 %, so the buffer is a visible input.
- **The diff answers the A/B question.** The settings table opens on "only differences". On two coupon slices it showed exactly the three changed keys. The block markers PrusaSlicer writes (`prusaslicer_config = begin/end`) are not settings and are skipped.
- **Untrusted text.** File names and setting values are inserted with `textContent` only.

## Verification pattern

The browser checks drive the real page over the Chrome DevTools Protocol: file inputs, typing, clicks, reload and a real download. Every value shown is compared with the check's **own** reading of the same files. The check does not import or call the app's code.

There are 18 checks:
- empty states;
- a refused non-G-code file;
- per-row and batch numbers;
- the diff, which must list exactly the differing keys with each file's own value;
- the filter;
- re-pricing when a number changes;
- persistence after a reload;
- CSV contents;
- removing a file;
- infill pricing with the cheapest pattern marked;
- a refused malformed table;
- keyboard order;
- no sideways scroll at phone width.

A deliberate fault, pricing energy on the unbuffered time, must fail the row, batch and CSV checks.

Observed while building it: a visually-hidden table header (`position: absolute`) inside a horizontally scrolling table escaped the scroll container and widened the page by 163 px at phone width. Give the scroll wrapper `position: relative`.

## Capture record

Captured 2026-12-09 from a learning track built on a short slicer-settings video. Its print-cost idea was rebuilt as our own app. The video's sales and advertising advice was deliberately left out.

**Comparison before extending** (skill-add rubric; factors in the order outcome, scope and inputs, procedure, resources, validation):

| Candidate | Evidence | Factors | Score | Decision |
| --- | --- | --- | ---: | --- |
| full-stack-app-creation | Buildless local apps with CDP browser checks against independent judges (reference overlay, posable mannequin). There is no print-cost or G-code app. | 0.5, 0.5, 0.75, 0.5, 0.75 | 60 % | Extend full-stack-app-creation as a new asset, which is the plan's destination. |
| tinkering | Reads G-code (`check_stringing.py`, `vendor_gcode_profile.py`) but has no app. | 0.5, 0.25, 0.25, 0.25, 0.25 | 30 % | Not chosen. The infill study it feeds lives there. |

**Resource disposition.** Bundled: the app, the server, a synthetic fixture generator, the browser checks, `reproduce.sh` and `requirements.txt`. Kept outside the skill: the lab run on real coupon and infill G-code, which also passed 18/18.

**Feedback.** Paraphrase: "verify against the completed work, not just by the agent's word."
- Response: every displayed number is judged by an independent reading of the same files.
- The fault injection fails as intended.
- Limit: the OrcaSlicer patterns are tested only on synthetic text.
