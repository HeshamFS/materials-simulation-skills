# Bilinear propagation with independent inputs

Let Z = c + aX + bY + dXY. Write X = mx + U and Y = my + W, where U
and W are independent and centered, with variances vx and vy. Expanding gives

```text
E[Z]     = c + a mx + b my + d mx my
Z - E[Z] = (a + d my) U + (b + d mx) W + d UW
```

The three terms are pairwise orthogonal. For instance, E[U^2 W] =
E[U^2] E[W] = 0. Their variance components are

| Component | Variance | Interpretation |
|---|---|---|
| X | Vx = (a + d my)^2 vx | Variance of E[Z given X] |
| Y | Vy = (b + d mx)^2 vy | Variance of E[Z given Y] |
| XY | Vxy = d^2 vx vy | Variance left after both main effects |

For an independent uniform input on [low, high], use mean (low + high)/2
and variance (high - low)^2/12. For a Gaussian use the specified mean and
the square of the standard deviation. Only these moments enter the result.

Let V = Vx + Vy + Vxy. For positive V, divide each component by V to
get its Sobol index. Total effects are (Vx + Vxy)/V and (Vy + Vxy)/V.
When V = 0 the normalized indices are undefined.

## Unit checks

If Z has units R, then c has units R, a has units R/X, b has units R/Y
and d has units R/(XY). Convert percent strain to a fraction first.

## Worked checks

- On the default [-1, 1] ranges, V = a^2/3 + b^2/3 + d^2/9. For
  a = 1, b = 2, d = 3 the fractions are 1/8, 1/2 and 3/8.
- In the elastic stress example, mx = 200 GPa, vx = 100 GPa^2,
  my = 0.002 and vy = 0.002^2/12. With d = 1 and a = b = c = 0,
  the three components in GPa^2 are 12/30000, 400/30000 and 1/30000.
  The mean is 0.4 GPa and V = 413/30000 GPa^2.
- To check the integral independently, use a two-point Gauss-Hermite
  rule for the Gaussian and a two-point Gauss-Legendre rule for the
  uniform input. Z^2 has degree at most two in either coordinate.
