#!/usr/bin/env python3
"""
Comparison Tool - Compare simulation results with reference data.

Computes error metrics between simulation output and reference/experimental data.
Supports various error norms (L1, L2, Linf, RMSE, MAE) and handles interpolation.

Usage:
    python comparison_tool.py --simulation result.json --reference expected.json --metric l2_error --json
    python comparison_tool.py --simulation result.json --reference experiment.csv --metric rmse --json
"""

import argparse
import csv
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

# Security limits
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500 MB


def _validate_file_size(filepath: str) -> None:
    size = os.path.getsize(filepath)
    if size > MAX_FILE_SIZE:
        raise ValueError(f"File exceeds size limit ({size} > {MAX_FILE_SIZE}): {filepath}")


def load_json_file(filepath: str) -> Dict[str, Any]:
    """Load JSON file with size validation."""
    _validate_file_size(filepath)
    with open(filepath, "r") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {filepath}")
    return data


def load_csv_file(filepath: str) -> Dict[str, List[Any]]:
    """Load CSV file with size validation."""
    _validate_file_size(filepath)
    with open(filepath, "r", newline="") as f:
        rows = csv.reader(f, skipinitialspace=True)
        header = [col.strip() for col in next(rows, [])]
        data = {col: [] for col in header}
        for row in rows:
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            if any(cell.strip() for cell in row[len(header):]):
                raise ValueError(
                    f"{filepath}: line {rows.line_num} has {len(row)} cells "
                    f"but the header has {len(header)}"
                )
            for i, col in enumerate(header):
                if i >= len(row):
                    # Keep the row index even when the last field is omitted.
                    data[col].append(None)
                    continue
                try:
                    data[col].append(float(row[i]))
                except ValueError:
                    data[col].append(row[i])
    return data


def load_data(filepath: str) -> Dict[str, Any]:
    """Load data based on file extension."""
    if filepath.endswith(".json"):
        return load_json_file(filepath)
    elif filepath.endswith(".csv"):
        return load_csv_file(filepath)
    else:
        raise ValueError(f"Unsupported file format: {filepath}")


COORDINATE_KEYS = ("x", "coordinates", "distance", "time", "t")


def lookup_field(data: Dict[str, Any], field: str) -> Optional[Any]:
    """Find a named field at the top level or in the nested "fields" layout."""
    if field in data:
        value = data[field]
    elif isinstance(data.get("fields"), dict) and field in data["fields"]:
        value = data["fields"][field]
    else:
        return None
    if isinstance(value, dict) and "values" in value:
        return value["values"]
    return value


def available_fields(data: Dict[str, Any]) -> List[str]:
    """Names that --field could select."""
    names = [k for k, v in data.items() if isinstance(v, list)]
    if isinstance(data.get("fields"), dict):
        names.extend(data["fields"])
    return sorted(names)


def extract_values(
    data: Dict[str, Any],
    field: Optional[str] = None
) -> Tuple[List[float], Optional[List[float]]]:
    """Extract values and optional coordinates from data."""
    values = None
    coords = None

    # Try to find values
    if field and lookup_field(data, field) is not None:
        values = lookup_field(data, field)
    elif "values" in data:
        values = data["values"]
    elif "y" in data:
        values = data["y"]
    elif "_data" in data:
        # CSV format
        keys = list(data["_data"].keys())
        if len(keys) >= 2:
            coords = data["_data"][keys[0]]
            values = data["_data"][keys[1]]
        elif len(keys) == 1:
            values = data["_data"][keys[0]]

    # Try to find coordinates
    if coords is None:
        for key in COORDINATE_KEYS:
            if key in data and key != field:
                coords = data[key]
                break

    # Flatten if nested
    if isinstance(values, list) and values and isinstance(values[0], list):
        values = flatten_list(values)

    return values, coords


def flatten_list(data: Any) -> List[Any]:
    """Flatten nested list, keeping invalid samples so positions stay aligned."""
    if not isinstance(data, list):
        if isinstance(data, (int, float)) and not isinstance(data, bool):
            return [float(data)]
        return [data]

    result = []
    for item in data:
        result.extend(flatten_list(item))
    return result


