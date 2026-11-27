# History note

On 2026-11-27 the commit history was rewritten for one reason only: the author
and committer email on all 16 commits was changed from a work address to
pawelbur05@gmail.com. No file content, commit message, author date or commit
order changed.

Rewriting the email changed every commit hash. Files written before the rewrite
(the data manifests, `reports/baseline-buy-and-hold.md` and the README) still
cite the original hashes. This table maps each original hash to its new one, so
those citations can still be followed.

| original | rewritten | commit |
|---|---|---|
| `47c92ae` | `3ab430d` | Freeze the research contract before any engine code |
| `439c93f` | `4111fc4` | Freeze the raw BTCUSDT 1h dataset and report its completeness |
| `497f1cc` | `085cc75` | Implement the frozen data defect policy |
| `b04ef29` | `1f43170` | Amend the hole rule: drop the forced close, extend the embargo |
| `96be305` | `2a63fc4` | Add the engine and baseline 1, and pin them to a hand calculation |
| `2bf42e5` | `0445055` | Pre-register the prediction, widen MarketData, forbid intrabar fills |
| `ca5db9a` | `ef1ed89` | List the open walk-forward decisions by name, without values |
| `0d17d84` | `e7ff278` | Build the delta-Sharpe verdict, and separate it from the power sketch |
| `c3c88c1` | `54dc66c` | Freeze the walk-forward specification and record the rounding-error finding |
| `f25e0a8` | `4e04600` | Build baseline 2 and keep the draw count at 1000 |
| `1c22d13` | `892e7fc` | Add the exposure-match tripwire and record the erosion precedent |
| `196ca3b` | `e2c15c7` | Freeze the phase 5 gate: what gets measured, and on which window |
| `2d6df3e` | `2963e0b` | Run the three declared strategies. All three fail. |
| `d377456` | `34da02d` | Write up the negative results as the product of the phase |
| `eb120b5` | `2d47d69` | Close the repository as a measurement instrument at 3 of 30 |
| `e84e624` | `6adacb1` | Record the procedural finding, name the direction rule, close the last section |
