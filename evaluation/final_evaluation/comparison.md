# Final Evaluation Summary

All values below are recomputed from the released JSON files with the official
EgoBench evaluator, GT, scenario databases, and tools at commit
`2036ce572336cbf0dc0163f6c003f3973d1fa32f`. **Official Micro** follows the
official scenario-task-weighted aggregation. **Global-call Micro** pools all
correct and GT calls directly and is included only as a secondary diagnostic.

## Clean Runs

| Setting | Tasks | Tool | Result | Joint | Official Micro | Global-call Micro |
|---|---:|---:|---:|---:|---:|---:|
| Full | 96 | 83/96 (86.46%) | 84/96 (87.50%) | 83/96 (86.46%) | 90.49% | 311/348 (89.37%) |
| Sanitized | 96 | 77/96 (80.21%) | 81/96 (84.38%) | 77/96 (80.21%) | 86.62% | 300/348 (86.21%) |

## Five Logical Repeats

| Setting | Trials | Tool | Result | Joint | Official Micro | Global-call Micro |
|---|---:|---:|---:|---:|---:|---:|
| Full | 480 | 393/480 (81.88%) | 409/480 (85.21%) | 392/480 (81.67%) | 89.46% | 1538/1740 (88.39%) |
| Sanitized | 480 | 381/480 (79.38%) | 393/480 (81.88%) | 379/480 (78.96%) | 84.61% | 1461/1740 (83.97%) |

## Task-Level Joint Frequency

The `>=k/5` columns are cumulative; `0/5` is exact.

| Setting | 5/5 | >=4/5 | >=3/5 | >=2/5 | >=1/5 | 0/5 |
|---|---:|---:|---:|---:|---:|---:|
| Full | 58 | 77 | 83 | 86 | 88 | 8 |
| Sanitized | 57 | 71 | 80 | 83 | 88 | 8 |

The repeat counts describe observed run-to-run variability. They are not
presented as precise per-task success probabilities.
