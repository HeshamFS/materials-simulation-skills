#!/usr/bin/env python3
"""Aggregate results from completed simulation campaign jobs.

This script collects results from multiple simulation runs and provides
summary statistics, identifies best/worst runs, and exports combined data.

By default the aggregator MINIMIZES: best_run is the run with the lowest metric
value (and summary.minimize is True). Pass --maximize when higher is better
(e.g. yield, accuracy, throughput) to select the highest value instead.

Usage:
    # minimize (default): best = lowest final_energy
    python result_aggregator.py --campaign-dir ./sweep --metric final_energy
    # maximize: best = highest yield
    python result_aggregator.py --campaign-dir ./sweep --metric yield --maximize

Output (JSON):
    {
        "summary": {"total_jobs": 15, "completed": 12, "failed": 3,
                    "metric": "final_energy", "minimize": true},
        "statistics": {"min": 0.1, "max": 0.9, "mean": 0.45, "std": 0.2, "median": 0.4},
        "best_run": {"job_id": "job_0005", "value": 0.1, "params": {...}},
        "failed_runs": ["job_0003", "job_0008", "job_0012"]
    }
"""

import argparse
import csv
import json
import math
import statistics as _statistics
import os
import re
import sys
from typing import Any, Dict, List, Optional

# Security limits
MAX_RESULT_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_JSON_DEPTH = 10
METRIC_NAME_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_.]*$")


def load_campaign(config_dir: str) -> Dict[str, Any]:
    """Load campaign state from config directory."""
    campaign_path = os.path.join(config_dir, "campaign.json")
    if not os.path.exists(campaign_path):
        raise ValueError(f"Campaign not found: {campaign_path}")
    with open(campaign_path, "r", encoding="utf-8") as f:
        campaign = json.load(f)
    if not isinstance(campaign, dict) or not isinstance(campaign.get("jobs"), list):
        raise ValueError(f"Campaign file must be an object with a 'jobs' list: {campaign_path}")
    return campaign


def load_config(config_path: str) -> Dict[str, Any]:
    """Load a configuration file."""
    if not os.path.exists(config_path):
        return {}
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    return config if isinstance(config, dict) else {}


def derived_result_name(config_file: str) -> Optional[str]:
    """Result name that mirrors a config name: config_0001.json -> result_0001.json.

    Returns None when the config does not follow that convention. Otherwise the
    config file itself would be taken for the job's result.
    """
    head, tail = os.path.split(config_file)
    renamed = tail.replace("config_", "result_")
    return os.path.join(head, renamed) if renamed != tail else None


def find_result_file(job: Dict[str, Any], config_dir: str) -> Optional[str]:
    """Find the result file for a job.

    Args:
        job: Job dictionary
        config_dir: Campaign directory

    Returns:
        Path to result file if found, None otherwise
    """
    job_id = job["job_id"]
    config_file = job["config_file"]

    # Try common result file patterns
    patterns = [
        # The file job_tracker.py accepted for this job comes first.
        job.get("output_file") or "",
        f"result_{job_id}.json",
        f"{job_id}_result.json",
        derived_result_name(config_file),
        f"output_{job_id}.json",
    ]

    for pattern in patterns:
        if pattern:
            result_path = os.path.join(config_dir, pattern)
            if os.path.exists(result_path):
                return result_path

    return None


def _validate_json_depth(obj: Any, max_depth: int = MAX_JSON_DEPTH, _current: int = 0) -> bool:
    """Check that a parsed JSON object does not exceed maximum nesting depth."""
    if _current > max_depth:
        return False
    if isinstance(obj, dict):
        return all(_validate_json_depth(v, max_depth, _current + 1) for v in obj.values())
    if isinstance(obj, list):
        return all(_validate_json_depth(v, max_depth, _current + 1) for v in obj)
    return True


def _sanitize_value(value: Any) -> Any:
    """Sanitize a value loaded from an external result file.

    Strings are truncated and stripped of control characters to prevent
    prompt-injection payloads from propagating into agent context.
    """
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, str):
        # Truncate long strings and strip control characters
        clean = value[:500]
        clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", clean)
        return clean
    if isinstance(value, list):
        return [_sanitize_value(v) for v in value[:1000]]
    if isinstance(value, dict):
        return {str(k)[:200]: _sanitize_value(v) for k, v in list(value.items())[:500]}
    return None


