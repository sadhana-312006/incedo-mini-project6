"""Statistics for paired system comparisons (same questions, two systems).

bootstrap_ci: percentile bootstrap 95% CI of the mean of per-question values.
paired_bootstrap_diff: CI of mean(a - b) over questions both systems answered.
paired_permutation_test: two-sided p-value for H0 "no difference", by randomly
  swapping each question's pair of values (sign-flip test).
All use a fixed seed so reported numbers are reproducible.
"""

import random

SEED = 20260927


def _clean_pairs(a, b):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    return [x for x, _ in pairs], [y for _, y in pairs]


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def bootstrap_ci(values, iterations=2000, alpha=0.05, seed=SEED):
    values = [v for v in values if v is not None]
    if not values:
        return (None, None)
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(iterations))
    return (means[int(iterations * alpha / 2)], means[int(iterations * (1 - alpha / 2)) - 1])


def paired_bootstrap_diff(a, b, iterations=2000, alpha=0.05, seed=SEED):
    a, b = _clean_pairs(a, b)
    if not a:
        return {"n": 0, "mean_diff": None, "ci_low": None, "ci_high": None}
    diffs = [x - y for x, y in zip(a, b)]
    low, high = bootstrap_ci(diffs, iterations, alpha, seed)
    return {"n": len(diffs), "mean_diff": sum(diffs) / len(diffs), "ci_low": low, "ci_high": high}


def paired_permutation_test(a, b, iterations=5000, seed=SEED):
    """Two-sided sign-flip permutation test on paired differences."""
    a, b = _clean_pairs(a, b)
    if not a:
        return None
    diffs = [x - y for x, y in zip(a, b)]
    observed = abs(sum(diffs))
    if observed == 0:
        return 1.0
    rng = random.Random(seed)
    extreme = 0
    for _ in range(iterations):
        total = sum(d if rng.random() < 0.5 else -d for d in diffs)
        if abs(total) >= observed - 1e-12:
            extreme += 1
    return (extreme + 1) / (iterations + 1)


def compare(a, b):
    """Full comparison record used in reports."""
    result = paired_bootstrap_diff(a, b)
    result["p_value"] = paired_permutation_test(a, b)
    result["mean_a"], result["mean_b"] = mean(_clean_pairs(a, b)[0]), mean(_clean_pairs(a, b)[1])
    return result