def require_finite(values: Any, name: str) -> None:
    """Reject a series with missing or non-finite samples instead of misaligning it."""
    if not isinstance(values, list):
        raise ValueError(f"{name} must be a list of numbers")
    for i, value in enumerate(values):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name}[{i}] must be a finite number")


def interpolate_1d(
    x_new: List[float],
    x_old: List[float],
    y_old: List[float]
) -> List[float]:
    """Linear interpolation from (x_old, y_old) to x_new."""
    if not x_old or not y_old:
        return []

    y_new = []
    for x in x_new:
        # Find surrounding points
        if x <= x_old[0]:
            y_new.append(y_old[0])
        elif x >= x_old[-1]:
            y_new.append(y_old[-1])
        else:
            # Binary search for interval
            lo, hi = 0, len(x_old) - 1
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if x_old[mid] <= x:
                    lo = mid
                else:
                    hi = mid

            # Linear interpolation
            t = (x - x_old[lo]) / (x_old[hi] - x_old[lo])
            y_new.append(y_old[lo] * (1 - t) + y_old[hi] * t)

    return y_new


def interpolate_reference(
    sim_coords: List[float],
    sim_values: List[float],
    ref_coords: List[float],
    ref_values: List[float],
) -> Tuple[List[float], List[float], int]:
    """Interpolate the reference onto the simulation points inside its range.

    Returns (simulation values kept, interpolated reference values, number of
    simulation points outside the reference range). Points outside are left out:
    the reference has no data there, and holding its end value constant would
    invent an error (or hide one).
    """
    if len(sim_coords) != len(sim_values):
        raise ValueError(
            f"simulation has {len(sim_coords)} coordinates but {len(sim_values)} values"
        )
    if len(ref_coords) != len(ref_values):
        raise ValueError(
            f"reference has {len(ref_coords)} coordinates but {len(ref_values)} values"
        )
    if len(ref_coords) < 2:
        raise ValueError("interpolation needs at least 2 reference points")
    pairs = sorted(zip(ref_coords, ref_values))
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    if any(b == a for a, b in zip(xs, xs[1:])):
        raise ValueError("reference coordinates must be distinct for interpolation")

    slack = 1e-9 * (xs[-1] - xs[0])
    inside = [xs[0] - slack <= x <= xs[-1] + slack for x in sim_coords]
    if not any(inside):
        raise ValueError(
            "simulation and reference coordinates do not overlap; nothing to compare"
        )
    kept_x = [x for x, ok in zip(sim_coords, inside) if ok]
    kept_y = [y for y, ok in zip(sim_values, inside) if ok]
    return kept_y, interpolate_1d(kept_x, xs, ys), inside.count(False)


def compute_l1_error(sim: List[float], ref: List[float]) -> float:
    """Compute L1 error (mean absolute error normalized by reference norm)."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    l1_diff = sum(abs(s - r) for s, r in zip(sim, ref))
    l1_ref = sum(abs(r) for r in ref)

    if l1_ref > 0:
        return l1_diff / l1_ref
    return l1_diff


def compute_l2_error(sim: List[float], ref: List[float]) -> float:
    """Compute L2 error (relative RMS error)."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    l2_diff_sq = sum((s - r) ** 2 for s, r in zip(sim, ref))
    l2_ref_sq = sum(r ** 2 for r in ref)

    if l2_ref_sq > 0:
        return math.sqrt(l2_diff_sq / l2_ref_sq)
    return math.sqrt(l2_diff_sq)


def compute_linf_error(sim: List[float], ref: List[float]) -> float:
    """Compute L-infinity error (max absolute error normalized)."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    max_diff = max(abs(s - r) for s, r in zip(sim, ref))
    max_ref = max(abs(r) for r in ref)

    if max_ref > 0:
        return max_diff / max_ref
    return max_diff


def compute_rmse(sim: List[float], ref: List[float]) -> float:
    """Compute Root Mean Square Error (absolute)."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    n = len(sim)
    mse = sum((s - r) ** 2 for s, r in zip(sim, ref)) / n
    return math.sqrt(mse)


def compute_mae(sim: List[float], ref: List[float]) -> float:
    """Compute Mean Absolute Error."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    n = len(sim)
    return sum(abs(s - r) for s, r in zip(sim, ref)) / n


def compute_max_difference(sim: List[float], ref: List[float]) -> float:
    """Compute maximum absolute difference."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    return max(abs(s - r) for s, r in zip(sim, ref))


