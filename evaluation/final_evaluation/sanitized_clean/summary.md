# Official-GT Aligned Evaluation

- run_id: `20260708-rebuttal-sanitized-final-210913`
- prompt_variant: `sanitized`
- repeat5: `False`
- selected source: `ego-link/egolink2026@2036ce572336cbf0dc0163f6c003f3973d1fa32f:code/track2/EgoBench/analysis_scripts/evaluate_interaction_test.py`
- selected task source: `official-evaluator-verified-against-frozen-final`
- selected task total: `96`
- output dir: `evaluation/final_evaluation/sanitized_clean`

## Overall
| Trials | Tool | Result | Joint | Micro |
|---:|---:|---:|---:|---:|
| 96 | 77/96 (80.21%) | 81/96 (84.38%) | 77/96 (80.21%) | 86.62% |

## Per Scene
| Scene | Trials | Tool | Result | Joint | Micro |
|---|---:|---:|---:|---:|---:|
| retail6 | 20 | 18/20 (90.00%) | 18/20 (90.00%) | 18/20 (90.00%) | 46/52 (88.46%) |
| retail10 | 20 | 16/20 (80.00%) | 17/20 (85.00%) | 16/20 (80.00%) | 74/81 (91.36%) |
| kitchen4 | 18 | 16/18 (88.89%) | 17/18 (94.44%) | 16/18 (88.89%) | 60/63 (95.24%) |
| restaurant5 | 18 | 14/18 (77.78%) | 14/18 (77.78%) | 14/18 (77.78%) | 48/60 (80.00%) |
| order2 | 20 | 13/20 (65.00%) | 15/20 (75.00%) | 13/20 (65.00%) | 72/92 (78.26%) |
