"""Train the instant matcher: when may a prepared answer be given without asking the language model?
Learns from the niches in tests/niches a+b and is tested on c+d, businesses it never saw. Writes config/match.json."""
import sys, os, json, numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, R + "/tests/niches"]
from learn_all import niches; from voiceagent.kb import Knowledge, Embedder
from voiceagent.learn import tidy
emb = Embedder(R + "/models/e5"); D = json.load(open(R + "/data/niches.json")); N = list(niches()); rows = []
for k, n in enumerate(N):
    if n["id"] not in D: continue
    kb = Knowledge([], emb); kb.facts = [("", f) for f in n["facts"]]; kb.nums = []; kb.big = False; kb.add_answers([{**o, "ur": tidy(o["ur"])} if "ur" in o else {} for o in D[n["id"]]])
    for want, q in [*n["known"], (-1, n["unknown"])]:
        i, x = kb.traits(q); rows.append((k, x, i == want, want, n["id"], q, i))
X = np.array([r[1][:8] for r in rows], "f8"); other = np.array([r[1][8] > 0 for r in rows]); y = np.array([r[2] for r in rows], "f8"); half = np.array([r[0] < 100 for r in rows]); mu, sd = X[half].mean(0), X[half].std(0) + 1e-9
def fit(X, y):
    w = np.zeros(X.shape[1] + 1); Z = np.c_[(X - mu) / sd, np.ones(len(X))]
    for _ in range(3000): p = 1 / (1 + np.exp(-Z @ w)); w -= 0.3 * (Z.T @ (p - y) / len(y) + 0.01 * np.r_[w[:-1], 0])
    return w
use = half & ~other; w = fit(X[use], y[use]); s = np.c_[(X - mu) / sd, np.ones(len(X))] @ w; s[other] -= 100
top = np.array([r[2] or r[3] < 0 for r in rows])
print("questions", len(rows), "| best fact is right for known questions, unseen businesses:", round(np.mean([r[2] for r, h in zip(rows, half) if not h and r[3] >= 0]), 3))
c = 0; best = None
for at in np.arange(-1, 5, .1):
    m = half & (s > at)
    if m.sum() and (1 - y[m]).sum() <= max(0, .004 * m.sum()): best = at; break
at = best if best is not None else 4.0
for nm, h in (("trained", half), ("unseen businesses", ~half)):
    m = h & (s > at); kn = h & np.array([r[3] >= 0 for r in rows]); print(nm, "| answered instantly", int((m & kn).sum()), "of", int(kn.sum()), "known | wrong", int((m & (y == 0)).sum()))
for r, v in zip(rows, s):
    if v > at and not r[2]: print("  WRONG", round(v, 2), r[4], r[5], "->", N[r[0]]["facts"][r[6]])
u = w[:-1] / sd; json.dump({"w": [round(float(a), 5) for a in u], "b": round(float(w[-1] - (u * mu).sum()), 5), "at": round(float(at), 3)}, open(R + "/config/match.json", "w")); print("threshold", at, dict(zip("a da b db c dc new len".split(), np.round(w, 2))))