def load_result(result_path: str) -> Dict[str, Any]:
    """Load a result file with size and structure validation."""
    file_size = os.path.getsize(result_path)
    if file_size > MAX_RESULT_FILE_SIZE:
        raise ValueError(
            f"Result file exceeds size limit ({file_size} > {MAX_RESULT_FILE_SIZE}): {result_path}"
        )
    with open(result_path, "r") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Result file root must be a JSON object: {result_path}")
    if not _validate_json_depth(data):
        raise ValueError(f"Result file exceeds maximum nesting depth: {result_path}")
    return _sanitize_value(data)


def _validate_metric_name(metric: str) -> None:
    """Validate that a metric name contains only safe characters."""
    if not METRIC_NAME_PATTERN.match(metric):
        raise ValueError(
            f"Invalid metric name '{metric}'. "
            "Must match [a-zA-Z_][a-zA-Z0-9_.]*"
        )


def extract_metric(result: Dict[str, Any], metric: str) -> Optional[float]:
    """Extract a metric value from a result dictionary.

    Supports nested keys like "results.objective" via dot notation.

    Args:
        result: Result dictionary
        metric: Metric name (supports dot notation for nested keys)

    Returns:
        Metric value if found, None otherwise

    Raises:
        ValueError: If metric name contains invalid characters
    """
    _validate_metric_name(metric)

    keys = metric.split(".")
    if len(keys) > MAX_JSON_DEPTH:
        return None

    value = result

    for key in keys:
        if isinstance(value, dict) and key in value:
            value = value[key]
        else:
            return None

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        result_float = float(value)
        if math.isfinite(result_float):
            return result_float
    return None


def _sample_std(values: List[float]) -> float:
    """Sample standard deviation that survives extreme magnitudes.

    On Python 3.10, ``statistics.stdev`` converts the variance to a float
    before taking the square root, so inputs near 1e300 raise OverflowError
    and inputs near 1e-300 underflow to 0.0. When that happens, recompute on
    values normalised by the largest magnitude and scale the result back.
    Ordinary inputs keep the standard-library result unchanged.
    """
    try:
        std_val = _statistics.stdev(values)
    except OverflowError:
        std_val = None
    if std_val is not None and (std_val > 0.0 or min(values) == max(values)):
        return std_val
    scale = max(abs(v) for v in values)
    return scale * _statistics.stdev([v / scale for v in values])


