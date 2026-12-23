"""Urdu text to Hindi letters, which show every vowel, so a voice knows how each word sounds. Handles words spelled alike (میں: "I" or "in")."""
import os, re, functools
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = "آ-ےئؤأۂۃ\u0610-\u065f\u0670"
CONS = dict(zip("بپتٹثجچحخدڈذرڑزژسشصضطظغفقکگلمنںہۃ", ["ब", "प", "त", "ट", "स", "ज", "च", "ह", "ख़", "द", "ड", "ज़", "र", "ड़", "ज़", "ज़", "स", "श", "स", "ज़", "त", "ज़", "ग़", "फ़", "क़", "क", "ग", "ल", "म", "न", "ं", "ह", "त"]))
ASP = {"ब": "भ", "प": "फ", "त": "थ", "ट": "ठ", "ज": "झ", "च": "छ", "द": "ध", "ड": "ढ", "ड़": "ढ़", "क": "ख", "ग": "घ"}


@functools.lru_cache(1)
def lexicon():
    d = {}
    for f in ("ur2hi.tsv", "ur2hi_learned.txt", "ur2hi_fixed.txt"):  # later files win
        if not os.path.exists(f"{R}/config/{f}"): continue
        for l in open(f"{R}/config/{f}", encoding="utf8"):
            if l.strip() and l[0] != "#": u, h = l.split(); d[u] = h
    return d


def unknown(text): return [w for w in dict.fromkeys(re.findall("[آ-ےئؤأۂۃ]+", text)) if len(w) > 2 and w not in lexicon() and not w.endswith(("اوں", "اؤں"))]


def guess(w):
    """A word nobody listed: read consonants as written, و ی ا as long vowels."""
    out = []; n = len(w); vowel = True
    for i, c in enumerate(w):
        last = i == n - 1
        if c in "اآ": out.append(("आ" if c == "آ" or n < 3 else "अ") if i == 0 else "ा" if not vowel else "आ"); vowel = True
        elif c in "ع": out.append("अ" if i == 0 else "ा" if not vowel else ""); vowel = True
        elif c == "ھ" and out and out[-1] in ASP: out[-1] = ASP[out[-1]]
        elif c == "ئ" and i + 1 < n and w[i + 1] in "یے" and i + 2 < n: continue  # ائی is one long vowel
        elif c in "وؤ": out.append("व" if i == 0 or (not last and w[i + 1] in "اآیے") else "ो" if not vowel else "व" if w[i - 1] == "ا" else "ओ"); vowel = not out[-1] == "व"
        elif c in "یئ" and not last: out.append("य" if i == 0 or w[i + 1] in "اآو" else "ी" if not vowel else "इ"); vowel = out[-1] != "य"
        elif c in "یے": out.append({"ی": "ी", "ے": "े"}[c] if not vowel else {"ی": "ई", "ے": "ए"}[c]); vowel = True
        elif c in "ہۂ" and last and not vowel: out.append("ा"); vowel = True
        elif c in CONS: out.append(CONS[c]); vowel = False
    return "".join(out)


COMMON = {"گیا", "گئی", "گئے", "والا", "والی", "والے", "نامہ", "خانہ", "دار", "گاہ", "کیا", "ہوں", "رہا", "رہی", "رہے"}
def word(w):
    d = lexicon(); w = w.replace("ۓ", "ئے")
    if w in d: return d[w]
    b = re.sub("[\u0610-\u061a\u064b-\u065f\u0670]", "", w)
    if b in d: return d[b]
    if len(b) > 3 and b[-3:] in ("اوں", "اؤں"): return re.sub("ा$|$", "", word(b[:-2]), count=1).rstrip("ा") + "ाऊँ"  # جاؤں، بتاؤں
    for a, h in (("وں", "ों"), ("یں", "ें"), ("ز", "ज़")):  # plural of a listed word
        if b.endswith(a) and len(b) > 4 and b[:-len(a)] in d and not re.search("[ािीुूेैोौंँ]$", d[b[:-len(a)]]): return d[b[:-len(a)]] + h
    for k in range(len(b) - 3, 2, -1):  # two listed words written as one
        if len(b) > 6 and b[:k] in d and b[k:] in COMMON: return d[b[:k]] + d[b[k:]]
    return guess(b)


I_NEXT = {"نے", "آپ", "اپنی", "اپنا", "اپنے", "ابھی", "خود", "ہوں", "یہ", "بھی", "ثنا", "تو"}
def to_hindi(text):
    out = []
    for cl in re.split(r"([۔،؟!.,?;؛:\n]+)", text):
        if not re.search(r"\w", cl): out.append(cl.replace("۔", ".").replace("،", ",").replace("؟", "?").replace("؛", ",").strip() + " "); continue
        w = cl.split(); r = []
        for i, x in enumerate(w):
            nx = w[i + 1] if i + 1 < len(w) else ""; pv = w[i - 1] if i else ""
            if not re.match(f"[{W}]", x): r.append(x); continue
            if x == "میں": h = "मैं" if nx == "نے" or (not pv or pv in ("کہ", "کیا", "جی", "اور", "تو", "لیکن", "اگر", "جب", "پھر", "ہاں", "اب")) and (nx in I_NEXT or re.search("ہوں$|گی$|گا$|لوں|دوں|کروں|سکی$|سکا$", cl.strip()) or not pv) else "में"
            elif x == "کیا": h = "किया" if nx in ("گیا", "جا", "جاتا", "جائے", "ہے", "تھا", "کریں", "ہوا") and pv and pv not in ("تو", "کہ", "اور", "یہ", "وہ", "آپ", "جی", "کا", "نام", "پتہ", "نمبر", "وقت") else "क्या"
            elif x == "ان" and nx in ("کے", "کی", "کا", "سے", "میں", "کو", "پر"): h = "उन" if not nx == "میں" else "इन"
            elif x == "اس" and nx == "کا" and pv == "": h = "इस"
            else: h = word(x)
            r.append(h)
        out.append(" ".join(r) + " " if True else "")
    return re.sub(r"\s+([,.?!])", r"\1", re.sub(r"(?<=\S) (गा|गे|गी)(?=[ ,.?!]|$)", r"\1", re.sub(r" +", " ", "".join(out)))).strip()
