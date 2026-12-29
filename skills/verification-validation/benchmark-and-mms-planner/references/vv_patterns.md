# Verification And Validation Patterns

Use MMS to test implementation correctness, especially source terms, boundary conditions, Jacobians, and time integration. Use canonical benchmarks to test physical behavior against known solutions or community references.

Recommended evidence ladder:

1. Unit-level operator checks.
2. MMS with observed order.
3. Canonical benchmark.
4. Problem-specific conservation or balance laws.
5. Uncertainty propagation for input parameters.

Avoid claiming validation from convergence alone. Convergence shows the code approaches some solution; it does not show that the model is physically correct.

## Observed-order acceptance band

When checking observed order of accuracy against the formal (expected) order, the planner
reports `accept_observed_order_min` as a screening threshold. This is computed as a
*relative* tolerance on the formal order rather than a fixed absolute offset:

- `accept_observed_order_min = max(1.0, expected_order * (1 - frac))`
- `frac = 0.10` for high-risk claims, `0.20` otherwise.

A relative band keeps the strictness consistent across formal orders (a fixed absolute
offset such as `expected_order - 0.5` is far stricter in relative terms for high-order
schemes, e.g. 25% of a 2nd-order scheme but only 10% of a 5th-order scheme). The floor at
`1.0` prevents the threshold from dropping below first-order convergence. It does not
apply when the expected order itself is below 1 (e.g. at shocks). This is an engineering screening heuristic, not a certified bound: observed
order below the threshold is a flag to investigate (mesh not asymptotic, boundary/source
errors, limiter activation), not an automatic failure. For rigorous order verification use
a Richardson/GCI study with at least three systematically refined meshes.

## Diffusion reference cases

Both cases use dimensionless coordinates, time `t >= 0` and a positive scale
`a = alpha0`. The defaults are `t = 0` and `a = 1`. The governing equation is

```text
u_t = div(alpha grad u) + source
q   = -alpha grad u
```

The script returns `q` as `flux`. At a boundary it also returns `q dot n` for
each incident face, with the normal pointing out of the domain. For example,
`x_min` uses `-q_x` and `x_max` uses `q_x`. A solver that requests
`alpha * du/dn` needs the opposite sign. At an interior point `outward_flux`
is empty. The script samples points. Integrate over the appropriate volume
or face when a discretization requires averages.

### Decay on the unit interval

Use `--case decay-1d --x 0.5 --time 0` for the initial peak. With
`alpha = a`, zero endpoint temperatures and zero source, the exact solution is

```text
u(x,t) = exp(-a pi^2 t) sin(pi x)
q_x    = -a pi exp(-a pi^2 t) cos(pi x)
```

The peak halves at `t = log(2) / (a pi^2)`. Both ends carry heat out of the
interval even though the two Cartesian fluxes have opposite signs.

### Manufactured solution on the unit square

Use `--case variable-2d` with both coordinates. Prescribe

```text
alpha  = a (1 + x + 2y)
A      = exp(-t)
u      = A (1 + x^4 + 2y^3 + xy)
u_x    = A (4x^3 + y)
u_y    = A (6y^2 + x)
source = -u - alpha A (12x^2 + 12y) - a (u_x + 2u_y)
```

The last term is the contribution of the diffusivity gradient. Dropping
it changes the equation even on a uniform grid. Set the initial condition
from `u(x,y,0)` and evaluate the prescribed boundary data at every time
stage. Compare the numerical and exact fields at the same final time.

For a spatial study, halve the mesh spacing at least twice while keeping
time integration error negligible. Record L2 and maximum errors. For a
temporal study, hold a sufficiently fine mesh fixed and halve the time step.
An independent balance check integrates `source - u_t` over the domain and
compares it to the total outward flux. Here `u_t = -u`.

The cases above follow the procedure in Salari and Knupp,
[Code Verification by the Method of Manufactured Solutions](https://www.osti.gov/biblio/759450)
(2000). The polynomial and its source are specified here so both can be
checked directly.