def compute_statistics(values: List[float]) -> Dict[str, Optional[float]]:
    """Compute basic statistics for a list of values.

    Args:
        values: List of numeric values

    Returns:
        Dictionary with min, max, mean, std, median
    """
    if not values:
        return {"min": None, "max": None, "mean": None, "std": None, "median": None}

    n = len(values)
    mean_val = _statistics.mean(values)
    sorted_vals = sorted(values)

    if n % 2 == 0:
        median_val = _statistics.mean(sorted_vals[n // 2 - 1:n // 2 + 1])
    else:
        median_val = sorted_vals[n // 2]

    if n > 1:
        std_val = _sample_std(values)
    else:
        std_val = 0.0

    return {
        "min": min(values),
        "max": max(values),
        "mean": mean_val,
        "std": std_val,
        "median": median_val,
    }


def aggregate_results(
    config_dir: str,
    metric: str,
    minimize: bool = True,
) -> Dict[str, Any]:
    """Aggregate results from all completed jobs.

    Args:
        config_dir: Campaign directory
        metric: Metric name to extract and analyze
        minimize: If True, best = lowest value; if False, best = highest

    Returns:
        Dictionary with summary, statistics, best_run, failed_runs
    """
    _validate_metric_name(metric)
    campaign = load_campaign(config_dir)

    results_data = []
    failed_runs = []
    missing_metric_runs = []
    completed_count = 0

    for job in campaign["jobs"]:
        job_id = job["job_id"]

        if job["status"] == "failed":
            failed_runs.append(job_id)
            continue

        result_path = find_result_file(job, config_dir)
        if result_path is None:
            continue

        try:
            result = load_result(result_path)
            value = extract_metric(result, metric)

            if value is not None:
                config = load_config(job["config_path"])
                results_data.append({
                    "job_id": job_id,
                    "value": value,
                    "config_file": job["config_file"],
                    "params": config,
                })
                completed_count += 1
            else:
                # The run produced a result, but not this metric (absent, not a
                # number, or NaN/Inf). Say so instead of dropping the job.
                missing_metric_runs.append(job_id)
        except (OSError, ValueError):
            # Unreadable, corrupt, oversized or non-object result file
            failed_runs.append(job_id)

    # Compute statistics
    values = [r["value"] for r in results_data]
    statistics = compute_statistics(values)

    # Find best run
    best_run = None
    if results_data:
        if minimize:
            best_run = min(results_data, key=lambda x: x["value"])
        else:
            best_run = max(results_data, key=lambda x: x["value"])

    # Find worst run
    worst_run = None
    if results_data:
        if minimize:
            worst_run = max(results_data, key=lambda x: x["value"])
        else:
            worst_run = min(results_data, key=lambda x: x["value"])

    return {
        "summary": {
            "total_jobs": len(campaign["jobs"]),
            "completed": completed_count,
            "failed": len(failed_runs),
            "missing_metric": len(missing_metric_runs),
            "metric": metric,
            "minimize": minimize,
        },
        "statistics": statistics,
        "best_run": best_run,
        "worst_run": worst_run,
        "failed_runs": failed_runs,
        "missing_metric_runs": missing_metric_runs,
        "all_results": results_data,
    }


def flatten_params(params: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    """Flatten nested parameters to dot notation, one table column per value."""
    flat: Dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, dict) and value:
            flat.update(flatten_params(value, f"{prefix}{key}."))
        elif isinstance(value, (dict, list)):
            flat[f"{prefix}{key}"] = json.dumps(value)
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def export_table(results: Dict[str, Any], output_path: str) -> None:
    """Export results to a CSV-like table.

    Args:
        results: Aggregation results
        output_path: Path to write table
    """
    all_results = results.get("all_results", [])
    if not all_results:
        return

    # Get all parameter keys
    rows = [(r["job_id"], r["value"], flatten_params(r.get("params", {}))) for r in all_results]
    param_keys = sorted({key for _, _, params in rows for key in params})

    # The csv module quotes values that contain commas, quotes or newlines
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["job_id", "value"] + param_keys)
        for job_id, value, params in rows:
            writer.writerow([job_id, value] + [params.get(key, "") for key in param_keys])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aggregate results from simulation campaign.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--campaign-dir",
        required=True,
        help="Directory containing campaign files",
    )
    parser.add_argument(
        "--metric",
        required=True,
        help="Metric to extract (supports dot notation, e.g., 'results.energy')",
    )
    parser.add_argument(
        "--maximize",
        action="store_true",
        help="Maximize metric instead of minimize",
    )
    parser.add_argument(
        "--export-csv",
        default=None,
        help="Export results to CSV file",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        results = aggregate_results(
            config_dir=args.campaign_dir,
            metric=args.metric,
            minimize=not args.maximize,
        )

        if args.export_csv:
            export_table(results, args.export_csv)
            if not results["all_results"]:
                print("Warning: no results with this metric; CSV not written", file=sys.stderr)

        if args.json:
            # Simplified output (exclude all_results for brevity)
            output = {
                "summary": results["summary"],
                "statistics": {
                    k: v
                    for k, v in results["statistics"].items()
                },
                "best_run": results["best_run"],
                "failed_runs": results["failed_runs"],
                "missing_metric_runs": results["missing_metric_runs"],
            }
            print(json.dumps(output, indent=2))
        else:
            print(f"Metric: {args.metric}")
            print(f"Completed: {results['summary']['completed']} / {results['summary']['total_jobs']}")
            print(f"Failed: {results['summary']['failed']}")
            if results["missing_metric_runs"]:
                print(f"Result without this metric: {', '.join(results['missing_metric_runs'])}")
            print()
            stats = results["statistics"]
            if stats["mean"] is not None:
                print("Statistics:")
                print(f"  Min: {stats['min']:.6g}")
                print(f"  Max: {stats['max']:.6g}")
                print(f"  Mean: {stats['mean']:.6g}")
                print(f"  Std: {stats['std']:.6g}")
                print(f"  Median: {stats['median']:.6g}")
            if results["best_run"]:
                print()
                print(f"Best run: {results['best_run']['job_id']} = {results['best_run']['value']:.6g}")

    except (OSError, ValueError) as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
