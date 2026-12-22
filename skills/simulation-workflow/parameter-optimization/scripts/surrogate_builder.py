#!/usr/bin/env python3
import argparse
import json
import math
import sys
from typing import Dict, List, Optional

import numpy as np

# Security limits
MAX_LIST_LENGTH = 100_000
MAX_RBF_SAMPLES = 2_000  # the RBF fit needs a dense n x n matrix


class SingularFit(ValueError):
    """The interpolation system has no unique solution."""


def parse_list(raw: str) -> List[float]:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        raise ValueError("value list must be a comma-separated list")
    if len(parts) > MAX_LIST_LENGTH:
        raise ValueError(f"list length ({len(parts)}) exceeds limit ({MAX_LIST_LENGTH})")
    values = [float(p) for p in parts]
    if any(not math.isfinite(v) for v in values):
        raise ValueError("list contains non-finite values")
    return values


def _poly_fit(x, y, degree):
    """Fit in a centered/scaled basis using SVD least squares; retain that basis."""
    xx = np.asarray(x, dtype=float)
    yy = np.asarray(y, dtype=float)
    if not np.all(np.isfinite(xx)) or not np.all(np.isfinite(yy)):
        raise ValueError("Polynomial samples must be finite")
    center = float(xx.min()/2 + xx.max()/2)
    scale = float(np.max(np.abs(xx-center)))
    if scale == 0:
        raise ValueError("Polynomial abscissas have zero span")
    matrix = np.polynomial.polynomial.polyvander((xx-center)/scale, degree)
    coeff, _, rank, sv = np.linalg.lstsq(matrix, yy, rcond=None)
    if rank != degree+1:
        raise ValueError("Polynomial design is rank deficient")
    return {"coefficients": coeff, "center": center, "scale": scale,
            "rank": int(rank), "condition_number": float(sv[0]/sv[-1])}


def _poly_eval(fit, xi):
    return float(np.polynomial.polynomial.polyval((xi-fit["center"])/fit["scale"], fit["coefficients"]))


def _rbf_matrix(centers, points, epsilon: float):
    """Gaussian kernel between evaluation points (rows) and centers (columns)."""
    distance = np.subtract.outer(np.asarray(points, dtype=float), np.asarray(centers, dtype=float))
    return np.exp(-(distance / epsilon) ** 2)


def _rbf_fit(x: List[float], y: List[float], epsilon: float):
    """Interpolation weights and the inverse kernel matrix (for leave-one-out).

    Raises ValueError when the system is singular, e.g. for repeated x values.
    """
    if len(x) > MAX_RBF_SAMPLES:
        raise ValueError(
            f"rbf supports at most {MAX_RBF_SAMPLES} samples (got {len(x)}); use --model poly"
        )
    phi = _rbf_matrix(x, x, epsilon)
    if not np.linalg.cond(phi) < 1e13:
        raise SingularFit("singular system; cannot fit surrogate")
    inverse = np.linalg.inv(phi)
    return np.linalg.solve(phi, np.asarray(y, dtype=float)), inverse


def _rbf_epsilon(x: List[float]) -> float:
    """Heuristic shape parameter: mean nearest-neighbor distance."""
    xs = sorted(x)
    gaps = [xs[i + 1] - xs[i] for i in range(len(xs) - 1) if xs[i + 1] - xs[i] > 0]
    if gaps:
        return sum(gaps) / len(gaps)
    span = (max(x) - min(x)) or 1.0
    return span / max(len(x) - 1, 1)


