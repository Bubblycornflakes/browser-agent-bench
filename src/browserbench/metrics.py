"""Success rates with intervals. Runs of the same goal are not independent, so the overall interval resamples goals, not runs."""
import math
import random


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, mid - half), min(1.0, mid + half))


def goal_bootstrap(records, value=lambda r: r["success"], n=10_000, seed=0):
    """(mean, low, high): mean over goals of each goal's success rate, resampling goals with replacement."""
    by_goal = {}
    for r in records:
        by_goal.setdefault(r["goal"], []).append(float(value(r)))
    rates = [sum(v) / len(v) for _, v in sorted(by_goal.items())]
    if not rates:
        return (float("nan"),) * 3
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(rates, k=len(rates))) / len(rates) for _ in range(n))
    return (sum(rates) / len(rates), means[int(0.025 * n)], means[int(0.975 * n) - 1])
