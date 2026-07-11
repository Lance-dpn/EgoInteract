#!/usr/bin/env python3
"""Launch a frozen evaluation over the official final selected tasks."""

from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path


CURRENT_FILE = Path(__file__).resolve()
ROOT = CURRENT_FILE.parents[2]
DEFAULT_PYTHON = os.environ.get("PYTHON", sys.executable)

SCENE_ORDER = [
    ("retail", 6, "retail6-fps1", "1"),
    ("retail", 10, "retail10-fps0p5", "0.5"),
    ("kitchen", 4, "kitchen4-fps0p5", "0.5"),
    ("restaurant", 5, "restaurant5-fps1", "1"),
    ("order", 2, "order2-fps2", "2"),
]


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def selected_task_ids() -> tuple[dict[tuple[str, int], list[int]], Path]:
    official_script = Path(
        os.environ.get(
            "FINAL_EVAL_OFFICIAL_SCRIPT",
            str(ROOT / "analysis_scripts" / "evaluate_interaction_test.py"),
        )
    )
    script_path = official_script if official_script.exists() else ROOT / "analysis_scripts" / "evaluate_interaction_test.py"
    spec = importlib.util.spec_from_file_location("evaluate_interaction_test_selected", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load selected tasks from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT))
    spec.loader.exec_module(module)
    task_map = {
        (str(key[0]), int(key[1])): [int(task_id) for task_id in value]
        for key, value in module.SELECTED_SCENARIO_TASKS.items()
    }
    return task_map, script_path


def configure_model_env(env: dict[str, str]) -> dict[str, str]:
    values = load_env_file(ROOT / ".env")
    merged = dict(env)

    model = values.get("FINAL_EVAL_MODEL_NAME") or values.get("ABLATION_MODEL_NAME") or "gpt-5.5"
    api_key = (
        values.get("FINAL_EVAL_API_KEY")
        or values.get("ABLATION_API_KEY")
        or values.get("CORRECTION_API_KEY")
        or values.get("OPENAI_API_KEY")
        or values.get("SERVICE_API_KEY")
        or ""
    )
    base_url = (
        values.get("FINAL_EVAL_API_BASE_URL")
        or values.get("ABLATION_API_BASE_URL")
        or values.get("CORRECTION_API_BASE_URL")
        or values.get("OPENAI_BASE_URL")
        or values.get("SERVICE_API_BASE_URL")
        or ""
    )

    for key in ("SERVICE_MODEL_NAME", "USER_MODEL_NAME", "OPENAI_MODEL_NAME", "CORRECTION_MODEL_NAME"):
        merged[key] = model
    for key in ("SERVICE_API_KEY", "USER_API_KEY", "OPENAI_API_KEY", "CORRECTION_API_KEY"):
        merged[key] = api_key
    for key in (
        "SERVICE_API_BASE_URL",
        "USER_API_BASE_URL",
        "OPENAI_BASE_URL",
        "CORRECTION_API_BASE_URL",
    ):
        merged[key] = base_url

    return merged