def build_surrogate(x: List[float], y: List[float], model: str) -> Dict[str, object]:
    if len(x) != len(y):
        raise ValueError("x and y must have same length")
    if model not in {"rbf", "poly"}:
        raise ValueError("model must be rbf or poly")
    if len(x) < 2:
        raise ValueError("need at least 2 samples")

    if any(not math.isfinite(v) for v in x+y):
        raise ValueError("Samples must be finite")
    n = len(x)
    mean_y = sum(y) / n
    output_variance = sum((yi - mean_y) ** 2 for yi in y) / n
    notes: List[str] = []

    if model == "poly":
        # Degree capped so the system is well-determined for the given data.
        degree = min(2, n - 1)
        try:
            coeffs = _poly_fit(x, y, degree)
            residuals = [yi - _poly_eval(coeffs, xi) for xi, yi in zip(x, y)]
            mse = sum(r * r for r in residuals) / n
        except ValueError:
            # Fall back to baseline variance if the fit is degenerate.
            mse = None
            notes.append("Polynomial fit was degenerate; fit unavailable.")
        cv_error = _loo_cv_poly(x, y, degree)
        notes.append(f"Least-squares polynomial fit (degree {degree}); MSE is the fit residual.")
    else:  # rbf
        epsilon = _rbf_epsilon(x)
        try:
            weights, inverse = _rbf_fit(x, y, epsilon)
            residuals = np.asarray(y, dtype=float) - _rbf_matrix(x, x, epsilon) @ weights
            mse = float(np.mean(residuals ** 2))
            cv_error = _loo_cv_rbf(weights, inverse)
        except SingularFit:
            mse = None
            cv_error = None
            notes.append("RBF system was singular; fit unavailable.")
        notes.append(
            "Gaussian RBF interpolation; in-sample MSE is near zero by construction, "
            "so use cv_error (leave-one-out) to judge fit quality."
        )

    for name, value in (("mse", mse), ("cv_error", cv_error), ("output_variance", output_variance)):
        if value is not None and not math.isfinite(value):
            raise ValueError(f"{name} is outside the floating-point range; rescale the samples")

    notes.append("Polynomial fits use centered/scaled SVD least squares; RBF fits are lightweight. Cross-validation is not physical validation; production use requires domain validation.")

    return {
        "model_type": model,
        "fit_status": "ok" if mse is not None else "failed",
        "fit_diagnostics": {k: v for k,v in coeffs.items() if k != "coefficients"} if model == "poly" and mse is not None else None,
        "metrics": {
            "mse": mse,
            "cv_error": cv_error,
            "output_variance": output_variance,
        },
        "notes": notes,
    }


def _loo_cv_poly(x: List[float], y: List[float], degree: int) -> Optional[float]:
    """Leave-one-out mean squared error for the polynomial fit.

    For linear least squares the prediction error at a left-out sample is exactly
    residual / (1 - leverage), so a single fit is enough.
    """
    n = len(x)
    if n <= degree + 1:
        return None
    try:
        fit = _poly_fit(x, y, degree)
    except ValueError:
        return None
    scaled = (np.asarray(x, dtype=float) - fit["center"]) / fit["scale"]
    q, _ = np.linalg.qr(np.polynomial.polynomial.polyvander(scaled, degree))
    slack = 1.0 - np.sum(q * q, axis=1)
    if np.any(slack < 1e-10):
        # Without this sample the remaining ones no longer determine the fit.
        return None
    predicted = np.polynomial.polynomial.polyval(scaled, fit["coefficients"])
    return float(np.mean(((np.asarray(y, dtype=float) - predicted) / slack) ** 2))


def _loo_cv_rbf(weights, inverse) -> Optional[float]:
    """Leave-one-out mean squared error for the RBF interpolant (Rippa 1999).

    The prediction error at a left-out sample is w_i / (Phi^-1)_ii, which equals
    refitting without that sample at a fixed shape parameter.
    """
    if len(weights) < 3:
        return None
    return float(np.mean((weights / np.diag(inverse)) ** 2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a simple surrogate model summary.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--x", required=True, help="Comma-separated input values")
    parser.add_argument("--y", required=True, help="Comma-separated output values")
    parser.add_argument("--model", choices=["rbf", "poly"], default="rbf", help="Surrogate type")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        x = parse_list(args.x)
        y = parse_list(args.y)
        with np.errstate(over="ignore", invalid="ignore"):
            result = build_surrogate(x, y, args.model)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except ArithmeticError as exc:
        print(f"Samples are outside the floating-point range: {exc}", file=sys.stderr)
        sys.exit(2)

    payload = {
        "inputs": {"x": x, "y": y, "model": args.model},
        "results": result,
    }

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return

    metrics = result["metrics"]
    print("Surrogate summary")
    print(f"  model: {result['model_type']}")
    print(f"  mse: {metrics['mse']}")
    print(f"  cv_error: {metrics['cv_error']}")


if __name__ == "__main__":
    main()
