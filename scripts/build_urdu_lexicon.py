"""Build config/ur2hi.tsv: how each Urdu word sounds, written in Hindi letters (Urdu spelling leaves out short vowels).
python scripts/build_urdu_lexicon.py <hin.zip> <urd.zip> <wordfreq data dir>
Sources: AI4Bharat Aksharantar (CC licence, see its card) and wordfreq (CC BY-SA 4.0). A Hindi word matches an Urdu word when their
consonants and long vowels agree; the romanised spellings and how common the Hindi word is decide between candidates."""
import sys, json, zipfile, gzip, collections, math, re, unicodedata, os, msgpack
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UR = {**dict(zip("ثصس", "sss")), **dict(zip("ذضظز", "zzzz")), "ط": "t", "ت": "t", "ح": "h", "ہ": "h", "ھ": "H", "ق": "k", "ک": "k", "خ": "K", "غ": "g", "گ": "g", "ف": "P", "پ": "p", "ب": "b", "ج": "j", "چ": "c", "د": "d", "ڈ": "D", "ڑ": "R", "ر": "r", "ژ": "z", "ش": "S", "ٹ": "T", "ل": "l", "م": "m", "ن": "n", "ں": "n", "و": "v", "ی": "y", "ے": "y", "ئ": "y", "ا": "a", "آ": "a", "ع": "a", "ؤ": "v", "أ": "a", "ۂ": "h", "ۃ": "t"}
HI = {"क": "k", "क़": "k", "ख": "kH", "ख़": "K", "ग": "g", "ग़": "g", "घ": "gH", "ङ": "n", "च": "c", "छ": "cH", "ज": "j", "ज़": "z", "झ": "jH", "ञ": "n", "ट": "T", "ठ": "TH", "ड": "D", "ड़": "R", "ढ": "DH", "ढ़": "RH", "ण": "n", "त": "t", "थ": "tH", "द": "d", "ध": "dH", "न": "n", "प": "p", "फ": "pH", "फ़": "P", "ब": "b", "भ": "bH", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "S", "ष": "S", "स": "s", "ह": "h",
      "ा": "a", "ि": "", "ी": "y", "ु": "", "ू": "v", "े": "y", "ै": "y", "ो": "v", "ौ": "v", "ॉ": "a", "ृ": "r", "आ": "a", "अ": "a", "इ": "a", "ई": "ay", "उ": "a", "ऊ": "av", "ए": "ay", "ऐ": "ay", "ओ": "av", "औ": "av", "ऑ": "a", "ं": "n", "ँ": "n", "्": "", "़": ""}
def nf(s): return re.sub(r"([कखगजडढफ])़", lambda m: m[1] + "़", unicodedata.normalize("NFD", s))
def loose(k): return re.sub(r"(.)\1+", r"\1", k.replace("K", "kH").replace("P", "pH").replace("z", "j"))
def ukey(w):
    k = "".join(UR.get(c, "") for c in w); return k
def keys_ur(w):
    k = loose(ukey(w)); out = {k}
    if k.endswith("h"): out |= {k[:-1] + "a", k[:-1], k[:-1] + "y"}
    if "ع" in w[1:]: x = loose("".join("" if c == "ع" and i else UR.get(c, "") for i, c in enumerate(w))); out |= {x, x + "a" if False else x}
    if "ئ" in w: out |= {loose("".join("a" if c == "ئ" else UR.get(c, "") for c in w)), loose("".join("" if c == "ئ" else UR.get(c, "") for c in w)), loose("".join("ay" if c == "ئ" else UR.get(c, "") for c in w))}
    return out
def key_hi(w):
    k = ""; w = nf(w); i = 0
    while i < len(w):
        two = w[i:i + 2]
        if two in HI and len(two) == 2 and two[1] == "़": k += HI[two]; i += 2
        else: k += HI.get(w[i], "?"); i += 1
    return k
