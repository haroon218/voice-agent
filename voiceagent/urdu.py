"""Urdu text to Hindi letters, which show every vowel, so a voice knows how each word sounds. Handles words spelled alike (میں: "I" or "in")."""
import os, re, functools
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = "آ-ےئؤأۂۃ\u0610-\u065f\u0670"
CONS = dict(zip("بپتٹثجچحخدڈذرڑزژسشصضطظغفقکگلمنںہۃ", ["ब", "प", "त", "ट", "स", "ज", "च", "ह", "ख़", "द", "ड", "ज़", "र", "ड़", "ज़", "ज़", "स", "श", "स", "ज़", "त", "ज़", "ग़", "फ़", "क़", "क", "ग", "ल", "म", "न", "ं", "ह", "त"]))
ASP = {"ब": "भ", "प": "फ", "त": "थ", "ट": "ठ", "ज": "झ", "च": "छ", "द": "ध", "ड": "ढ", "ड़": "ढ़", "क": "ख", "ग": "घ"}


@functools.lru_cache(1)
def lexicon():
    d = {}
    for f in ("ur2hi.tsv", "ur2hi_learned.txt", "ur2hi_fixed.txt", "ur2hi_core.txt"):  # later files win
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
GLUE = ("گیا", "گئی", "گئے", "گا", "گی", "گے", "جائے", "جاتا", "جاتی", "رہا", "رہی", "رہے", "دیا", "دیں", "دی", "لیا", "لی", "لیں", "سکتا", "سکتی", "سکتے")
def word(w):
    d = lexicon(); w = w.replace("ۓ", "ئے").translate({0x64a: "ی", 0x643: "ک", 0x647: "ہ", 0x649: "ی"})  # Arabic keyboards
    for a in ("ہو", "کر", "جا"):  # ہوگیا، کردیا، کررہے: two words written as one
        if w[:2] == a and w[2:] in GLUE and w[2:] in d and w not in ("ہوگا", "ہوگی", "ہوگے", "جالی"): return d[a] + " " + d[w[2:]]
    if w in d: return d[w].replace("-", " ")
    b = re.sub("[\u0610-\u061a\u064b-\u065f\u0670]", "", w)
    if b in d: return d[b]
    if len(b) > 3 and b[-3:] in ("اوں", "اؤں"): return re.sub("ा$|$", "", word(b[:-2]), count=1).rstrip("ा") + "ाऊँ"  # جاؤں، بتاؤں
    for a, h in (("وں", "ों"), ("یں", "ें"), ("ز", "ज़")):  # plural of a listed word
        if b.endswith(a) and len(b) > 4 and b[:-len(a)] in d and not re.search("[ािीुूेैोौंँ]$", d[b[:-len(a)]]): return d[b[:-len(a)]] + h
    for k in range(len(b) - 3, 2, -1):  # two listed words written as one
        if len(b) > 6 and b[:k] in d and b[k:] in COMMON and b[k:] in d: return d[b[:k]] + d[b[k:]]
    return guess(b)


IPA = [("tʃ", "च"), ("dʒ", "ज"), ("ɹ", "र"), ("ɾ", "ट"), ("ɡ", "ग"), ("g", "ग"), ("p", "प"), ("b", "ब"), ("t", "ट"), ("d", "ड"), ("k", "क"), ("f", "फ़"), ("v", "व"), ("w", "व"), ("θ", "थ"), ("ð", "द"), ("s", "स"), ("z", "ज़"), ("ʃ", "श"), ("ʒ", "ज़"), ("h", "ह"), ("m", "म"), ("n", "न"), ("ŋ", "ंग"), ("l", "ल"), ("j", "य"), ("r", "र"), ("ʔ", "")]
VOW = [("aɪə", "आय", "ाय"), ("aɪ", "आइ", "ाइ"), ("aʊ", "आउ", "ाउ"), ("eɪ", "ए", "े"), ("oʊ", "ओ", "ो"), ("ɔɪ", "ऑइ", "ॉइ"), ("iː", "ई", "ी"), ("uː", "ऊ", "ू"), ("ɑː", "आ", "ा"), ("ɔː", "ऑ", "ॉ"), ("ɜː", "अर", "र"), ("ɚ", "अर", "र"), ("əl", "अल", "ल"), ("i", "ई", "ी"), ("ɪ", "इ", "ि"), ("ᵻ", "इ", "ि"), ("ɛ", "ए", "े"), ("æ", "ऐ", "ै"), ("ʊ", "उ", "ु"), ("ʌ", "अ", ""), ("ə", "अ", ""), ("ɐ", "अ", ""), ("ɑ", "आ", "ा"), ("ɔ", "ऑ", "ॉ"), ("o", "ओ", "ो"), ("e", "ए", "े"), ("u", "ऊ", "ू"), ("a", "आ", "ा")]


@functools.lru_cache(4096)
def english(w):
    """An English word in Hindi letters, from its English pronunciation, spoken the Pakistani way (r is always heard)."""
    from piper_tts.phonemize_espeak import EspeakPhonemizer
    s = re.sub("[ˈˌ\u0329\u0303.]", "", "".join("".join(p) for p in EspeakPhonemizer().phonemize("en-us", w))).replace("ŋɡ", "ŋ").replace("ɹɹ", "ɹ").replace("ɚɹ", "ɚ"); out, open_ = "", True
    if "o" in w.lower() and "a" not in w.lower(): s = s.replace("ɑː", "ɔː").replace("ɑ", "ɔ")  # "shop" and "docker" with a British o, as in Pakistan
    if s.endswith("ə") and w[-1:].lower() == "a": s = s[:-1] + "ɑː"
    while s:
        for a, full, sign in VOW:
            if s.startswith(a): out += full if open_ else sign; open_ = not (a in ("ɚ", "ɜː", "əl")) and True; s = s[len(a):]; break
        else:
            for a, h in IPA:
                if s.startswith(a): out += h if open_ or h[:1] == "ं" or not out else "्" + h; s = s[len(a):]; open_ = False; break
            else: s = s[1:]
    return out


