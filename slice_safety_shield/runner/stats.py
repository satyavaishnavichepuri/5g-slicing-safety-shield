"""Statistics implemented with numpy only (scipy is unavailable on the build
machine because of an OS application-control policy).

  bootstrap_mean_ci  paired/plain bootstrap percentile CI of a mean
  ratio_ci           paired bootstrap CI of RP = mean(a-b) / mean(c-d)
  wilcoxon           Wilcoxon signed-rank test (normal approximation, tie-corrected)
  holm               Holm-Bonferroni adjusted p-values
  ks_2samp           two-sample Kolmogorov-Smirnov statistic + asymptotic p-value
"""
from __future__ import annotations

import math

import numpy as np

B = 10_000


def _idx(n, seed=0, b=B):
    return np.random.default_rng(seed).integers(0, n, size=(b, n))


def bootstrap_mean_ci(x, alpha=0.05, seed=0):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return float("nan"), float("nan"), float("nan")
    if len(x) == 1:
        return float(x[0]), float(x[0]), float(x[0])
    m = x[_idx(len(x), seed)].mean(axis=1)
    return float(x.mean()), float(np.quantile(m, alpha / 2)), float(np.quantile(m, 1 - alpha / 2))


def ratio_ci(a, b, c, d, alpha=0.05, seed=0, min_den=1e-9):
    """RP = (mean a - mean b) / (mean c - mean d), paired over seeds (rows aligned)."""
    a, b, c, d = (np.asarray(v, float) for v in (a, b, c, d))
    n = len(a)
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    den = (c - d).mean()
    est = (a - b).mean() / den if abs(den) > min_den else float("nan")
    I = _idx(n, seed)
    num_b = (a - b)[I].mean(1)
    den_b = (c - d)[I].mean(1)
    ok = np.abs(den_b) > min_den
    if ok.mean() < 0.9:
        return est, float("nan"), float("nan")
    r = num_b[ok] / den_b[ok]
    return float(est), float(np.quantile(r, alpha / 2)), float(np.quantile(r, 1 - alpha / 2))


def wilcoxon(x, y=None):
    """Two-sided Wilcoxon signed-rank test. Returns (W+, p). Zero differences dropped."""
    d = np.asarray(x, float) - (0 if y is None else np.asarray(y, float))
    d = d[np.isfinite(d) & (np.abs(d) > 1e-12)]
    n = len(d)
    if n == 0:
        return 0.0, 1.0
    a = np.abs(d)
    order = np.argsort(a)
    ranks = np.empty(n)
    sa = a[order]
    i = 0
    tie_term = 0.0
    while i < n:
        j = i
        while j + 1 < n and sa[j + 1] == sa[i]:
            j += 1
        ranks[order[i:j + 1]] = 0.5 * (i + j) + 1
        t = j - i + 1
        tie_term += t ** 3 - t
        i = j + 1
    wp = float(ranks[d > 0].sum())
    mu = n * (n + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - tie_term / 48
    if var <= 0:
        return wp, 1.0
    z = (wp - mu - 0.5 * np.sign(wp - mu)) / math.sqrt(var)
    return wp, float(math.erfc(abs(z) / math.sqrt(2)))


def holm(pvals):
    p = np.asarray(pvals, float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj


def ks_2samp(x, y):
    x = np.sort(np.asarray(x, float))
    y = np.sort(np.asarray(y, float))
    allv = np.concatenate([x, y])
    cdfx = np.searchsorted(x, allv, side="right") / len(x)
    cdfy = np.searchsorted(y, allv, side="right") / len(y)
    D = float(np.max(np.abs(cdfx - cdfy)))
    ne = len(x) * len(y) / (len(x) + len(y))
    lam = (math.sqrt(ne) + 0.12 + 0.11 / math.sqrt(ne)) * D
    p = 2 * sum((-1) ** (k - 1) * math.exp(-2 * k * k * lam * lam) for k in range(1, 101))
    return D, float(min(max(p, 0.0), 1.0))
