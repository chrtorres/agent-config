# Reference overlay review (runnable example)

A buildless browser app that lays a model version over its reference photo from the matched camera and scores the match there: silhouette IoU against a reference mask, and pixel residuals for named landmarks split into **fit** and **holdout**. The procedure is in [reference-overlay-review.md](../../references/reference-overlay-review.md).

| Path | What it is |
|---|---|
| `app/` | `index.html`, `app.js`, `styles.css` and a vendored three.js r187 subset (MIT, `app/vendor/LICENSE`). No build, no CDN. |
| `tools/build_review.py` | Assembles a self-contained review folder from an image, optional mask, camera, landmarks and GLBs, then validates it. Standard library. |
| `tools/validate_review.py` | Checks `review.json` and every file it names. Standard library. |
| `tools/serve.py` | Serves one review folder on 127.0.0.1, free port by default. Standard library. |
| `fixture/make_fixture.py` | Blender 4.5: a synthetic toy figure, its reference photo and mask, three GLB versions (wrong, close, and the truth as an alignment control) and the expected scores computed in Blender. |
| `fixture/split_truth.py` | Turns the fixture's truth file into `camera.json` and `landmarks.json`. |
| `tests/test_validate_review.py` | Contract tests (standard library). |
| `tests/check_overlay_app.py` | 39 browser checks over the Chrome DevTools Protocol. Needs `requirements.txt` and a Chromium-family browser. |
| `reproduce.sh` | Fixture → review → browser checks → a 2 % field-of-view fault that must fail. |

```sh
./reproduce.sh <new-dir> <python-with-requirements>      # about 25 s
python3 tools/serve.py --directory <new-dir>/review      # open the printed URL; Ctrl+C stops it
```

Expected: `TOTAL 39/39`, then `fault caught:` with the alignment-control checks failing. The truth model scores IoU ≈ 0.9998 with landmark error ≤ 0.001 px, which proves the camera conversion; v1 ≈ 0.796 and v2 ≈ 0.957 match the Blender values within 0.0002.
