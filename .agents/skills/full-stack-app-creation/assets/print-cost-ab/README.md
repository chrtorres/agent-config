# Print cost and profile A/B (runnable example)

A buildless browser app for comparing sliced G-code files. Drop in two or more files and enter filament $/kg,
the printer's average watts, $/kWh and a time buffer. It shows:
- the cost per part and for the whole batch (material + energy, with the energy priced on the buffered time);
- the slicer settings side by side, with "only differences" and a filter;
- an infill-study table, priced with the same numbers, with the cheapest pattern per part marked;
- a CSV export.

Files are read in the page with FileReader and are never uploaded. Only the four numbers are kept between visits,
in `localStorage`. The procedure is in [print-cost-ab.md](../../references/print-cost-ab.md).

| Path | What it is |
|---|---|
| `app/` | `index.html`, `app.js` (page), `gcode.js` (parsing and cost arithmetic, kept separate so the rules are easy to check), `styles.css`. No build, no CDN. |
| `tools/serve.py` | Serves the app on 127.0.0.1 on a free port. Standard library. |
| `fixture/make_fixture.py` | Synthetic inputs: two PrusaSlicer-style files that differ in three settings, a multi-day file, an OrcaSlicer-style file, a file with no estimate and an infill table. |
| `tests/check_cost_app.py` | 18 browser checks over the Chrome DevTools Protocol. Every value is judged against the script's own reading of the same files. Needs `requirements.txt` and a Chromium-family browser. |
| `reproduce.sh` | Fixture → browser checks → an energy-pricing fault that must fail. |

```sh
./reproduce.sh <new-dir> <python-with-websocket-client>   # about 10 s
python3 tools/serve.py --directory app                     # open the printed URL + index.html; Ctrl+C stops it
```

Expected output: `TOTAL 18/18`, then `fault caught:` followed by the row, batch and CSV checks failing.

Limits:
- The OrcaSlicer lines are parsed from the patterns of its documented output. They are tested only on the synthetic file, not on a real Orca file.
- Energy uses one average wattage for the whole print. Heat-up and the heated bed are not modelled separately.