def skel(r): return re.sub(r"(.)\1+", r"\1", re.sub(r"ee|ii", "i", re.sub(r"oo|uu", "u", r.lower().replace("q", "k").replace("w", "v"))))
def freq(p):
    out = {}
    for i, b in enumerate(msgpack.unpackb(gzip.open(p).read(), raw=False)[1:]):
        for w in b: out[w] = -i / 100
    return out
def nukta(u, h):
    """Give the Hindi spelling the sounds the Urdu letters call for (z, f, kh, gh, q)."""
    h = nf(h)
    for us, plain, n in (("زذضظژ", "ज", "ज़"), ("ف", "फ", "फ़"), ("خ", "ख", "ख़"), ("غ", "ग", "ग़"), ("ق", "क", "क़")):
        base = {"ज": "ج", "फ": "پ", "ख": "ک", "ग": "گ", "क": "ک"}[plain]
        seq = [c for i, c in enumerate(u) if c in us or c == base and ((u[i + 1:i + 2] == "ھ") == (plain in "फख"))]
        it = iter(seq); h = re.sub(plain + "़?", lambda m: (lambda c: n if c in us and c else plain if c else m[0])(next(it, "")), h)
    return h
if __name__ == "__main__":
    fh, fu = freq(sys.argv[3] + "/small_hi.msgpack.gz"), freq(sys.argv[3] + "/small_ur.msgpack.gz"); by = collections.defaultdict(list); rom = collections.defaultdict(set); ur = collections.defaultdict(set)
    fh = {nf(k): v for k, v in fh.items()}
    for l in zipfile.ZipFile(sys.argv[1]).open("hin_train.json"):
        d = json.loads(l); h = nf(d["native word"])
        rom[h].add(skel(d["english word"]))
    for h in set(rom) | set(fh):
        if re.fullmatch("[\u0900-\u097f]+", h): by[loose(key_hi(h))].append(h)
    good = re.compile("[آ-ےئؤأ]+")
    for f in ("urd_train.json", "urd_valid.json", "urd_test.json"):
        for l in zipfile.ZipFile(sys.argv[2]).open(f):
            d = json.loads(l)
            if d["source"] != "AK-Uni" or d["native word"] in fu: ur[d["native word"]].add(skel(d["english word"]))
    n = 0; fixed = dict(l.split() for l in open(R + '/config/ur2hi_fixed.txt', encoding='utf8') if l.strip() and l[0] != '#')
    with open(R + "/config/ur2hi.tsv", "w", encoding="utf8") as o:
        for u in sorted(set(fu) | set(ur), key=lambda w: -fu.get(w, -99)):
            if not good.fullmatch(u) or u in fixed: continue
            c = {h for k in keys_ur(u) for h in by.get(k, [])}
            def score(h): return fh.get(h, -9) + (1.5 if rom[h] & ur.get(u, set()) else 0) - (0.7 if u.endswith("ی") and not re.search("[ीिईयेैइ]$", h) else 0) - (3 if u.endswith("ے") and not re.search("[ेैएयऐ]$", h) else 0) - (3 if u.endswith("ی") and re.search("[ेए]$", h) else 0) - (2 if (u[0] == "آ") != (h[0] == "आ") else 0) - (4 if "ئ" in u and not re.search("[ाेोीूिु][ीइईएऐय]|[कगल]ई|[िे]|[कगल]ए|य", h) else 0) - (4 if u.endswith("ئی") and not h.endswith("ई") else 0) - (4 if u.endswith("ئے") and not re.search("[एय]े?$", h) else 0) - (2.5 if u[-1] in "ہا" and re.search("[ेएिइो]$", h) else 0) - (1 if u.endswith("ں") and not re.search("[ंँ]$", h) else 0)
            c = sorted(c, key=score, reverse=True)
            if c and (score(c[0]) > -8.9): o.write(f"{u}\t{nukta(u, c[0])}\n"); n += 1
    print(n, "words")
