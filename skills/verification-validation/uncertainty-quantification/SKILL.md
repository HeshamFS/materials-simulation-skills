---
name: uncertainty-quantification
description: >
  Propagates independent uniform or Gaussian inputs through a bilinear response
  and computes analytical Ishigami and Sobol G benchmarks. Use when checking
  Monte Carlo sensitivity estimates, diagnosing interactions or quantifying
  uncertainty in a product such as elastic modulus times strain.
compatibility: Python 3.10+ with the standard library
allowed-tools: Read, Bash
metadata:
  version: "1.1.0"
  security_tier: high
  last_deterministic_eval: "2026-12-31"
  agent_evaluation_status: "not_revalidated"
  eval_cases: 6
  standards:
    - "Ishigami and Homma (1990), An importance quantification technique in uncertainty analysis for computer models, doi:10.1109/ISUMA.1990.151285"
    - "Sobol (2001), Global sensitivity indices for nonlinear mathematical models and their Monte Carlo estimates, doi:10.1016/S0378-4754(00)00270-6"
    - "Saltelli et al. (2010), Variance based sensitivity analysis of model output, doi:10.1016/j.cpc.2009.09.018"
---

# Uncertainty quantification

## Goal

Compute the population mean, variance and Sobol sensitivity indices for a known
response. Compare a numerical estimator with these analytical values before
spending a simulation budget on a more expensive model.

## Requirements

Python 3.10+ with the standard library. All inputs must be independent.

## Inputs to Gather

| Model | When to use it | Inputs and order |
|---|---|---|
| `bilinear` (default) | Propagate two uncertain properties through `c + aX + bY + dXY` | Supply `--a` and `--b`. The offset `--c` and product coefficient `--d` default to zero. |
| `ishigami` | Check nonlinear main effects and a variable that acts only through an interaction | X1, X2, X3 are uniform on [-pi, pi] in radians. Defaults are `--a 7 --b 0.1`. |
| `sobol-g` | Check sensitivity rankings across many dimensions | Supply one nonnegative `--g-params` value per input in order. Each input is uniform on [0, 1]. |

For the bilinear response, choose `--x-uniform LOW HIGH` or `--x-normal MEAN STD`
and the corresponding `--y-uniform` or `--y-normal` independently. An omitted
law defaults to uniform on [-1, 1] for that input. STD is the standard deviation.
Check units so that each term has the units of the response.

## Decision Guidance

- Use the [bilinear model](references/bilinear.md) when the stated relation
  is a sum or product. With nonzero input means, a product can have main effects.
- Use [Ishigami](references/benchmarks.md#ishigami) to distinguish a zero
  first-order effect from a zero total effect.
- Use [Sobol G](references/benchmarks.md#sobol-g) to exercise weak inputs
  and higher-order interactions. Increasing a factor's parameter weakens its influence.

## Script Outputs

`--json` returns `inputs`, `results` and `notes`. The default bilinear call
retains the original coefficient keys and named indices. The following paths
are relative to `results`.

| Field | Meaning |
|---|---|
| `mean`, `variance` | Population moments in response units and squared response units |
| `sobol.first_x`, `first_y`, `interaction_xy`, `total_x`, `total_y` | Bilinear variance fractions |
| `sobol.first_i`, `sobol.total_i` | Ishigami and Sobol G use one-based names such as `first_1` and `total_3` |
| `sobol.interaction_1_3` | Ishigami's only potentially nonzero interaction |
| `comparison.NAME` | User estimate, exact index, absolute error and optional `within_tolerance` for that index |

All indices are dimensionless. A constant response gives `sobol: null`.

## Workflow

1. Match the function, parameter values, input laws, units and ordering used
   by the numerical estimator. Run the model once to see its index names.
2. Pass `--estimate NAME=VALUE` once per index to check. Use the bare name
   from `results.sobol`. A subset is sufficient.
3. If the study has a specified absolute tolerance, add `--atol T`.
   Each estimate passes when its absolute error is at most T. Without T
   the script reports errors only. A missed tolerance still returns exit code 0.
4. Inspect sampling uncertainty and convergence before interpreting a mismatch
   as a bug. The script does not infer a confidence interval from a point estimate.

## CLI Examples

For uniaxial stress in GPa, let X be a Gaussian elastic modulus with mean
200 GPa and standard deviation 10 GPa. Let Y be strain uniform on
[0.001, 0.003]. Stress is XY.

```bash
python skills/verification-validation/uncertainty-quantification/scripts/analytical_uq.py --a 0 --b 0 --d 1 --x-normal 200 10 --y-uniform 0.001 0.003 --json
```

Mean stress is 0.4 GPa. Strain alone accounts for 400/413 of the variance.

Check two Monte Carlo estimates for X3 under standard Ishigami parameters.

```bash
python skills/verification-validation/uncertainty-quantification/scripts/analytical_uq.py --model ishigami --estimate first_3=-0.02 --estimate total_3=0.25 --atol 0.01 --json
```

Use a three-input G-function with decreasing influence.

```bash
python skills/verification-validation/uncertainty-quantification/scripts/analytical_uq.py --model sobol-g --g-params 0 1 4 --json
```

## Conversational Workflow Example

> **User** My Ishigami estimate for the first-order effect of X3 is -0.02.
> Should I drop X3?
>
> **Agent** Keep X3. With a = 7 and b = 0.1 its first-order effect is zero,
> but its interaction with X1 accounts for about 24.37% of the variance.
> At an absolute tolerance of 0.01 the first-order estimate misses the target.
> Check its sampling uncertainty and compare the total effect as well.

## Verification checklist

- [ ] Confirm independence, input order, parameterization and units.
- [ ] For positive variance, check that each exact total effect is at least its first-order effect.
- [ ] For bilinear and Ishigami responses, sum the first-order effects and the reported interaction to obtain one.

## Common pitfalls

Total effects overlap. Their sum can exceed one. Finite-sample estimates can
be negative or exceed one and are left unchanged. Absolute errors remain
defined for zero reference indices. A constant output has no normalized indices.

## Error Handling

Invalid inputs exit with code 2. Check positive standard deviations, strictly
ordered bounds, parameter signs and estimate names. Rescale the response if
a nonzero moment is too small or large to report as a float.

## Limitations

The formulas cover the three stated models with independent inputs. Correlated
inputs, truncated Gaussians and fitting a surrogate require a separate analysis.
Gaussian inputs are unbounded. Check whether their tails are physically plausible.
The tool compares supplied estimates and does not generate Monte Carlo samples.

## Security

### Input Validation

The script checks numeric finiteness, distribution parameters, model-specific
options and representable moments. Python callers must supply real numbers.
Boolean coefficients, unknown or duplicate estimate names and negative tolerances
are rejected.

### File Access

The script reads command-line arguments and writes to standard output and error.
It does not read or write data files.

### Tool Restrictions

Use Read for derivations and Bash for the bundled script.

### Safety Measures

Only the three built-in models are supported. The script does not execute user
expressions, access the network or start subprocesses.

## References

- [Ishigami and Homma (1990)](https://doi.org/10.1109/ISUMA.1990.151285) introduce the interaction benchmark.
- [Sobol (2001)](https://doi.org/10.1016/S0378-4754%2800%2900270-6) defines global sensitivity indices.
- [Saltelli et al. (2010)](https://doi.org/10.1016/j.cpc.2009.09.018) discuss total-effect estimation and test functions.

## Version History

See the [changelog](CHANGELOG.md).
