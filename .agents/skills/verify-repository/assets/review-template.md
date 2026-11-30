# Repository verification review

Record repository URL and revision, intended claim and target environment, authorized scope, artifacts and checksum sources, commands and prerequisites.

| Claim | Evidence/test | Outcome | Limitations |
|---|---|---|---|

Use pass, fail, blocked, or not tested. Record measurements with settings and units. Link raw logs and machine-readable results. State remaining semantic checks and the next validation required before adoption.

For a batch, repeat the claim table per repository and retain a separate summary/selection decision with its reason. A passing component does not make a blocked native validator or untested workflow pass. Record original and corrected test attempts, exact prerequisite changes, dependency versions, subprocess interpreter/PATH resolution, and excluded live tests.

For a later authorized source download, add the selected URL, reviewed commit, destination, actual HEAD, upstream remote, clean-state/source-hash checks, conditional pass scope and exclusions to a download manifest. State whether dependencies or integrations were enabled. Never transfer a reviewed verdict to a newer untested commit.
