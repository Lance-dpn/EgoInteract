#!/usr/bin/env python3
"""Launch five clean repeats over the official final selected tasks.

This launcher is intentionally narrow for reproducibility evidence:
- one prompt variant for the whole run, either ``full`` or ``sanitized``;
- five tmux windows, one per repeat;
- each repeat runs all five final scenarios in the same order;
- task coverage is always the official final selected-task set.

If interrupted, launching again with the same ``--run-id`` resumes by skipping task
IDs already present in the corresponding result JSON files.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PYTHON = os.environ.get("PYTHON", sys.executable)
DEFAULT_SELECTED_SOURCE = (
    ROOT / "analysis_scripts" / "evaluate_interaction_test.py"
)

SCENE_ORDER = [
    ("retail", 6, "retail6-fps1", "1", "retail6_easy.json"),
    ("retail", 10, "retail10-fps0p5", "0.5", "retail10_easy.json"),
    ("kitchen", 4, "kitchen4-fps0p5", "0.5", "kitchen4_easy.json"),
    ("restaurant", 5, "restaurant5-fps1", "1", "restaurant5_easy.json"),
    ("order", 2, "order2-fps2", "2", "order2_easy.json"),
]


def selected_task_ids(source: Path) -> dict[tuple[str, int], list[int]]:
    spec = importlib.util.spec_from_file_location("official_selected_tasks", source)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load selected tasks from {source}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT))
    spec.loader.exec_module(module)
    return {
        (str(key[0]), int(key[1])): [int(task_id) for task_id in value]
        for key, value in module.SELECTED_SCENARIO_TASKS.items()
    }


def output_suffix(prompt_variant: str) -> str:
    return "clean" if prompt_variant == "full" else f"clean-{prompt_variant}"


def completed_task_ids(
    run_id: str, prompt_variant: str, rep: str, label: str, result_file: str
) -> set[int]:
    result_dir = ROOT / "results" / f"{run_id}-{output_suffix(prompt_variant)}-{rep}-{label}"
    path = result_dir / result_file
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    ids: set[int] = set()
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or item.get("error"):
            continue
        try:
            ids.add(int(item["task_id"]))
        except (KeyError, TypeError, ValueError):
            pass
    return ids


def tmux_has_session(session: str) -> bool:
    return (
        subprocess.run(
            ["tmux", "has-session", "-t", session],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


def tee_subprocess(cmd: list[str], log_file: Path) -> int:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as log:
        log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S %Z')}] command={' '.join(cmd)}\n")
        log.flush()
        proc = subprocess.Popen(
            cmd,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        code = proc.wait()
        log.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S %Z')}] exit_code={code}\n")
        log.flush()
        return code


def run_rep(args: argparse.Namespace) -> int:
    task_map = selected_task_ids(Path(args.selected_source))
    rep = f"rep{args.rep:02d}"
    log_dir = ROOT / "experiments" / "gpt55_frame_service_runner" / "cache" / "run_logs" / args.run_id
    master_log = log_dir / f"{args.run_id}-{rep}.master.log"
    log_dir.mkdir(parents=True, exist_ok=True)

    with master_log.open("a", encoding="utf-8") as log:
        log.write(f"run_id={args.run_id}\n")
        log.write(f"rep={rep}\n")
        log.write(f"prompt_variant={args.prompt_variant}\n")
        log.write("mode=repeat5_clean_final_selected_tasks\n")
        log.write(f"selected_source={args.selected_source}\n")
        log.write(f"scene_order={[label for _, _, label, _, _ in SCENE_ORDER]}\n")
        log.write(f"started_at={time.strftime('%Y-%m-%d %H:%M:%S %Z')}\n")

    for scenario, number, label, fps, result_file in SCENE_ORDER:
        selected = task_map[(scenario, number)]
        done = completed_task_ids(args.run_id, args.prompt_variant, rep, label, result_file)
        remaining = [task_id for task_id in selected if task_id not in done]
        if not remaining:
            with master_log.open("a", encoding="utf-8") as log:
                log.write(f"skip_completed_scene={label}; completed={sorted(done)}\n")
            continue

        cmd = [
            args.python,
            "-u",
            "experiments/gpt55_frame_service_runner/run_official_final.py",
            "--run-scene",
            "--run-id",
            args.run_id,
            "--python",
            args.python,
            "--scenario",
            scenario,
            "--scenario-number",
            str(number),
            "--label",
            f"{rep}-{label}",
            "--frame-fps",
            fps,
            "--task-ids",
            ",".join(str(task_id) for task_id in remaining),
            "--prompt-variant",
            args.prompt_variant,
        ]
        code = tee_subprocess(cmd, master_log)
        if code != 0:
            with master_log.open("a", encoding="utf-8") as log:
                log.write(f"aborted_at_scene={scenario}{number}\n")
            return code

    with master_log.open("a", encoding="utf-8") as log:
        log.write(f"finished_at={time.strftime('%Y-%m-%d %H:%M:%S %Z')}\n")
    return 0


def start_tmux(args: argparse.Namespace) -> int:
    run_id = args.run_id or (
        f"{time.strftime('%Y%m%d')}-final-{args.prompt_variant}-repeat5-{time.strftime('%H%M%S')}"
    )
    session = args.session or f"final_{args.prompt_variant}_repeat5_{time.strftime('%H%M%S')}"
    log_dir = ROOT / "experiments" / "gpt55_frame_service_runner" / "cache" / "run_logs" / run_id
    log_dir.mkdir(parents=True, exist_ok=True)

    print(f"RUN_ID={run_id}")
    print(f"SESSION={session}")
    print(f"LOG_DIR={log_dir}")
    print(f"PROMPT_VARIANT={args.prompt_variant}")
    print(f"REPEATS={args.repeats}")
    print(f"SELECTED_SOURCE={args.selected_source}")
    print("LAYOUT=5 tmux windows; each window runs all five final scenarios")

    for rep in range(1, args.repeats + 1):
        window = f"rep{rep:02d}"
        command = (
            f"cd '{ROOT}' && '{args.python}' -u experiments/gpt55_frame_service_runner/run_repeat5.py "
            f"--run-rep --run-id '{run_id}' --python '{args.python}' "
            f"--prompt-variant '{args.prompt_variant}' "
            f"--selected-source '{args.selected_source}' --rep {rep}"
        )
        if rep == 1 and not tmux_has_session(session):
            subprocess.check_call(["tmux", "new-session", "-d", "-s", session, "-n", window, command])
        else:
            subprocess.check_call(["tmux", "new-window", "-t", f"{session}:", "-n", window, command])

    subprocess.check_call(["tmux", "list-windows", "-t", session])
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=DEFAULT_PYTHON)
    parser.add_argument("--run-id", default="")
    parser.add_argument("--session", default="")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--prompt-variant", choices=["full", "sanitized"], required=True)
    parser.add_argument("--selected-source", default=str(DEFAULT_SELECTED_SOURCE))
    parser.add_argument("--start-tmux", action="store_true")
    parser.add_argument("--run-rep", action="store_true")
    parser.add_argument("--rep", type=int, default=0)
    args = parser.parse_args()

    if args.start_tmux:
        return start_tmux(args)
    if args.run_rep:
        if args.rep < 1:
            raise SystemExit("--rep must be >= 1")
        if not args.run_id:
            raise SystemExit("--run-id is required for --run-rep")
        return run_rep(args)
    raise SystemExit("Use --start-tmux or --run-rep.")


if __name__ == "__main__":
    raise SystemExit(main())