def compute_correlation(sim: List[float], ref: List[float]) -> float:
    """Compute Pearson correlation coefficient."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    n = len(sim)
    mean_sim = sum(sim) / n
    mean_ref = sum(ref) / n

    cov = sum((s - mean_sim) * (r - mean_ref) for s, r in zip(sim, ref))
    std_sim = math.sqrt(sum((s - mean_sim) ** 2 for s in sim))
    std_ref = math.sqrt(sum((r - mean_ref) ** 2 for r in ref))

    if std_sim > 0 and std_ref > 0:
        return cov / (std_sim * std_ref)
    return 0.0


def compute_r_squared(sim: List[float], ref: List[float]) -> float:
    """Compute coefficient of determination (R^2)."""
    if len(sim) != len(ref):
        raise ValueError(f"Length mismatch: {len(sim)} vs {len(ref)}")

    mean_ref = sum(ref) / len(ref)

    ss_res = sum((r - s) ** 2 for s, r in zip(sim, ref))
    ss_tot = sum((r - mean_ref) ** 2 for r in ref)

    if ss_tot > 0:
        return 1 - ss_res / ss_tot
    return 0.0


METRIC_FUNCTIONS = {
    "l1_error": compute_l1_error,
    "l2_error": compute_l2_error,
    "linf_error": compute_linf_error,
    "rmse": compute_rmse,
    "mae": compute_mae,
    "max_difference": compute_max_difference,
    "correlation": compute_correlation,
    "r_squared": compute_r_squared
}


def interpret_error(metric: str, value: float) -> str:
    """Provide interpretation of error value."""
    if metric in ["l1_error", "l2_error", "linf_error"]:
        if value < 0.01:
            return "excellent"
        elif value < 0.05:
            return "good"
        elif value < 0.10:
            return "moderate"
        else:
            return "poor"

    elif metric in ["correlation", "r_squared"]:
        if value > 0.99:
            return "excellent"
        elif value > 0.95:
            return "good"
        elif value > 0.90:
            return "moderate"
        else:
            return "poor"

    return "N/A"


def compare_data(
    sim_values: List[float],
    ref_values: List[float],
    metrics: List[str]
) -> Dict[str, Any]:
    """Compare simulation and reference values using specified metrics."""
    results = {}

    for metric in metrics:
        if metric in METRIC_FUNCTIONS:
            try:
                value = METRIC_FUNCTIONS[metric](sim_values, ref_values)
                results[metric] = {
                    "value": value,
                    "interpretation": interpret_error(metric, value)
                }
            except Exception as e:
                results[metric] = {"error": str(e)}
        else:
            results[metric] = {"error": f"Unknown metric: {metric}"}

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Compare simulation results with reference data"
    )
    parser.add_argument(
        "--simulation", "-s",
        required=True,
        help="Simulation result file (JSON or CSV)"
    )
    parser.add_argument(
        "--reference", "-r",
        required=True,
        help="Reference data file (JSON or CSV)"
    )
    parser.add_argument(
        "--metric", "-m",
        default="l2_error",
        help="Error metric(s), comma-separated (default: l2_error)"
    )
    parser.add_argument(
        "--field", "-f",
        help="Field name to compare (if data has multiple fields)"
    )
    parser.add_argument(
        "--interpolate",
        action="store_true",
        help="Interpolate reference to simulation coordinates"
    )
    parser.add_argument(
        "--all-metrics",
        action="store_true",
        help="Compute all available metrics"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON"
    )

    args = parser.parse_args()

    try:
        # Load data
        if not os.path.exists(args.simulation):
            print(f"Error: Simulation file not found: {args.simulation}",
                  file=sys.stderr)
            sys.exit(2)

        if not os.path.exists(args.reference):
            print(f"Error: Reference file not found: {args.reference}",
                  file=sys.stderr)
            sys.exit(2)

        sim_data = load_data(args.simulation)
        ref_data = load_data(args.reference)

        # A misspelled field must not silently compare some other column.
        if args.field and lookup_field(sim_data, args.field) is None:
            print(
                f"Error: Field '{args.field}' not found in {args.simulation}. "
                f"Available: {', '.join(available_fields(sim_data)) or 'none'}",
                file=sys.stderr,
            )
            sys.exit(2)
        warnings: List[str] = []

        # Extract values
        sim_values, sim_coords = extract_values(sim_data, args.field)
        ref_values, ref_coords = extract_values(ref_data, args.field)

        if sim_values is None:
            print("Error: Could not extract simulation values", file=sys.stderr)
            sys.exit(2)

        if ref_values is None:
            print(
                "Error: Could not extract reference values. Available: "
                f"{', '.join(available_fields(ref_data)) or 'none'}",
                file=sys.stderr,
            )
            sys.exit(2)

        if args.field and lookup_field(ref_data, args.field) is None:
            used = "values" if "values" in ref_data else "y"
            warnings.append(
                f"Field '{args.field}' is not in the reference file; "
                f"compared with its '{used}' series."
            )

        require_finite(sim_values, "simulation values")
        require_finite(ref_values, "reference values")

        # Interpolate if requested and coordinates available
        interpolated = bool(args.interpolate and sim_coords and ref_coords)
        if interpolated:
            require_finite(sim_coords, "simulation coordinates")
            require_finite(ref_coords, "reference coordinates")
            sim_values, ref_values, outside = interpolate_reference(
                sim_coords, sim_values, ref_coords, ref_values
            )
            if outside:
                warnings.append(
                    f"{outside} simulation point(s) lie outside the reference "
                    "coordinate range and were left out of the comparison."
                )
        elif args.interpolate:
            message = (
                "--interpolate needs coordinates "
                f"({', '.join(COORDINATE_KEYS)}) in both files"
            )
            if len(sim_values) != len(ref_values):
                raise ValueError(message)
            warnings.append(message + "; values were compared point by point.")

        # Check lengths match
        if len(sim_values) != len(ref_values):
            warnings.append(
                f"Length mismatch ({len(sim_values)} vs {len(ref_values)}): only the "
                "first points up to the shorter length were compared. "
                "Consider using --interpolate"
            )
            min_len = min(len(sim_values), len(ref_values))
            sim_values = sim_values[:min_len]
            ref_values = ref_values[:min_len]

        if not sim_values:
            raise ValueError("no points to compare")

        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)

        # Determine metrics to compute
        if args.all_metrics:
            metrics = list(METRIC_FUNCTIONS.keys())
        else:
            metrics = [m.strip() for m in args.metric.split(",")]

        # Compute comparison
        comparison_results = compare_data(sim_values, ref_values, metrics)

        # Build result
        result = {
            "simulation_file": args.simulation,
            "reference_file": args.reference,
            "simulation_points": len(sim_values),
            "reference_points": len(ref_values),
            "interpolated": interpolated,
            "warnings": warnings,
            "metrics": comparison_results
        }

        # Add summary statistics
        result["simulation_summary"] = {
            "min": min(sim_values),
            "max": max(sim_values),
            "mean": sum(sim_values) / len(sim_values)
        }
        result["reference_summary"] = {
            "min": min(ref_values),
            "max": max(ref_values),
            "mean": sum(ref_values) / len(ref_values)
        }

        # Output
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print("Comparison Results")
            print("=" * 50)
            print(f"Simulation: {args.simulation}")
            print(f"Reference: {args.reference}")
            print(f"Points compared: {len(sim_values)}")
            if interpolated:
                print("(Reference interpolated to simulation coordinates)")
            print()

            print("Simulation Summary:")
            print(f"  Range: [{result['simulation_summary']['min']:.6g}, "
                  f"{result['simulation_summary']['max']:.6g}]")
            print(f"  Mean: {result['simulation_summary']['mean']:.6g}")
            print()

            print("Reference Summary:")
            print(f"  Range: [{result['reference_summary']['min']:.6g}, "
                  f"{result['reference_summary']['max']:.6g}]")
            print(f"  Mean: {result['reference_summary']['mean']:.6g}")
            print()

            print("Error Metrics:")
            for metric, data in comparison_results.items():
                if "value" in data:
                    interp = data.get("interpretation", "")
                    print(f"  {metric}: {data['value']:.6g} ({interp})")
                else:
                    print(f"  {metric}: Error - {data.get('error', 'unknown')}")

    except (OSError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
