"""Exact parsers for the details that must never be guessed: dates, times, phone numbers, choices, yes and no."""
import re, datetime as dt
from rapidfuzz import fuzz
from .text import norm, numbers, digits, ur_num, en_num

DAYS = [("پیر", "سوموار", "monday", "mon", "منڈے", "munde", "munday", "peer", "somwar"), ("منگل", "tuesday", "tue", "ٹیوزڈے", "mangal"), ("بدھ", "wednesday", "wed", "وینزڈے", "budh"), ("جمعرات", "thursday", "thu", "تھرسڈے", "jumerat", "jumairat"),
        ("جمعہ", "جمعے", "جمہ", "جمے", "friday", "fri", "فرائیڈے", "juma", "jumma"), ("ہفتہ", "ہفتے", "saturday", "sat", "سیٹرڈے", "hafta", "hafte"), ("اتوار", "sunday", "sun", "سنڈے", "itwar")]
UD, ED = ["پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ", "اتوار"], ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MON = [("جنوری", "january", "jan"), ("فروری", "february", "feb"), ("مارچ", "march"), ("اپریل", "april"), ("مئی", "may"), ("جون", "june"), ("جولائی", "july"), ("اگست", "august"), ("ستمبر", "september"), ("اکتوبر", "october"), ("نومبر", "november"), ("دسمبر", "december")]
YES = set("ہاں جی جیہاں بالکل ٹھیک درست صحیح کردیں کر_دیں کردو ضرور yes yeah yep ok okay sure correct right confirm haan han ji bilkul theek sahi done please یس اوکے ہانجی".split())
NO = set("نہیں نہ نا غلط no nope not wrong nahi nahin nai cancel نو".split())
_f = lambda w, s, th=88: any(fuzz.ratio(w, x) >= th for x in s) if len(w) > 3 else w in s


def date(s, today, asked=False):
    w = norm(s).split(); t = " ".join(w)
    if re.search(r"day after tomorrow|پرسوں|parson", t): return today + dt.timedelta(2)
    for m, names in enumerate(MON, 1):
        for i, x in enumerate(w):
            if x in names:
                n = [k for k in numbers(" ".join(w[max(0, i - 2):i + 3])) if 1 <= k <= 31]
                if n:
                    try: d = dt.date(today.year, m, n[0])
                    except ValueError: return None
                    return d if d >= today else dt.date(today.year + 1, m, n[0])
    for i, x in enumerate(w):
        for k, names in enumerate(DAYS):
            if x in names or (len(x) > 4 and any(len(n) > 4 and fuzz.ratio(x, n) >= 86 for n in names)):
                if x in ("ہفتے", "hafte") and i and w[i - 1] in ("اگلے", "agle", "ایک", "دو"): continue
                return today + dt.timedelta(((k - today.weekday() - 1) % 7) + 1)
    if re.search(r"\b(کل|tomorrow|kal)\b", t): return today + dt.timedelta(1)
    if re.search(r"\b(آج|اج|today|aaj)\b", t): return today
    m = re.search(r"(\w+) تاریخ|(\d+)(?:st|nd|rd|th)\b", t)
    if m:
        n = numbers(m[1] or m[2])
        if n and 1 <= n[0] <= 31:
            for add in range(0, 62):
                d = today + dt.timedelta(add)
                if d.day == n[0]: return d
    return None


