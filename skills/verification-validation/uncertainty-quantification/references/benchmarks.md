# Analytical sensitivity benchmarks

All inputs are independent. For a response with positive variance V,
the first-order effect of Xi is Var(E[Y given Xi])/V. Its total effect is
1 - Var(E[Y given all inputs except Xi])/V. This second formula gives
a numerical check via conditional means without decomposing the function.

## Ishigami

Use three independent uniform inputs on [-pi, pi] and angles in radians.

```text
Y = sin(X1) + a sin(X2)^2 + b X3^4 sin(X1)
```

The sine has mean zero and second moment 1/2. Its square has variance 1/8.
The fourth and eighth moments of X3 are pi^4/5 and pi^8/9. Centering X3^4
splits the product into a main effect for X1 and an interaction. With t = b pi^4,

```text
E[Y] = a/2
V1   = (1 + t/5)^2 / 2
V2   = a^2 / 8
V3   = 0
V13  = 8 t^2 / 225
V    = V1 + V2 + V13
```

Divide the components by V for first-order and interaction indices. The
total effects are (V1 + V13)/V, V2/V and V13/V. At a = 7 and b = 0.1,
V is about 13.844588. Input 3 has zero first-order effect and total
effect about 0.243684. Changing b to 0.05 changes these reference values.

See [Ishigami and Homma (1990)](https://doi.org/10.1109/ISUMA.1990.151285)
and the [UQTestFuns analytical results](https://uqtestfuns.readthedocs.io/en/latest/test-functions/ishigami.html).

## Sobol G

On the unit hypercube, take a product of d factors, one per coordinate.
Use the unshifted G-function with nonnegative parameters.

```text
gi(Xi) = (|4 Xi - 2| + ai) / (1 + ai)
Y      = product_i gi(Xi)
```

The absolute term is uniform on [0, 2]. Each factor has mean one and
variance vi = 1 / (3 (1 + ai)^2). Independence gives E[Y] = 1 and
E[Y^2] = product_i (1 + vi). Thus

```text
V    = product_i (1 + vi) - 1
Si   = vi / V
STi  = vi (1 + V) / ((1 + vi) V)
```

The total-effect numerator follows by multiplying vi by the second
moments of all other factors. This accounts for every interaction involving
Xi without enumerating subsets. Accumulating V as V + (1 + V) vi from
zero avoids losing small contributions to cancellation near one.

For parameters (0, 1, 4), V = 313/675. An independent quadrature check can
split each axis at the absolute value's kink (1/2) and use two Gauss-Legendre
nodes on each half. The squared factors are piecewise quadratic.

See [Saltelli et al. (2010)](https://doi.org/10.1016/j.cpc.2009.09.018)
and the [SALib G-function implementation](https://salib.readthedocs.io/en/main/_modules/SALib/test_functions/Sobol_G.html)
with default shifts and exponents.
