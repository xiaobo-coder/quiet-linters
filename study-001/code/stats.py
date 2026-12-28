"""Frozen statistics for study-001: repository-clustered bootstrap, Holm, decision words."""
import random

def pooled(units):
    """units: list of (repo, numerator, denominator) per group -> pooled proportion."""
    n = sum(u[1] for u in units); d = sum(u[2] for u in units)
    return n / d if d else float("nan")

def cluster_bootstrap_diff(a_by_repo, h_by_repo, B=10000, seed=20261118):
    """a_by_repo/h_by_repo: dict repo -> (num, den). Resample repos (union of matched repos) with replacement.
    Returns (estimate, lo, hi, p_two_sided)."""
    repos = sorted(set(a_by_repo) & set(h_by_repo))
    def est(rs):
        an = sum(a_by_repo[r][0] for r in rs); ad = sum(a_by_repo[r][1] for r in rs)
        hn = sum(h_by_repo[r][0] for r in rs); hd = sum(h_by_repo[r][1] for r in rs)
        if ad == 0 or hd == 0:
            return None
        return an / ad - hn / hd
    point = est(repos)
    rng = random.Random(seed); bs = []
    for _ in range(B):
        rs = [repos[rng.randrange(len(repos))] for _ in repos]
        v = est(rs)
        if v is not None:
            bs.append(v)
    bs.sort()
    lo = bs[int(0.025 * len(bs))]; hi = bs[int(0.975 * len(bs)) - 1]
    centred = [v - point for v in bs]
    p = 2 * min(sum(1 for c in centred if c >= abs(point)) / len(bs), sum(1 for c in centred if c <= -abs(point)) / len(bs))
    return point, lo, hi, min(1.0, p), len(repos)

def cluster_bootstrap_ci(by_repo, B=2000, seed=20261118):
    """One-group pooled proportion with repo-clustered percentile CI (descriptive)."""
    repos = sorted(by_repo); rng = random.Random(seed)
    def est(rs):
        d = sum(by_repo[r][1] for r in rs)
        return sum(by_repo[r][0] for r in rs) / d if d else None
    point = est(repos); bs = []
    for _ in range(B):
        v = est([repos[rng.randrange(len(repos))] for _ in repos])
        if v is not None: bs.append(v)
    bs.sort()
    return point, bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs)) - 1]

def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [0.0] * len(ps); run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i])); adj[i] = run
    return adj

def decide(est, lo, hi, p_adj, sesoi, predicted_sign, informative):
    if not informative:
        return "NON_INFORMATIVE"
    if p_adj < 0.05 and (lo > 0 or hi < 0) and abs(est) >= sesoi:
        return "SUPPORTED" if (est > 0) == (predicted_sign > 0) else "CONTRADICTED"
    return "DIFFERENCE_NOT_ESTABLISHED"
