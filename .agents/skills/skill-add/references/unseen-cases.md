# Test a skill on unseen cases

Reproducing the original task shows the capture works. It does not show the skill works on anything else. This test does.

## 1. Set cases aside before writing

Choose at least two cases that were not used to write the skill, from a different project or source than the captured task:

- **should-pass:** an input the skill ought to handle. For a checking tool, use something already known to be good.
- **should-fail:** an input the skill ought to reject, flag, or send elsewhere. For a checking tool, use something already known to be bad.

Write down the expected outcome first. Do not tune instructions, thresholds or defaults against these cases. For an existing skill, choose inputs it has never been adjusted for.

If no suitable case exists, say so and leave the workflow provisional. Synthetic variations are useful tests but do not count as proof, because the same author wrote both sides.

## 2. Record them

Create `references/unseen-cases.json` in the target skill. Record each workflow separately, so a large skill is not called proven because one part was tested. List every skill file the workflow relies on. Use generic source labels rather than private names or paths.

```json
{
  "format_version": 1,
  "workflows": {
    "<workflow-name>": {
      "captured_from": "<source of the original task>",
      "files": ["SKILL.md", "scripts/<helper>.py"],
      "cases": {
        "<case-name>": {
          "kind": "should-pass",
          "role": "unseen",
          "origin": "<a different source>",
          "input": "<what the tester is given>",
          "expected": "<observable outcome, written before testing>",
          "used_while_writing": false,
          "synthetic": false,
          "result": "pending"
        }
      }
    }
  }
}
```

For a small workflow inside a large skill, list its reference and scripts, and leave out `SKILL.md` unless the workflow's steps live there. Otherwise every unrelated edit makes the result stale.

## 3. Run each case in a fresh session

Give the tester only the skill and the case input. Do not include the original conversation, the expected outcome, or hints. A new session or a subagent works; follow the workspace's rules about delegating. Where practical, also run the case without the skill. If both do equally well, the skill is adding length rather than ability.

Judge the output on disk against the expected outcome, not the tester's own summary. Then save it; `pass` means the expected outcome occurred, so a should-fail input that was correctly rejected is a `pass`:

```sh
python3 <skill-add>/scripts/transfer.py record <skill> <workflow> <case> --result pass --observed "<what happened>" --fresh-session
python3 <skill-add>/scripts/transfer.py status <skill>
```

Omit `--fresh-session` if the tester knew the original task. The result is kept but does not count as proof.

## 4. Read the status

| Status | Meaning |
|---|---|
| `proven` | A current should-pass and should-fail case from another source both gave the expected outcome, and every regression case passes |
| `provisional` | Some of that is missing, or the files changed after the test |
| `failing` | At least one case gave the wrong outcome |

## 5. Use each failure once

After a failure, fix the general cause rather than adding an exception for that input. Rerunning a failed case turns it into a regression test automatically, so `proven` then needs a new unseen case.

`status --require-proven` exits 1 unless every recorded workflow is proven. The script checks the record, not the truth of it. It cannot confirm that a case was unseen or a result was honest.