def time_(s, bare=False, lo=9, hi=20):
    """bare=True accepts a lone number, for answers to 'what time?'."""
    raw = s.lower().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")); t = norm(s); h = mi = None
    m = re.search(r"\b(\d{1,2})[:.](\d{2})\b", raw)
    if m: h, mi = int(m[1]), int(m[2])
    if h is None:
        if re.search("ڈیڑھ|dedh|dairh", t): h, mi = 1, 30
        elif re.search("ڈھائی|dhai", t): h, mi = 2, 30
        else:
            m = re.search(r"(ساڑھے|سوا|پونے|half past|quarter past|quarter to|saadhe|sarhe|sawa|paune)\s+(.+)", t)
            if m:
                n = numbers(m[2])
                if n:
                    k = m[1]; h = n[0]; mi = 30 if k in ("ساڑھے", "half past", "saadhe", "sarhe") else 15 if k in ("سوا", "quarter past", "sawa") else 45
                    if k in ("پونے", "quarter to", "paune"): h -= 1
    if h is None:
        m = re.search(r"(\S+(?:\s+\S+)?)\s+(?:بجے|بجکر|بج|baje|bajay|o ?clock|am|pm|a m|p m)\b", t) or re.search(r"(?:\bat|شام|صبح|دوپہر|رات|shaam|subah|morning|evening)\s+(\S+(?:\s+\S+)?)", t)
        n = numbers(m[1]) if m else numbers(t) if bare else []
        n = [k for k in n if k <= 23]
        if n:
            h, mi = n[-1] if m and "بج" in m[0] else n[0], 0
            k = re.search(r"بج کر (.+?) منٹ", t)
            if k and numbers(k[1]): mi = numbers(k[1])[0]
            e = numbers(m[1]) if m else numbers(t)
            if re.search(r"[a-z]", t) and len(e) == 2 and e[1] in (15, 30, 45): h, mi = e
    if h is None and re.search("morning|evening|afternoon|tonight", t):
        n = [k for k in numbers(re.sub(r"\d+(?:st|nd|rd|th)", "", t)) if k <= 59]
        if n and n[0] <= 12: h, mi = n[0], n[1] if len(n) > 1 and n[1] in (15, 30, 45) else 0
    if h is None or h > 23: return None
    pm = re.search(r"\b(?:شام|رات|دوپہر|سہ پہر)\b|\bpm\b|\bp m\b|p\.m|evening|afternoon|shaam|sham|dopahar|raat", raw + " " + t)
    am = re.search(r"\bصبح\b|\bam\b|\ba m\b|a\.m|morning|subah", raw + " " + t)
    if h < 12 and pm: h += 12
    elif h < 12 and not am and h < lo: h += 12
    if h == 24: h = 12
    return f"{h:02d}:{mi:02d}"


def phone(s):
    d = digits(s)
    if d.startswith("92") and len(d) == 12: d = "0" + d[2:]
    if len(d) == 10 and d[0] == "3": d = "0" + d
    return d if re.fullmatch(r"0\d{9,10}|(?!0|92)\d{10,14}", d) else None  # Pakistani, or with another country's code


def choice(s, options):
    w = norm(s).split(); best = (0, None, 0)
    for o in options:
        for a in [o["value"], *o.get("match", [])]:
            a = norm(a); k = len(a.split())
            for i in range(len(w) - k + 1):
                r = fuzz.ratio(a, " ".join(w[i:i + k])); r = r if len(a) > 3 or r == 100 else 0
                if r > best[0]: best = (r, o["value"], len(a))
    return best[1] if best[0] >= 80 or best[0] >= 74 and best[2] >= 6 else None


NAME = [r"(?:میرا|مریض کا|اپنا)?\s*نام\s+(?:ہے\s+)?(.+?)(?:\s+(?:ہے|ہوں|ہیں)\b|$)", r"(?:میں|جی میں)\s+(.+?)\s+(?:بول رہا|بول رہی|بات کر)", r"(?:my name is|name is|this is|i am|i m|im|mera naam|naam)\s+(.+?)(?:\s+(?:hai|speaking|here)\b|$)"]
STOP = set("جی ہاں ہیلو اچھا بس ہے ہوں yes ok my the is uh um اور تو وہ یہ".split())


def name(s, asked=False):
    t = norm(s)
    for p in NAME:
        m = re.search(p, t)
        if m: t = m[1]; break
    else:
        if not asked: return None
    w = [x for x in t.split() if x not in STOP]
    if not 1 <= len(w) <= 4 or any(x in YES | NO for x in w) or numbers(t) or re.search("کیا|کتن|کب|کہاں|what|how|when|چاہ|want|question|سوال", t): return None
    return " ".join(x.capitalize() if x.isascii() else x for x in w)


def yes_no(s):
    w = norm(s).split(); t = " ".join(w)
    if re.search(r"ٹھیک نہیں|نہیں ٹھیک|درست نہیں|صحیح نہیں|not (right|correct)|غلط", t): return False
    if any(x in NO for x in w[:3]) and not re.search("کوئی مسئلہ نہیں|no problem", t): return False
    if any(x in YES for x in w[:4]) or re.search(r"(کر|کروا) (دیں|دو|دیجیے|دیجئے)$|book it|go ahead|کنفرم", t): return True
    return None


def say_date(d: dt.date, lang, today):
    if d == today: return "آج" if lang == "ur" else "today"
    if lang == "ur": return ("کل " if (d - today).days == 1 else "") + f"{UD[d.weekday()]} {ur_num(d.day)} {MON[d.month - 1][0]}"
    return ("tomorrow, " if (d - today).days == 1 else "") + f"{ED[d.weekday()]} {MON[d.month - 1][1].capitalize()} {en_num(d.day)}"


def say_time(t, lang):
    h, m = map(int, t.split(":")); s = f"{(h - 1) % 12 + 1}:{m:02d} {'am' if h < 12 else 'pm'}"
    return s + (" بجے" if lang == "ur" and m not in (15, 30) else "") if lang == "ur" else s.replace(":00", "")
