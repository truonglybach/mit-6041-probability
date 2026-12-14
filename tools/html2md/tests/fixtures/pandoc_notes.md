# Discrete random variables

A **random variable** $X$ maps outcomes to numbers. Its PMF is $p_X(x) = P(X = x)$, with
$$\sum_x p_X(x) = 1.$$

## Expectation

The expected value is
$$\mathbf{E}[X] = \sum_x x\, p_X(x),$$
and for a function $g$, $\mathbf{E}[g(X)] = \sum_x g(x)\, p_X(x)$.[^lin]

| Distribution | PMF | Mean |
|---|---|---|
| Bernoulli($p$) | $p^k(1-p)^{1-k}$ | $p$ |
| Binomial($n,p$) | $\binom{n}{k}p^k(1-p)^{n-k}$ | $np$ |
| Geometric($p$) | $(1-p)^{k-1}p$ | $1/p$ |

1. Linearity: $\mathbf{E}[aX+b] = a\mathbf{E}[X]+b$.
2. Variance:
   $$\operatorname{var}(X) = \mathbf{E}\big[(X-\mathbf{E}[X])^2\big]$$

> **Note.** The variance is never negative, since $(X-\mathbf{E}[X])^2 \ge 0$.

```python
import numpy as np
x = np.random.binomial(10, 0.3, size=100_000)
print(x.mean(), x.var())   # about 3.0 and 2.1
```

[^lin]: This is sometimes called the *expected value rule*.
