"""Text handling for Urdu and English: spelling normalization, spoken numbers, speech-ready text."""
import re, unicodedata

U = ("صفر ایک دو تین چار پانچ چھ سات آٹھ نو دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس بیس اکیس بائیس تئیس چوبیس پچیس "
     "چھبیس ستائیس اٹھائیس انتیس تیس اکتیس بتیس تینتیس چونتیس پینتیس چھتیس سینتیس اڑتیس انتالیس چالیس اکتالیس بیالیس تینتالیس "
     "چوالیس پینتالیس چھیالیس سینتالیس اڑتالیس انچاس پچاس اکاون باون ترپن چون پچپن چھپن ستاون اٹھاون انسٹھ ساٹھ اکسٹھ باسٹھ تریسٹھ "
     "چونسٹھ پینسٹھ چھیاسٹھ سڑسٹھ اڑسٹھ انہتر ستر اکہتر بہتر تہتر چوہتر پچہتر چھہتر ستتر اٹھہتر اناسی اسی اکاسی بیاسی تراسی "
     "چوراسی پچاسی چھیاسی ستاسی اٹھاسی نواسی نوے اکانوے بانوے ترانوے چورانوے پچانوے چھیانوے ستانوے اٹھانوے ننانوے").split()
E1 = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
E10 = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
assert len(U) == 100

_MAP = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ۀ": "ہ", "ة": "ہ", "ۃ": "ہ", "أ": "ا", "إ": "ا", "ٱ": "ا", "ؤ": "و",
                      **{c: str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}, **{c: str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}})
_VAR = {"لئے": "لیے", "کئے": "کیے", "دیجئے": "دیجیے", "کیجئے": "کیجیے", "چاہئے": "چاہیے", "بتائیے": "بتائیے", "روپئے": "روپے", "روپیے": "روپے",
        "چھے": "چھ", "اپوائنٹمنٹ": "اپائنٹمنٹ", "اپوائنمنٹ": "اپائنٹمنٹ", "اپائنمنٹ": "اپائنٹمنٹ", "ڈاکٹرز": "ڈاکٹر", "گھنٹہ": "گھنٹے"}


def norm(s: str) -> str:
    """Spelling-normalized lower-case text without punctuation, for matching and scoring."""
    s = unicodedata.normalize("NFC", s).translate(_MAP).lower().replace("'", "")
    s = re.sub("[\u064b-\u065f\u0670\u0610-\u061a\u200b-\u200f\u0640]", "", s)
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    s = re.sub(r"[^\w\s]|_", " ", s)
    return " ".join(_VAR.get(w, w) for w in s.split())


def is_urdu(s): return bool(re.search("[\u0600-\u06ff]", s))


def latin_share(s):
    a = [c for c in s if c.isalpha()]
    return sum(c.isascii() for c in a) / len(a) if a else 0.0


def ur_num(n: int) -> str:
    if n < 100: return U[n]
    for size, name in ((10**9, "ارب"), (10**7, "کروڑ"), (10**5, "لاکھ"), (1000, "ہزار"), (100, "سو")):
        if n >= size:
            q, r = divmod(n, size)
            return f"{ur_num(q)} {name}" + (f" {ur_num(r)}" if r else "")