HI2UR = {"क": "ک", "ख": "کھ", "ग": "گ", "घ": "گھ", "ङ": "ن", "च": "چ", "छ": "چھ", "ज": "ج", "झ": "جھ", "ञ": "ن", "ट": "ٹ", "ठ": "ٹھ", "ड": "ڈ", "ढ": "ڈھ", "ण": "ن", "त": "ت", "थ": "تھ", "द": "د", "ध": "دھ", "न": "ن", "प": "پ", "फ": "پھ", "ब": "ب", "भ": "بھ", "म": "م", "य": "ی", "र": "ر", "ल": "ل", "व": "و", "श": "ش", "ष": "ش", "स": "س", "ह": "ہ",
         "ज़": "ز", "फ़": "ف", "ख़": "خ", "ग़": "غ", "क़": "ق", "ड़": "ڑ", "अ": "ا", "आ": "آ", "इ": "اِ", "ई": "ای", "उ": "اُ", "ऊ": "او", "ए": "ای", "ऐ": "ای", "ओ": "او", "औ": "او", "ऑ": "آ", "ा": "ا", "ि": "ِ", "ी": "ی", "ु": "ُ", "ू": "و", "े": "ی", "ै": "ی", "ो": "و", "ौ": "و", "ॉ": "ا", "ं": "ن", "ँ": "ں"}
def urdu_letters(w):
    """An English word in Urdu letters, for a voice that reads only those."""
    h = re.sub("(?<=[ािीुूेैोौॉअआइईउऊएऐओऔ])[इईएउऊओ]", lambda m: {"इ": "ئ", "ई": "ئی", "ए": "ئے", "उ": "ؤ", "ऊ": "ؤ", "ओ": "ؤ"}[m[0]], english(w)); x = "".join(HI2UR.get(c, c if c in "ئیےؤ" else "") for c in re.findall(".़?", h))
    return x[:-1] + "ے" if h[-1:] in "ेै" else x + "ی" if x[-1:] == "ئ" else x

JOIN = {"آپ", "ہم", "تم", "مجھ", "اس", "ان", "جس", "کس", "جن", "کن", "میں"}; POST = {"کا", "کی", "کے", "کو", "سے", "نے"}
I_NEXT = {"نے", "آپ", "اپنی", "اپنا", "اپنے", "ابھی", "خود", "ہوں", "یہ", "بھی", "ثنا", "تو"}
def to_hindi(text):
    out = []
    for cl in re.split(r"([۔،؟!.,?;؛:\n]+)", text):
        if not re.search(r"\w", cl): out.append(cl.replace("۔", ".").replace("،", ",").replace("؟", "?").replace("؛", ",").strip() + " "); continue
        w = cl.split(); r = []
        for i, x in enumerate(w):
            nx = w[i + 1] if i + 1 < len(w) else ""; pv = w[i - 1] if i else ""
            if re.search("[A-Za-z]", x): r.append(re.sub("[A-Za-z']+", lambda m: english(m[0]), x)); continue
            if not re.match(f"[{W}]", x): r.append(x); continue
            if x == "میں": h = "मैं" if nx == "نے" or (not pv or pv in ("کہ", "کیا", "جی", "اور", "تو", "لیکن", "اگر", "جب", "پھر", "ہاں", "اب")) and (nx in I_NEXT or re.search("ہوں$|گی$|گا$|لوں|دوں|کروں|سکی$|سکا$", cl.strip()) or not pv) else "में"
            elif x == "کیا": h = "किया" if nx in ("گیا", "جا", "جاتا", "جائے", "ہے", "تھا", "کریں", "ہوا") and pv and pv not in ("تو", "کہ", "اور", "یہ", "وہ", "آپ", "جی", "کا", "نام", "پتہ", "نمبر", "وقت") else "क्या"
            elif x == "ان" and nx in ("کے", "کی", "کا", "سے", "میں", "کو", "پر"): h = "उन" if not nx == "میں" else "इन"
            elif x == "اس" and nx == "کا" and pv == "": h = "इस"
            elif x == "ہوں" and nx in ("گے", "گی", "گا") and pv != "میں" and not (nx != "گے" and "میں" in w[:1]): h = "हों"  # ہوں گے: "will be", not "I am"
            elif x == "بیچ" and pv in ("کے", "درمیان"): h = "बीच"
            elif x == "رہیں" and nx in ("تھیں", "ہیں"): h = "रहीं"
            elif x == "السلام" and pv == "وعلیکم": h = "अस्सलाम"
            else: h = word(x)
            if r and pv in JOIN and x in POST and (pv != "میں" or x == "نے"): r[-1] += h; continue  # "آپ کا" is said, and written in Hindi, as one word
            r.append(h)
        out.append(" ".join(r) + " " if True else "")
    return re.sub(r"\s+([,.?!])", r"\1", re.sub(r"(?<=\S) (गा|गे|गी)(?=[ ,.?!]|$)", r"\1", re.sub(r" +", " ", "".join(out)))).strip()
