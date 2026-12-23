"""Fit the Urdu/English detector: python scripts/train_langid.py <urdu_wav_dir> <english_wav_dir> (needs models/)."""
import sys, glob, json, random, os, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import transcribe_cpp as T
from voiceagent.audio import phone
from voiceagent.stt import features
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/models/"
u, e = (T.Model(R + m).session(n_threads=2) for m in ("ggm.gguf", "p110.gguf"))
rnd = random.Random(1); X, Y, F = [], [], []
for y, d in ((0, sys.argv[1]), (1, sys.argv[2])):
    fs = sorted(glob.glob(d + "/**/*.wav", recursive=True)); rnd.shuffle(fs)
    for f in fs[:110]:
        w = sf.read(f, dtype="float32")[0]; n = int(16000 * rnd.uniform(1.0, 3.2)); i = rnd.randint(4000, max(4001, len(w) - n - 4000))
        x = phone(w[i:i + n]); x *= .6 / max(.01, abs(x).max())
        X.append(features(u.run(x), e.run(x))); Y.append(y); F.append(f)
X, Y = np.array(X), np.array(Y); idx = np.random.RandomState(0).permutation(len(Y)); tr, te = idx[::2], idx[1::2]
def fit(X, Y):
    m, s = X.mean(0), X.std(0) + 1e-6; Z = np.c_[(X - m) / s, np.ones(len(X))]; w = np.zeros(Z.shape[1])
    for _ in range(4000): w -= .3 * (Z.T @ (1 / (1 + np.exp(-Z @ w)) - Y) / len(Y) + 1e-2 * np.r_[w[:-1], 0])
    return np.r_[w[:-1] / s, w[-1] - (w[:-1] * m / s).sum()]
w = fit(X[tr], Y[tr]); p = X[te] @ w[:-1] + w[-1]
print("held-out accuracy", ((p > 0) == Y[te]).mean(), "urdu", (p[Y[te] == 0] < 0).mean(), "english", (p[Y[te] == 1] > 0).mean(), "n", len(te))
w = fit(X, Y); json.dump([round(float(v), 3) for v in w], open(R + "langid.json", "w")); print(w.round(2))
