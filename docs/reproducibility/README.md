# Final Evaluation Reproducibility

This directory documents the frozen final-task evaluations released with
EgoInteract. The release includes raw evidence and the code needed to regenerate
derived evaluation reports:

- `results/final_evaluation/`: original task result JSON files.
- `logs/final_evaluation/`: original execution logs.
- `evaluation/final_evaluation/`: compact official-GT-aligned reports.
- `experiments/gpt55_frame_service_runner/`: agent and launch code.
- `analysis_scripts/evaluate_official_gt_aligned.py`: alignment wrapper around
  the unmodified official evaluator.

The compact summaries and task-probability CSVs are committed. Generated
`aligned_results`, `single`, and `rep*` evaluation intermediates are omitted and
can be reproduced from the released results with the command below.

The four released groups are Full clean, Sanitized clean, Full repeat5, and
Sanitized repeat5. No failed-task diagnostic reruns are included.

## Frozen Evaluation Context

Evaluation uses the official repository state:

```text
repository: ego-link/egolink2026
commit: 2036ce572336cbf0dc0163f6c003f3973d1fa32f
tasks: 96 official final selected tasks
```

The complete official checkout is required because the evaluator imports
scenario databases and tool implementations at runtime. The wrapper rejects a
missing or different checkout instead of falling back to local evaluator/GT
files.

## Launch Commands

Configure the OpenAI-compatible model endpoint through `.env`, then run one of:

```bash
bash experiments/gpt55_frame_service_runner/launchers/run_full_clean.sh
bash experiments/gpt55_frame_service_runner/launchers/run_sanitized_clean.sh
bash experiments/gpt55_frame_service_runner/launchers/run_full_repeat5.sh
bash experiments/gpt55_frame_service_runner/launchers/run_sanitized_repeat5.sh
```

All three agent roles use GPT-5.5. Scene frame rates are retail6 1 fps,
retail10 0.5 fps, kitchen4 0.5 fps, restaurant5 1 fps, and order2 2 fps.

## Official Evaluation

Check out the official commit separately, then point the alignment wrapper to
that complete checkout. Example for the Full clean group:

```bash
python analysis_scripts/evaluate_official_gt_aligned.py \
  --official-root <official-egobench-checkout> \
  --run-id 20260708-rebuttal-clean-final-182955 \
  --prompt-variant full \
  --result-root results/final_evaluation/full_clean \
  --output-dir evaluation/final_evaluation/full_clean
```

Add `--repeat5` for a repeat group. The published summaries under
`evaluation/final_evaluation/` were generated from the original JSON files using
this procedure. Generated aligned/per-scene directories are reproducible
intermediates and are not stored in the repository.

The `Micro` column follows the official evaluator aggregation: each scene's
call-level micro accuracy is weighted by that scene's evaluated task count. The
machine-readable summary also records `global_call_micro_accuracy`, which pools
all correct and GT calls directly and is provided only as a secondary diagnostic.

## Provenance and Resume Semantics

The JSON and log files are preserved without content rewriting. Their original
run IDs therefore retain the word `rebuttal`; this is historical execution
metadata, not a separate implementation.

Raw evidence also retains environment-specific absolute paths and provider host
names emitted by the runner. These fields are non-semantic provenance; the
credential scan found no API keys or authorization tokens in the release set.

The following historical metadata caveats apply to the preserved raw files:

- Sanitized-clean log headers contain the legacy launcher label
  `variant=full_clean`; `prompt_variant=sanitized`, the output path, and the
  recorded service prompt version identify the actual sanitized configuration.
- Full-clean JSON files use an older record schema and do not contain a
  per-record `prompt_variant`; the fixed launcher configuration and logs provide
  that run-level provenance.
- A log footer line such as `Task N` numbers the sorted result-array entry; it
  is not guaranteed to equal the original benchmark `task_id`.
- The incident table's recovered/transient counts are mechanically derived from
  failure evidence retained in final JSON records. Raw clean-run logs also
  contain recovered request-level retries that left no final-record error.

Repeat runs may contain checkpoint continuations after prolonged provider
cooldown. Completed task IDs are skipped, while interrupted or errored tasks
may be attempted again under the same fixed rule. The rule does not inspect GT
or evaluation scores. All terminal failures remain in the released results and
evaluation denominator. See
`docs/reproducibility/API_INCIDENTS_AND_CHECKPOINT_RECOVERY.md`.

Log wall-clock timestamps use the execution host's Asia/Shanghai timezone.
Result timestamps record runner events and API durations. Git or filesystem
modification times are not used as experimental evidence.

`ARTIFACT_MANIFEST.json` describes each released experiment group and its
corresponding evidence files.