def tee_subprocess(cmd: list[str], *, env: dict[str, str], log_file: Path) -> int:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as log:
        log.write(f"command={' '.join(cmd)}\n")
        log.flush()
        proc = subprocess.Popen(
            cmd,
            cwd=ROOT,
            env=env,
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
        return proc.wait()


def run_scene(args: argparse.Namespace) -> int:
    env = configure_model_env(os.environ)
    suffix = "clean" if args.prompt_variant == "full" else f"clean-{args.prompt_variant}"
    out_name = f"{args.run_id}-{suffix}-{args.label}"
    log_dir = ROOT / "experiments" / "gpt55_frame_service_runner" / "cache" / "run_logs" / args.run_id
    log_file = log_dir / f"{out_name}.log"

    header = [
        f"run_id={args.run_id}",
        f"variant=clean_{args.prompt_variant}",
        f"scenario={args.scenario}{args.scenario_number}",
        f"task_ids={args.task_ids}",
        f"task_count={len([part for part in args.task_ids.split(',') if part.strip()])}",
        f"frame_fps={args.frame_fps}",
        f"output_model_name={out_name}",
        f"service_model={env.get('SERVICE_MODEL_NAME', '[unset]')}",
        f"custom_base_url_configured={bool(env.get('SERVICE_API_BASE_URL'))}",
        f"prompt_variant={args.prompt_variant}",
        "scenario_prompt=enabled",
        "service_side_correction=enabled",
        "per_task_replacement=disabled",
        f"started_at={time.strftime('%Y-%m-%d %H:%M:%S %Z')}",
    ]
    log_dir.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as log:
        for line in header:
            print(line)
            log.write(line + "\n")
        log.flush()

    cmd = [
        args.python,
        "-u",
        "experiments/gpt55_frame_service_runner/run_frame_agent.py",
        "--scenario",
        args.scenario,
        "--scenario_number",
        str(args.scenario_number),
        "--task_ids",
        args.task_ids,
        "--output_model_name",
        out_name,
        "--multi_agent_user",
        "--summary_user",
        "--service_reasoning_effort",
        "low",
        "--resume",
        "--continue_on_task_error",
        "--frame_fps",
        args.frame_fps,
        "--frame_max_side",
        "1920",
        "--frame_rotation",
        "none",
        "--image_detail",
        "high",
        "--frame_attach_policy",
        "auto",
        "--enable_correction_agent",
        "--include_correction_trace",
        "--prompt_variant",
        args.prompt_variant,
    ]
    code = tee_subprocess(cmd, env=env, log_file=log_file)
    with log_file.open("a", encoding="utf-8") as log:
        finished = f"finished_at={time.strftime('%Y-%m-%d %H:%M:%S %Z')}"
        print(finished)
        log.write(finished + "\n")
        log.write(f"exit_code={code}\n")
    return code


def tmux_has_session(session: str) -> bool:
    return subprocess.run(["tmux", "has-session", "-t", session], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def start_tmux(args: argparse.Namespace) -> int:
    task_map, selected_source = selected_task_ids()
    run_id = args.run_id or f"{time.strftime('%Y%m%d')}-final-clean-{time.strftime('%H%M%S')}"
    session = args.session or f"final_clean_{run_id.split('-')[-1]}"
    log_dir = ROOT / "experiments" / "gpt55_frame_service_runner" / "cache" / "run_logs" / run_id
    log_dir.mkdir(parents=True, exist_ok=True)

    print(f"RUN_ID={run_id}")
    print(f"SESSION={session}")
    print(f"LOG_DIR={log_dir}")
    print(f"OFFICIAL_SELECTED_TASKS_SOURCE={selected_source}")
    print(f"OFFICIAL_SELECTED_TASKS_TOTAL={sum(len(value) for value in task_map.values())}")
    print(f"PROMPT_VARIANT={args.prompt_variant}")

    for idx, (scenario, number, label, fps) in enumerate(SCENE_ORDER):
        task_ids = ",".join(str(task_id) for task_id in task_map[(scenario, number)])
        window = f"{args.prompt_variant}-{label}"
        command = (
            f"cd '{ROOT}' && '{args.python}' -u "
            f"experiments/gpt55_frame_service_runner/run_official_final.py "
            f"--run-scene --run-id '{run_id}' --python '{args.python}' "
            f"--scenario '{scenario}' --scenario-number '{number}' "
            f"--label '{label}' --frame-fps '{fps}' --task-ids '{task_ids}' "
            f"--prompt-variant '{args.prompt_variant}'"
        )
        if idx == 0 and not tmux_has_session(session):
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
    parser.add_argument("--start-tmux", action="store_true")
    parser.add_argument("--run-scene", action="store_true")
    parser.add_argument("--scenario", default="")
    parser.add_argument("--scenario-number", type=int, default=0)
    parser.add_argument("--label", default="")
    parser.add_argument("--frame-fps", default="")
    parser.add_argument("--task-ids", default="")
    parser.add_argument("--prompt-variant", choices=["full", "sanitized"], default="full")
    args = parser.parse_args()

    if args.start_tmux:
        return start_tmux(args)
    if args.run_scene:
        missing = [
            name
            for name in ("run_id", "scenario", "scenario_number", "label", "frame_fps", "task_ids")
            if not getattr(args, name)
        ]
        if missing:
            raise SystemExit(f"Missing required --run-scene args: {', '.join(missing)}")
        return run_scene(args)
    raise SystemExit("Use --start-tmux or --run-scene.")


if __name__ == "__main__":
    raise SystemExit(main())
