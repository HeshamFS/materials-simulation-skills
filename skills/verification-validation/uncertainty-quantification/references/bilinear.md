# Bilinear benchmark derivation

For independent X and Y uniform on [-1, 1], each input has mean 0 and
second moment 1/3. Independence gives E[XY] = 0 and E[X^2 Y^2] = 1/9.
Therefore Z = c + aX + bY + dXY has mean c.

The terms aX, bY and dXY are pairwise orthogonal. For example, the
cross term between aX and dXY vanishes since E[X^2 Y] = E[X^2] E[Y] = 0.
The [Sobol decomposition](https://www.sciencedirect.com/science/article/pii/S0378475400002706)
thus gives three variance contributions.

| Component | Variance | For a = 1, b = 2, d = 3 |
|---|---|---|
| X | a^2/3 | 1/3 |
| Y | b^2/3 | 4/3 |
| XY | d^2/9 | 1 |

Sum the contributions to obtain V = Var(Z). For V > 0, divide each contribution
by V to get the first-order indices and the interaction index. Each total
effect adds the interaction to the corresponding first-order index.
In the example, V = 8/3, so the fractions are 1/8, 1/2 and 3/8. The total
effects are 1/2 for X and 7/8 for Y.
