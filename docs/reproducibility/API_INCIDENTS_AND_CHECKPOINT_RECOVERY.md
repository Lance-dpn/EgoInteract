# API Incidents and Checkpoint/Resume Notes

## Classification

The external model endpoint exhibited HTTP 429 `model_cooldown` /
`usage_limit_reached`, HTTP 503 `auth_unavailable`, connection failures, and
related retry exhaustion. This note uses three directly verifiable categories:

- **Terminal API error**: the final JSON record contains an `error` caused by
  exhausted API retries.
- **Other terminal error**: the final JSON record contains a non-API terminal
  error, currently `NoVisibleAgentReply` after correction stopped execution.
- **Recovered/transient API evidence**: the final record completed without an
  `error`, but its dialogue or correction trace still contains an API failure.

These categories are intentionally mechanical. They do not infer whether a
transient failure materially changed the final answer.

The recovered/transient column below is limited to evidence retained in final
JSON records. Separately, raw clean-run logs contain successfully recovered
request-level retry messages in 2 Full task blocks (5 retry messages) and 8
Sanitized task blocks (14 retry messages). Those requests recovered within the
bounded retry policy, so they produced neither terminal errors nor final-record
transient evidence.

## Scope and Impact

| Experiment group | Records | Terminal API | Other terminal | Transient API evidence | Multiple-start logs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean full | 96 | 0 | 0 | 0 | 0/5 |
| Clean sanitized | 96 | 0 | 0 | 0 | 0/5 |
| Full repeat5 | 480 | 5 | 1 | 2 | 10/25 |
| Sanitized repeat5 | 480 | 22 | 1 | 10 | 0/25 |

### Full repeat5

Terminal API errors:

| Repeat | Scenario | Task |
| --- | --- | ---: |
| rep01 | order2 | 27 |
| rep01 | retail10 | 1 |
| rep02 | retail10 | 4 |
| rep03 | retail10 | 3 |
| rep04 | retail10 | 4 |

Other terminal error:

| Repeat | Scenario | Task | Error |
| --- | --- | ---: | --- |
| rep02 | restaurant5 | 13 | `NoVisibleAgentReply` |

Recovered/transient API evidence:

| Repeat | Scenario | Task |
| --- | --- | ---: |
| rep01 | order2 | 28 |
| rep02 | order2 | 28 |

### Sanitized repeat5

Terminal API errors:

| Repeat | Scenario and task IDs |
| --- | --- |
| rep01 | restaurant5: 16, 17, 18, 20 |
| rep02 | order2: 1; restaurant5: 18, 20; retail6: 19 |
| rep03 | order2: 1, 2, 3, 5; retail6: 22 |
| rep04 | order2: 5, 7, 8; retail6: 22 |
| rep05 | order2: 1, 2, 3, 5; restaurant5: 20 |

Other terminal error:

| Repeat | Scenario | Task | Error |
| --- | --- | ---: | --- |
| rep04 | restaurant5 | 13 | `NoVisibleAgentReply` |

Recovered/transient API evidence:

| Repeat | Scenario and task IDs |
| --- | --- |
| rep01 | order2: 2 |
| rep02 | retail10: 15; retail6: 20 |
| rep03 | order2: 7; retail10: 22; retail6: 23 |
| rep04 | retail10: 21; retail6: 23 |
| rep05 | order2: 7; retail6: 22 |

## Official-Evaluation Intersection

Using the official final evaluator/GT context at commit
`2036ce572336cbf0dc0163f6c003f3973d1fa32f`:

| Experiment | Incident records | Joint failures among them |
| --- | ---: | ---: |
| Full repeat5 | 8 | 6 |
| Sanitized repeat5 | 33 | 24 |

For full repeat5, all five terminal API records failed joint evaluation; the
other terminal record passed, and one of the two transient records failed. For
sanitized repeat5, 21/22 terminal API records, the other terminal record, and
2/10 transient records failed joint evaluation. All incident records remain in
the stored results and evaluation denominator.

## Partial-Ledger Serialization on Terminal API Errors

The API cooldown is the trigger for a separate recording limitation. Tool calls
and correction decisions are accumulated locally while a service turn is in
progress. If a later API request exhausts retries before that turn returns, the
already executed calls remain visible in the log but the unreturned local
ledger is not appended to the final JSON record.

This produces six tool-ledger prefix mismatches:

| Experiment | Repeat | Scenario | Task | Log calls | JSON calls |
| --- | --- | --- | --- | ---: | ---: |
| Full repeat5 | rep01 | order2 | 27 | 22 | 10 |
| Full repeat5 | rep02 | retail10 | 4 | 35 | 2 |
| Full repeat5 | rep04 | retail10 | 4 | 4 | 3 |
| Sanitized repeat5 | rep03 | retail6 | 22 | 75 | 0 |
| Sanitized repeat5 | rep04 | retail6 | 22 | 78 | 0 |
| Sanitized repeat5 | rep05 | restaurant5 | 20 | 56 | 53 |

Seven records have the analogous correction-trace prefix condition: the six
above plus sanitized rep01 `restaurant5` task 16. The logs are the complete
execution evidence for these records; the JSON files preserve the partial
ledger and terminal error exactly as written by the runner. None of the six
tool-ledger mismatch records passed official joint evaluation.

## Retry and Resume Behavior

Individual API requests use bounded retries with backoff. With
`--continue_on_task_error`, an exhausted task is checkpointed as an error and
the run may continue. A result is considered completed only when it has no
`error`; on `--resume`, completed task IDs are skipped while interrupted or
errored tasks may be attempted again under this fixed rule.

The five full-repeat `retail10` logs and five full-repeat `restaurant5` logs
contain multiple starts. The endpoint remained in cooldown for an extended
period, so the processes were manually stopped and later relaunched with the
same configuration and existing checkpoint. This is one logical experiment
completed through checkpoint/resume, not one uninterrupted OS process.

Restarting after prolonged cooldown was the operator action. The resume rule
did not use GT, evaluation scores, or answer correctness to select records.
