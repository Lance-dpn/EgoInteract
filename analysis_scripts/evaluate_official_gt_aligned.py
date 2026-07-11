#!/usr/bin/env python3
"""Evaluate selected-task result folders with the official final GT.

The official evaluator filters selected tasks by original JSON index. Runner
outputs in this project usually contain only selected tasks, so this script
first aligns each selected-only result JSON back into the full task-id layout
and then calls the official evaluator without modifying it.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_COMMIT = "2036ce572336cbf0dc0163f6c003f3973d1fa32f"
OFFICIAL_EVALUATOR_SHA256 = "52f496ede605b8e3ca8e0192cc60db2149b218fb24e60f3b6901e9ca01742b4a"

SCENES = [
    ("retail6", "retail6-fps1", "retail6_easy.json"),
    ("retail10", "retail10-fps0p5", "retail10_easy.json"),
    ("kitchen4", "kitchen4-fps0p5", "kitchen4_easy.json"),
    ("restaurant5", "restaurant5-fps1", "restaurant5_easy.json"),
    ("order2", "order2-fps2", "order2_easy.json"),
]

FINAL_SELECTED_TASKS = {
    ("retail", 6): [1, 2, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23],
    ("retail", 10): [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 19, 20, 21, 22, 23],
    ("kitchen", 4): [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 13, 14, 15, 16, 17, 18, 19, 20],
    ("restaurant", 5): [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 20],
    ("order", 2): [1, 2, 3, 5, 7, 8, 11, 12, 13, 15, 16, 19, 20, 21, 22, 23, 24, 26, 27, 28],
}


def load_eval_module(path: Path):
    evaluator_root = path.resolve().parents[1]
    spec = importlib.util.spec_from_file_location("official_eval", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load official evaluator from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(evaluator_root))
    spec.loader.exec_module(module)
    return module


def normalized_selected_tasks(task_map: dict) -> dict[tuple[str, int], list[int]]:
    return {
        (str(key[0]), int(key[1])): [int(task_id) for task_id in value]
        for key, value in task_map.items()
    }


def load_and_validate_official_context(
    official_root: Path,
) -> tuple[object, Path, Path]:
    root = official_root.resolve()
    evaluator_path = root / "analysis_scripts" / "evaluate_interaction_test.py"
    gt_dir = root / "scenarios" / "test_GT"

    if not evaluator_path.is_file():
        raise ValueError(f"Official evaluator not found: {evaluator_path}")
    missing_gt = [scene for scene, _, _ in SCENES if not (gt_dir / f"{scene}.json").is_file()]
    if missing_gt:
        raise ValueError(f"Official GT files missing for scenes: {', '.join(missing_gt)}")

    try:
        commit = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(
            "--official-root must be inside a Git checkout of the frozen official repository"
        ) from exc
    if commit != OFFICIAL_COMMIT:
        raise ValueError(
            f"Official checkout commit mismatch: expected {OFFICIAL_COMMIT}, got {commit}"
        )

    evaluator_hash = hashlib.sha256(evaluator_path.read_bytes()).hexdigest()
    if evaluator_hash != OFFICIAL_EVALUATOR_SHA256:
        raise ValueError(
            "Official evaluator SHA256 mismatch: "
            f"expected {OFFICIAL_EVALUATOR_SHA256}, got {evaluator_hash}"
        )

    ev = load_eval_module(evaluator_path)
    selected_tasks = normalized_selected_tasks(ev.SELECTED_SCENARIO_TASKS)
    if selected_tasks != FINAL_SELECTED_TASKS:
        raise ValueError("Official selected-task list does not match the frozen final 96-task list")
    if sum(len(task_ids) for task_ids in selected_tasks.values()) != 96:
        raise ValueError("Official selected-task list must contain exactly 96 tasks")
    return ev, evaluator_path, gt_dir


def split_scene(scene: str) -> tuple[str, int]:
    match = re.fullmatch(r"([a-z]+)(\d+)", scene)
    if not match:
        raise ValueError(f"Invalid scene name: {scene}")
    return match.group(1), int(match.group(2))


def suffix(prompt_variant: str) -> str:
    return "clean" if prompt_variant == "full" else f"clean-{prompt_variant}"


def validate_selected_records(
    selected_records: object,
    expected_task_ids: list[int],
    *,
    scene: str,
) -> None:
    if not isinstance(selected_records, list):
        raise ValueError(f"{scene}: selected result JSON must contain a list")
    task_ids: list[int] = []
    for index, record in enumerate(selected_records):
        if not isinstance(record, dict) or "task_id" not in record:
            raise ValueError(f"{scene}: record {index} is missing a valid task_id")
        try:
            task_ids.append(int(record["task_id"]))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{scene}: record {index} has an invalid task_id") from exc

    duplicates = sorted(task_id for task_id, count in Counter(task_ids).items() if count > 1)
    missing = sorted(set(expected_task_ids) - set(task_ids))
    extra = sorted(set(task_ids) - set(expected_task_ids))
    if duplicates or missing or extra or len(task_ids) != len(expected_task_ids):
        raise ValueError(
            f"{scene}: selected task IDs must exactly match the official set; "
            f"duplicates={duplicates}, missing={missing}, extra={extra}"
        )


def align_records(
    gt_path: Path,
    selected_records: list[dict],
    expected_task_ids: list[int],
) -> list[dict]:
    gt_records = json.loads(gt_path.read_text(encoding="utf-8"))
    if not isinstance(gt_records, list):
        raise ValueError(f"Official GT must contain a list: {gt_path}")
    gt_task_ids = [
        int(record.get("task_id", idx + 1))
        for idx, record in enumerate(gt_records)
        if isinstance(record, dict)
    ]
    if len(gt_task_ids) != len(gt_records) or len(set(gt_task_ids)) != len(gt_task_ids):
        raise ValueError(f"Official GT has invalid or duplicate task IDs: {gt_path}")
    missing_from_gt = sorted(set(expected_task_ids) - set(gt_task_ids))
    if missing_from_gt:
        raise ValueError(f"Official GT is missing selected task IDs {missing_from_gt}: {gt_path}")

    validate_selected_records(selected_records, expected_task_ids, scene=gt_path.stem)
    by_id = {
        int(record["task_id"]): record
        for record in selected_records
    }
    aligned: list[dict] = []
    for idx, gt_record in enumerate(gt_records):
        task_id = int(gt_record.get("task_id", idx + 1))
        if task_id in by_id:
            record = dict(by_id[task_id])
            record["task_id"] = task_id
            aligned.append(record)
        else:
            aligned.append(
                {
                    "task_id": task_id,
                    "tool_calls": [],
                    "result": None,
                    "_placeholder_non_selected": True,
                }
            )
    return aligned


def result_dir(args: argparse.Namespace, rep: int | None, label: str) -> Path:
    if rep is None:
        name = f"{args.run_id}-{suffix(args.prompt_variant)}-{label}"
    else:
        name = f"{args.run_id}-{suffix(args.prompt_variant)}-rep{rep:02d}-{label}"
    return Path(args.result_root) / name


def evaluate_scene(
    *,
    ev,
    args: argparse.Namespace,
    out_dir: Path,
    rep: int | None,
    scene: str,
    label: str,
    result_file: str,
) -> dict:
    gt_path = Path(args.gt_dir) / f"{scene}.json"
    src_path = result_dir(args, rep, label) / result_file
    records = json.loads(src_path.read_text(encoding="utf-8"))
    prefix, number = split_scene(scene)
    allowed_task_ids = [int(task_id) for task_id in ev.SELECTED_SCENARIO_TASKS[(prefix, number)]]
    aligned = align_records(gt_path, records, allowed_task_ids)

    rep_label = f"rep{rep:02d}" if rep is not None else "single"
    aligned_dir = out_dir / "aligned_results" / rep_label
    eval_dir = out_dir / rep_label
    aligned_dir.mkdir(parents=True, exist_ok=True)
    eval_dir.mkdir(parents=True, exist_ok=True)
    aligned_path = aligned_dir / result_file
    aligned_path.write_text(json.dumps(aligned, ensure_ascii=False, indent=2), encoding="utf-8")

    result = ev.evaluate_interaction_success(
        str(gt_path),
        str(aligned_path),
        scenario=prefix,
        args=type("EvalArgs", (), {"scenario_number": number})(),
        silent=True,
        num_samples=0,
        allowed_task_ids=allowed_task_ids,
    )
    (eval_dir / f"{scene}_easy_eval.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def summarize_eval(result: dict) -> dict:
    details = result.get("detailed_results", [])
    micro = result.get("micro_tool_stats", {})
    return {
        "tasks": result.get("valid_scenarios", 0),
        "tool_success": result.get("tool_based", {}).get("success_count", 0),
        "result_success": result.get("result_based", {}).get("success_count", 0),
        "joint_success": result.get("joint_success", {}).get("success_count", 0),
        "correct_calls": micro.get("total_correct_calls", 0),
        "gt_calls": micro.get("total_ground_truth_calls", 0),
        "micro_accuracy": micro.get("micro_accuracy", 0.0),
        "failed_task_ids": [
            int(detail["task_id"]) for detail in details if not detail.get("joint_success")
        ],
    }


def pct(ok: int, total: int) -> str:
    return f"{ok}/{total} ({ok / total * 100:.2f}%)" if total else "0/0"


def aggregate_micro_metrics(scenes: dict[str, dict]) -> dict[str, float]:
    trials = sum(int(value["trials"]) for value in scenes.values())
    correct_calls = sum(int(value["correct_calls"]) for value in scenes.values())
    gt_calls = sum(int(value["gt_calls"]) for value in scenes.values())
    official_weighted = (
        sum(float(value["micro_accuracy"]) * int(value["trials"]) for value in scenes.values())
        / trials
        if trials
        else 0.0
    )
    return {
        "official_weighted_micro_accuracy": official_weighted,
        "global_call_micro_accuracy": correct_calls / gt_calls if gt_calls else 0.0,
    }


def stability_bucket(stats: dict[str, dict[int, dict[str, object]]]) -> dict[str, dict[str, int]]:
    buckets: dict[str, dict[str, int]] = {}
    for scene, scene_stats in stats.items():
        counts = {str(i): 0 for i in range(6)}
        for stat in scene_stats.values():
            counts[str(int(stat["joint"]))] += 1
        total = sum(counts.values())
        buckets[scene] = {
            "tasks": total,
            "5_of_5": counts["5"],
            "at_least_4": counts["5"] + counts["4"],
            "at_least_3": counts["5"] + counts["4"] + counts["3"],
            "at_least_2": counts["5"] + counts["4"] + counts["3"] + counts["2"],
            "at_least_1": total - counts["0"],
            "0_of_5": counts["0"],
        }
    total_counts = {str(i): 0 for i in range(6)}
    for scene_stats in stats.values():
        for stat in scene_stats.values():
            total_counts[str(int(stat["joint"]))] += 1
    total = sum(total_counts.values())
    buckets["overall"] = {
        "tasks": total,
        "5_of_5": total_counts["5"],
        "at_least_4": total_counts["5"] + total_counts["4"],
        "at_least_3": total_counts["5"] + total_counts["4"] + total_counts["3"],
        "at_least_2": total_counts["5"] + total_counts["4"] + total_counts["3"] + total_counts["2"],
        "at_least_1": total - total_counts["0"],
        "0_of_5": total_counts["0"],
    }
    return buckets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--prompt-variant", choices=["full", "sanitized"], required=True)
    parser.add_argument("--result-root", default=str(ROOT / "results"))
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--output-label", default="")
    parser.add_argument("--source-label", default="")
    parser.add_argument(
        "--official-root",
        required=True,
        help=f"EgoBench checkout at frozen official commit {OFFICIAL_COMMIT}.",
    )
    parser.add_argument("--gt-label", default="")
    parser.add_argument("--repeat5", action="store_true")
    args = parser.parse_args()

    ev, selected_source, gt_dir = load_and_validate_official_context(Path(args.official_root))
    args.selected_source = str(selected_source)
    args.gt_dir = str(gt_dir)
    out_dir = Path(args.output_dir) if args.output_dir else (
        ROOT
        / "evaluation"
        / "final_evaluation"
        / f"{args.run_id}_{args.prompt_variant}_{'repeat5' if args.repeat5 else 'single'}_officialgt_aligned_{time.strftime('%Y%m%d-%H%M%S')}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    reps: list[int | None] = list(range(1, 6)) if args.repeat5 else [None]
    summary: dict = {
        "run_id": args.run_id,
        "prompt_variant": args.prompt_variant,
        "repeat5": args.repeat5,
        "selected_source": args.source_label or args.selected_source,
        "selected_task_source": "official-evaluator-verified-against-frozen-final",
        "selected_task_total": sum(len(value) for value in ev.SELECTED_SCENARIO_TASKS.values()),
        "gt_dir": args.gt_label or args.gt_dir,
        "result_root": args.result_root,
        "output_dir": args.output_label or str(out_dir),
        "reps": {},
        "scenes": {},
    }

    task_probability: dict[str, dict[int, dict[str, object]]] = {}
    for scene, _, _ in SCENES:
        prefix, number = split_scene(scene)
        task_probability[scene] = {
            int(task_id): {"runs": 0, "joint": 0, "tool": 0, "result": 0, "failed_reps": []}
            for task_id in ev.SELECTED_SCENARIO_TASKS[(prefix, number)]
        }

    for rep in reps:
        rep_key = "single" if rep is None else f"rep{rep:02d}"
        summary["reps"][rep_key] = {}
        for scene, label, result_file in SCENES:
            result = evaluate_scene(
                ev=ev,
                args=args,
                out_dir=out_dir,
                rep=rep,
                scene=scene,
                label=label,
                result_file=result_file,
            )
            scene_summary = summarize_eval(result)
            summary["reps"][rep_key][scene] = scene_summary
            for detail in result.get("detailed_results", []):
                task_id = int(detail["task_id"])
                stat = task_probability[scene][task_id]
                stat["runs"] = int(stat["runs"]) + 1
                if detail.get("joint_success"):
                    stat["joint"] = int(stat["joint"]) + 1
                else:
                    stat["failed_reps"].append(rep_key)
                if detail.get("tool_based", {}).get("success"):
                    stat["tool"] = int(stat["tool"]) + 1
                if detail.get("result_based", {}).get("success"):
                    stat["result"] = int(stat["result"]) + 1

    for scene, _, _ in SCENES:
        vals = [summary["reps"][key][scene] for key in summary["reps"]]
        tasks = sum(value["tasks"] for value in vals)
        correct = sum(value["correct_calls"] for value in vals)
        gt_calls = sum(value["gt_calls"] for value in vals)
        summary["scenes"][scene] = {
            "trials": tasks,
            "tool_success": sum(value["tool_success"] for value in vals),
            "result_success": sum(value["result_success"] for value in vals),
            "joint_success": sum(value["joint_success"] for value in vals),
            "correct_calls": correct,
            "gt_calls": gt_calls,
            "micro_accuracy": correct / gt_calls if gt_calls else 0.0,
        }

    trials = sum(value["trials"] for value in summary["scenes"].values())
    correct = sum(value["correct_calls"] for value in summary["scenes"].values())
    gt_calls = sum(value["gt_calls"] for value in summary["scenes"].values())
    micro_metrics = aggregate_micro_metrics(summary["scenes"])
    summary["overall"] = {
        "trials": trials,
        "tool_success": sum(value["tool_success"] for value in summary["scenes"].values()),
        "result_success": sum(value["result_success"] for value in summary["scenes"].values()),
        "joint_success": sum(value["joint_success"] for value in summary["scenes"].values()),
        "correct_calls": correct,
        "gt_calls": gt_calls,
        **micro_metrics,
    }
    if args.repeat5:
        summary["task_stability"] = stability_bucket(task_probability)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Official-GT Aligned Evaluation",
        "",
        f"- run_id: `{args.run_id}`",
        f"- prompt_variant: `{args.prompt_variant}`",
        f"- repeat5: `{args.repeat5}`",
        f"- selected source: `{summary['selected_source']}`",
        f"- selected task source: `{summary['selected_task_source']}`",
        f"- selected task total: `{sum(len(value) for value in ev.SELECTED_SCENARIO_TASKS.values())}`",
        f"- output dir: `{summary['output_dir']}`",
    ]
    overall = summary["overall"]
    if args.repeat5:
        lines.extend(
            [
                "",
                "## Task-Level Stability",
                "",
                "The repeat5 experiment describes task-level run-to-run variability. "
                "The table below counts tasks by how often their joint result is correct across five logical repeats.",
                "",
                "| Scope | Tasks | 5/5 | >=4/5 | >=3/5 | >=2/5 | >=1/5 | 0/5 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        stability = summary["task_stability"]
        order = ["overall", "retail6", "retail10", "kitchen4", "restaurant5", "order2"]
        for key in order:
            value = stability[key]
            label = "overall" if key == "overall" else key
            lines.append(
                f"| {label} | {value['tasks']} | {value['5_of_5']} | {value['at_least_4']} | "
                f"{value['at_least_3']} | {value['at_least_2']} | {value['at_least_1']} | "
                f"{value['0_of_5']} |"
            )
    else:
        lines.extend(
            [
                "",
                "## Overall",
                "| Trials | Tool | Result | Joint | Micro |",
                "|---:|---:|---:|---:|---:|",
                (
                    f"| {overall['trials']} | {pct(overall['tool_success'], overall['trials'])} | "
                    f"{pct(overall['result_success'], overall['trials'])} | "
                    f"{pct(overall['joint_success'], overall['trials'])} | "
                    f"{overall['official_weighted_micro_accuracy'] * 100:.2f}% |"
                ),
                "",
                "## Per Scene",
                "| Scene | Trials | Tool | Result | Joint | Micro |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for scene in [scene for scene, _, _ in SCENES]:
            value = summary["scenes"][scene]
            lines.append(
                f"| {scene} | {value['trials']} | {pct(value['tool_success'], value['trials'])} | "
                f"{pct(value['result_success'], value['trials'])} | "
                f"{pct(value['joint_success'], value['trials'])} | "
                f"{value['correct_calls']}/{value['gt_calls']} ({value['micro_accuracy'] * 100:.2f}%) |"
            )

    if args.repeat5:
        lines.extend(["", "## Per Task Joint Accuracy"])
        for scene in [scene for scene, _, _ in SCENES]:
            lines.extend(["", f"### {scene}", "| task_id | joint | tool | result | failed reps |", "|---:|---:|---:|---:|---|"])
            for task_id, stat in task_probability[scene].items():
                runs = int(stat["runs"])
                failed = ", ".join(stat["failed_reps"]) or "-"
                lines.append(
                    f"| {task_id} | {stat['joint']}/{runs} | {stat['tool']}/{runs} | "
                    f"{stat['result']}/{runs} | {failed} |"
                )

        csv_lines = ["scene,task_id,joint_successes,tool_successes,result_successes,runs,failed_reps"]
        for scene, stats in task_probability.items():
            for task_id, stat in stats.items():
                csv_lines.append(
                    f"{scene},{task_id},{stat['joint']},{stat['tool']},{stat['result']},"
                    f"{stat['runs']},{' '.join(stat['failed_reps'])}"
                )
        (out_dir / "task_probability.csv").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
