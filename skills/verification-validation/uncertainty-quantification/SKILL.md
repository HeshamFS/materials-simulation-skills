---
name: uncertainty-quantification
description: >
  Computes analytical moments and Sobol indices for a bilinear response with
  two independent uniform inputs. Use it to verify uncertainty propagation
  and sensitivity estimators against a known answer.
compatibility: Python 3.10+ with the standard library
allowed-tools: Read, Bash
metadata:
  version: "1.0.0"
  security_tier: high
  last_deterministic_eval: "2026-12-30"
  agent_evaluation_status: "not_revalidated"
  eval_cases: 3
  standards:
    - "Sobol (2001), Global sensitivity indices for nonlinear mathematical models and their Monte Carlo estimates"
---

# Uncertainty quantification

## Goal

Check a numerical estimator against the exact mean, variance and Sobol indices
of `Z = c + aX + bY + dXY`, where X and Y are independent and uniform on [-1, 1].

## Requirements

Python 3.10+ with the standard library.

## Inputs to Gather

Ask for the coefficients of X (`--a`) and Y (`--b`). Set the offset (`--c`)
and interaction coefficient (`--d`) if nonzero. All four use response units.

## Decision Guidance

Use an additive response (d = 0) to check main effects. Set a = b = 0 and
d nonzero to check whether an estimator detects a pure interaction.

## Script Outputs

`--json` returns the coefficients in `inputs`, assumptions and units in
`notes`, and the following fields in `results`.

| Field | Meaning |
|---|---|
| `mean`, `variance` | Population moments in response units and squared response units |
| `sobol.first_x`, `sobol.first_y` | Variance fractions explained by each input alone |
| `sobol.interaction_xy` | Fraction explained by their interaction |
| `sobol.total_x`, `sobol.total_y` | Each input's fraction including the interaction |

All indices are dimensionless. A constant response gives `sobol: null`.

## Workflow

1. Confirm the distributions, independence and polynomial with the user.
2. Run the script with the same coefficients as the numerical estimator.
3. Compare estimates using their sampling uncertainty. Read the
   [derivation](references/bilinear.md) to investigate discrepancies.

## CLI Examples

```bash
python skills/verification-validation/uncertainty-quantification/scripts/analytical_uq.py --a 1 --b 2 --c 5 --d 3 --json
```

The mean is 5, the variance is 8/3, and the interaction accounts for 3/8 of the variance.

## Conversational Workflow Example

> **User** Can I drop X if its first-order index is zero for Z = -3XY?
>
> **Agent** Keep X. With these independent uniform inputs, all variance comes
> from the interaction. The total-effect index of X is 1.

## Verification checklist

- [ ] Check the input domain and coefficient order.
- [ ] For positive variance, verify that both first-order indices plus the interaction sum to one.
- [ ] Check that each total effect includes the interaction exactly once.

## Common pitfalls

Total effects overlap when d is nonzero. Their sum can exceed one.
At zero variance, a normalized sensitivity ranking is undefined.

## Error Handling

Invalid inputs exit with code 2. Supply finite numbers and rescale the
response if its variance overflows or rounds to zero.

## Limitations

This benchmark only covers the specified polynomial and input law. It cannot
establish that a physical model or a fitted response surface is accurate.

## Security

### Input Validation

The script checks coefficient finiteness and the representable variance range.

### File Access

No input files or output files are needed.

### Tool Restrictions

Use Read for the derivation and Bash to run the bundled script.

### Safety Measures

The script evaluates a fixed polynomial with no dynamic code or subprocesses.

## References

I. M. [Sobol (2001)](https://www.sciencedirect.com/science/article/pii/S0378475400002706)
defines variance-based global sensitivity indices.

## Version History

See the [changelog](CHANGELOG.md).