def en_num(n: int) -> str:
    if n < 20: return E1[n]
    if n < 100: return E10[n // 10] + (f" {E1[n % 10]}" if n % 10 else "")
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            q, r = divmod(n, size)
            return f"{en_num(q)} {name}" + (f" {en_num(r)}" if r else "")


# ---- spoken numbers -> digits (recognizer output, caller answers)
_W = {w: i for i, w in enumerate(U)}
_W.update({w: i for i, w in enumerate(E1)}); _W.update({w: i * 10 for i, w in enumerate(E10) if i > 1})
_W.update({"زیرو": 0, "ون": 1, "ٹو": 2, "تھری": 3, "فور": 4, "فائیو": 5, "سکس": 6, "سیون": 7, "ایٹ": 8, "نائن": 9, "چھہ": 6, "نوّے": 90, "oh": 0,
           "تئیس": 23, "تیئس": 23, "پچھتر": 75, "سترا": 17, "اکسٹھ": 61, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
           "chay": 6, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "bara": 12})
_M = {"سو": 100, "ہزار": 1000, "لاکھ": 10**5, "کروڑ": 10**7, "hundred": 100, "thousand": 1000, "lakh": 10**5, "million": 10**6, "hazar": 1000}
_REP = {"ڈبل": 2, "double": 2, "ٹرپل": 3, "triple": 3}


def numbers(s: str) -> list[int]:
    """All numbers in a text, written or spoken ("دو ہزار", "2,000", "two thousand" -> 2000)."""
    s = s.replace("ٹو ٹرک", "ٹرک").replace("ٹو وے", "وے")  # tow truck, two-way: not the number two
    out, total, cur, last = [], 0, None, None
    def flush():
        nonlocal total, cur, last
        if cur is not None or total: out.append(total + (cur or 0))
        total, cur, last = 0, None, None
    s = re.sub(r"\bاسی (?!ہزار|لاکھ|سو|روپے|فیصد|کلو|سال|منٹ|دن (?:کی|کے|میں|بعد))", "", norm(s))  # "اسی دن" is "the same day", not eighty
    s = re.sub(r"\bبہتر (?!ہزار|لاکھ|سو |روپے|فیصد|کلو|سال|منٹ|گھنٹ|دن)", "", s + " ")  # "better", hardly ever seventy-two
    for w in norm(s).split():
        if w.isdigit():
            if cur is not None and not (last == "m"): flush()
            cur, last = (cur or 0) + int(w) if last == "m" else int(w), "n"
        elif w in _W:
            v = _W[w]
            if last == "n" and not (cur is not None and cur % 100 >= 20 and cur % 10 == 0 and 0 < v < 10 and w.isascii()): flush()
            cur, last = (cur or 0) + v, "n"
        elif w in _M and (cur is not None or w not in ("سو",)):
            m = _M[w]; c = cur if cur is not None else 1
            if m == 100: cur = c * 100
            else: total, cur = total + c * m, None
            last = "m"
        elif w == "and" and last == "m": continue
        else: flush()
    flush()
    return out


def digits(s: str) -> str:
    """Digits read out one by one, in pairs, or with 'double' ("صفر تین سو" -> "0300")."""
    out, rep = "", 1
    toks = norm(s).split()
    for i, w in enumerate(toks):
        if w in _REP: rep = _REP[w]; continue
        if w.isdigit(): out += w * rep
        elif w in _W:
            v = _W[w]
            if w.isascii() and v and v % 10 == 0 and v >= 20 and i + 1 < len(toks) and 0 < _W.get(toks[i + 1], 0) < 10: v = str(v // 10)
            out += str(v) * rep
        elif w in ("سو", "hundred") and out: out += "00"
        elif w in ("ہزار", "thousand") and out: out += "000"
        rep = 1
    return out


# ---- text -> speakable text
LOAN = {k: v for k, v in (l.split("=") for l in """doctor=ڈاکٹر dr=ڈاکٹر clinic=کلینک appointment=اپائنٹمنٹ fee=فیس fees=فیس online=آن-لائن whatsapp=واٹس-ایپ email=ای-میل
website=ویب-سائٹ account=اکاؤنٹ balance=بیلنس number=نمبر mobile=موبائل phone=فون time=ٹائم road=روڈ mall=مال city=سٹی card=کارڈ credit=کریڈٹ debit=ڈیبٹ cash=کیش
delivery=ڈیلیوری order=آرڈر report=رپورٹ reports=رپورٹس test=ٹیسٹ lab=لیب x-ray=ایکسرے xray=ایکسرے ultrasound=الٹراساؤنڈ skin=اسکن heart=ہارٹ hospital=ہسپتال emergency=ایمرجنسی
parking=پارکنگ insurance=انشورنس please=پلیز ok=اوکے hello=ہیلو sms=ایس-ایم-ایس ecg=ای-سی-جی ac=اے-سی am=صبح pm=شام discount=ڈسکاؤنٹ office=آفس manager=مینیجر
agent=ایجنٹ bank=بینک transfer=ٹرانسفر booking=بکنگ sana=ثنا lahore=لاہور gulberg=گلبرگ branch=برانچ service=سروس customer=کسٹمر computer=کمپیوٹر internet=انٹرنیٹ voip=وی-او-آئی-پی ios=آئی-او-ایس webrtc=ویب-آر-ٹی-سی saas=ساس figma=فگما api=اے-پی-آئی apis=اے-پی-آئیز crm=سی-آر-ایم usa=یو-ایس-اے uae=یو-اے-ای pos=پی-او-ایس ebay=ای-بے""".split())}
LETTER = dict(zip("abcdefghijklmnopqrstuvwxyz", "اے بی سی ڈی ای ایف جی ایچ آئی جے کے ایل ایم این او پی کیو آر ایس ٹی یو وی ڈبلیو ایکس وائی زیڈ".split()))


def _spell(d, ur): return " ".join((U if ur else E1)[int(c)] for c in d if c.isdigit())


def _phone(d, ur):
    if re.match(r"\+", d) and re.search(r"[\s-]", d): return ("، " if ur else ", ").join(_spell(g, ur) for g in re.findall(r"\d+", d))  # written in groups: read the same groups
    d = re.sub(r"\D", "", d)
    groups = [d[:4], d[4:7], d[7:]] if len(d) == 11 else [d[i:i + 3] for i in range(0, len(d), 3)]
    return ("، " if ur else ", ").join(_spell(g, ur) for g in groups if g)


def _web(s, ur):
    """An email or web address as people say it."""
    if "@" not in s and not re.search(r"^(https?|www)|/|\.(com|org|net|pk|io|co|ai|edu|gov)\b", s, re.I): return s
    s = re.sub(r"^(https?://)?(www\.)?|/$", "", s)
    for a, u, e in (("@", "ایٹ", "at"), (".", "ڈاٹ", "dot"), ("/", "سلیش", "slash"), ("-", "ڈیش", "dash"), ("_", "انڈر سکور", "underscore")): s = s.replace(a, f" {u if ur else e} ")
    if ur: s = re.sub(r"[A-Za-z]+", lambda m: {"com": "کوم", "info": "انفو", "pk": "پی کے", "org": "آرگ", "net": "نیٹ", "contact": "کانٹیکٹ", "us": "اس", "careers": "کیریئرز", "www": "", "support": "سپورٹ", "sales": "سیلز", "services": "سروسز", "gmail": "جی میل"}.get(m[0].lower(), m[0]), s)
    return " " + s + " "


def _latin(w):
    """An English word inside Urdu: a known loan word in Urdu letters, capitals letter by letter, OpenAI as Open + AI. The rest is left for urdu.english()."""
    if w.lower() in LOAN: return LOAN[w.lower()].replace("-", " ")
    if re.search("-|[a-z][A-Z]", w): return " ".join(_latin(x) for x in re.sub(r"([a-z])([A-Z])", r"\1-\2", w).split("-") if x)
    return " ".join(LETTER[c.lower()] for c in w) if w.isupper() and len(w) < 6 else w


def speakable(s: str, lang: str, lexicon: dict | None = None) -> str:
    """Expand numbers, times, money and Latin words so the voice reads them naturally."""
    ur = lang == "ur"; num = ur_num if ur else en_num
    s = re.sub(r"(?:https?://)?(?:www\.)?(?:[\w.+-]+@)?(?:[A-Za-z][\w-]*\.)+[A-Za-z]{2,}(?:/(?:[\w./-]*[\w/])?)?", lambda m: _web(m[0], ur), s)
    s = re.sub(r"\+\d[\d\s()\-]{7,}\d", lambda m: (" پلس " if ur else " plus ") + _phone(m[0], ur) + " ", s)
    for k, v in (lexicon or {}).items():
        if re.search(r"[^\w\s.-]", k): s = s.replace(k, v)  # names with signs, like P@SHA, before anything splits them
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not "\u0300" <= c <= "\u036f") if re.search("[À-ž]", s) else s  # São -> Sao
    s = re.sub(r"\bNo\. ?(?=\d)", "نمبر " if ur else "Number ", s); s = re.sub(r"\b(\d)(?:st|nd|rd|th)\b", lambda m: ("فرسٹ سیکنڈ تھرڈ فورتھ ففتھ سکستھ سیونتھ ایٹتھ نائنتھ" if ur else "first second third fourth fifth sixth seventh eighth ninth").split()[int(m[1]) - 1] if m[1] != "0" else m[0], s)
    s = re.sub(r"(\d[\d,]*)\+", r"\1 سے زیادہ" if ur else r"more than \1", s); s = s.replace("&", " اور " if ur else " and ")
    s = re.sub(r"(?<![\d-])(\d{1,4}) ?[–-] ?(\d{1,4})(?![\d-])", lambda m: f"{m[1]} {'سے' if ur else 'to'} {m[2]}" if int(m[2]) > int(m[1]) else f"{m[1]} {m[2]}", s)
    s = s.translate(_MAP) if ur else s
    s = re.sub(r"[*_#`>\[\]{}|]", " ", s)
    s = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", s)
    s = re.sub(r"\+?\d[\d\-]{8,}\d", lambda m: " " + _phone(m[0], ur) + " ", s)
    s = re.sub(r"(?:rs\.?|pkr)\s*(\d+)", r"\1 " + ("روپے" if ur else "rupees"), s, flags=re.I)
    def clock(m):
        h, mi, ap = int(m[1]), int(m[2] or 0), (m[3] or "").lower().replace(".", "")
        if not ur: return f" {en_num(h)}" + (f" {en_num(mi)}" if mi else "") + (f" {' '.join(ap)}" if ap else (" o'clock" if not mi else "")) + " "
        if not ap and h > 12: h, ap = h - 12, "pm"
        part = {"am": "صبح ", "pm": "دوپہر " if h in (12, 1, 2, 3) else "شام " if h < 8 else "رات "}.get(ap, "")
        if mi == 30 and h not in (1, 2): t = f"ساڑھے {ur_num(h)}"
        elif mi == 30: t = {1: "ڈیڑھ", 2: "ڈھائی"}[h]
        elif mi == 15: t = f"سوا {ur_num(h)}"
        else: t = ur_num(h) + (f" بج کر {ur_num(mi)} منٹ" if mi else "")
        return f" {part}{t} "
    s = re.sub(r"\b(\d{1,2}):(\d{2})\s*([ap]\.?m\.?)?", clock, s, flags=re.I)
    s = re.sub(r"\b(\d{1,2})()\s*([ap]\.?m\b\.?)", clock, s, flags=re.I)
    s = re.sub(r"(\d+)\s*%", lambda m: num(int(m[1])) + (" فیصد" if ur else " percent"), s)
    s = re.sub(r"(\d+)\.(\d+)", lambda m: f"{num(int(m[1]))} {'اعشاریہ' if ur else 'point'} {_spell(m[2], ur)}", s)
    s = re.sub(r"\d+", lambda m: f" {_spell(m[0], ur) if m[0][0] == '0' and len(m[0]) > 1 or len(m[0]) > 9 else num(int(m[0]))} ", s)
    if ur:
        s = s.replace("۔", ". ").replace("-", " ")
        s = re.sub(r"(?<=[A-Za-z])/(?=[A-Za-z])", " ", s); s = re.sub(r"[A-Za-z][A-Za-z\-]*", lambda m: _latin(m[0]), s)
        s = s.replace(". ", "۔ ")
    for k, v in (lexicon or {}).items():
        s = re.sub(rf"(?<![\w\u0600-\u06ff]){re.escape(k)}(?![\w\u0600-\u06ff])", v, s, flags=re.I)
    return re.sub(r"\s+([،۔؟,.?!])", r"\1", re.sub(r"\s+", " ", s)).strip()


CLAUSE = re.compile(r"(.+?[۔؟!?]|.+?[.](?=\s)|.{18,}?[،,;:](?=\s))", re.S)


def split_clause(buf: str):
    """(first complete clause or None, rest) for speaking while the model still writes."""
    m = CLAUSE.match(buf)
    if m and re.search(r"\b(Dr|Mr|Mrs|Ms|Rs|No)\.$", m[1]): return None, buf
    return (m[1].strip(), buf[m.end():]) if m else (None, buf)
