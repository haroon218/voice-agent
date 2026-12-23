"""Learn a company from its list of facts: a natural spoken answer for each fact, plus the ways callers may ask for it.
Runs once, before any call, with a stronger model than the live one. Every answer is checked against its fact."""
import asyncio, re
from .text import numbers, norm, is_urdu

STYLE = """You prepare a phone agent (a warm, experienced Pakistani woman) for calls. For the given fact write:
UR: what she says when a caller asks about it, in everyday spoken Pakistani Urdu, Urdu script only
EN: the same in natural spoken English
Q: three different short questions callers would ask in Urdu whose answer is this fact, in the words ordinary people use
How real people talk on the phone:
- Start naturally when it fits: جی، جی ہاں، جی بالکل، دیکھیں، اچھا جی. Vary it; many answers need no opener.
- One to three short connected sentences: the answer first, then what else the fact says. Talk to the caller (آپ).
- Common English words as Pakistanis use them, in Urdu letters: ٹائم، ڈیلیوری، پیمنٹ، بکنگ، آرڈر، فیس، ڈسکاؤنٹ، ہوم سروس.
- No book words: not دستیاب (say مل جائے گا), not موجود ہے (say ہے), not درکار (say چاہیے), not ادائیگی (say پیمنٹ), not قیمت X روپے ہے (say X روپے کا ہے / X روپے لگتے ہیں).
- Right grammar: فیس ہوتی ہے، ٹائم ہوتا ہے، رپورٹ مل جاتی ہے; ہم for the company.
- Keep every number as digits and every condition. Say only what the fact says: no added offers, advice, promises or reasons.
- If the fact says something is not offered, begin with a soft no: معذرت / نہیں جی.
Example
Company: Sana Fabrics
Fact: Home delivery is free above 3000 rupees; otherwise it costs 200 rupees.
UR: دیکھیں، اگر آپ کا آرڈر 3000 روپے سے اوپر کا ہے تو ڈیلیوری بالکل فری ہے۔ اس سے کم ہو تو 200 روپے لگتے ہیں۔
EN: Delivery is free if your order is above 3000 rupees. Below that, it's 200 rupees.
Q: ڈیلیوری کے کتنے پیسے لگتے ہیں | کیا گھر تک فری پہنچا دیتے ہیں | ایک ہزار کا سامان منگواؤں تو ڈیلیوری فری ہو گی
Company: City Bank
Fact: Cheques from other banks are not accepted.
UR: معذرت، دوسرے بینک کا چیک تو ہم نہیں لیتے۔
EN: I'm sorry, we don't take cheques from other banks.
Q: کیا دوسرے بینک کا چیک جمع ہو جائے گا | میرے پاس الائیڈ بینک کا چیک ہے چلے گا | آپ کون سے چیک نہیں لیتے"""
SPELL = {"MRI": "ایم آر آئی", "CT": "سی ٹی", "ECG": "ای سی جی", "WhatsApp": "واٹس ایپ", "AC": "اے سی", "CNIC": "شناختی کارڈ", "SMS": "ایس ایم ایس", "USB": "یو ایس بی", "PC": "پی سی", "CNG": "سی این جی", "CV": "سی وی", "UPS": "یو پی ایس", "CCTV": "سی سی ٹی وی", "SIM": "سم", "BP": "بی پی", "PTA": "پی ٹی اے", "ATM": "اے ٹی ایم", "BS": "بی ایس", "IVF": "آئی وی ایف", "IELTS": "آئلٹس", "CSS": "سی ایس ایس", "DHA": "ڈی ایچ اے", "UK": "یو کے", "kVA": "کے وی اے", "ml": "ایم ایل", "cc": "سی سی", "3D": "تھری ڈی", "am": "", "pm": ""}


FORM = 'root ::= "UR: " u "\\n" %s"Q: " q "| " q "| " q "\\n"\nu ::= [^A-Za-z\\n*|]{8,330}\nq ::= [^A-Za-z\\n*|]{6,90}\ne ::= [^\\n*|]{4,330}'  # fixed layout, Urdu letters only
BOOKISH = re.compile("دستیاب|درکار|ادائیگی|مہیا|فراہم کی")


def nums(s): return set(numbers(s)) - {0, 1}


def problem(fact, ur, last=False):
    """Why an Urdu answer cannot be used, or an empty string."""
    if not is_urdu(ur) or len(ur) < 8: return "empty"
    if re.search("[A-Za-z\u0900-\u0dff\u0400-\u04ff\u4e00-\u9fff]", ur): return "not in Urdu script"
    if BOOKISH.search(ur) and not last: return "used a book word: " + BOOKISH.search(ur)[0]
    a, b = nums(re.sub(r"\bdo\b", "", re.sub(r"([\d:]+) ?(am|pm|noon)", r"\1", fact), flags=re.I)), nums(ur)  # "do" is Roman Urdu for two
    a |= {int(x) for x in re.findall(r"\d+", fact)} | {int(x) * 100000 for x in re.findall(r"(\d+) million", fact)} | {int(x) * 10 for x in re.findall(r"(\d+) million", fact)}  # 5th, 70cc; 5 million is 50 lakh
    a |= {n for w, n in {"twice": 2, "double": 2, "both": 2, "half": 50, "free for life": 0}.items() if w in fact}
    if b - a - {x % 12 for x in a} - {x * 100 for x in a}: return f"numbers added: {sorted(b - a)}"
    a = nums(re.sub(r"\bdo\b|\d+ million", "", re.sub(r"([\d:]+) ?(am|pm|noon)", r"\1", fact), flags=re.I))  # the fact's own numbers must all be said
    if a - b and len(a - b) > (1 if re.search("two|three|five|six|seven|eight|half|double|twice|both|million|\\d(cc|st|nd|rd|th)", fact) else 0): return f"numbers missing: {sorted(a - b)}"
    return ""


def parse(r):
    o = {k: (m[1].strip() if (m := re.search(rf"^{k}: *(.+)$", r, re.M)) else "") for k in ("UR", "EN", "Q")}
    for k, v in SPELL.items(): o["UR"] = re.sub(rf"(?<![A-Za-z]){k}(?![A-Za-z])", v, o["UR"])
    o["UR"] = tidy(o["UR"])
    return re.sub(r"(?<!چیک )(?<!بیک )(?<!پک )(?<!میک )(?<!سیٹ )(?<!اسٹارٹ )(?<!سٹارٹ )\bاپ\b", "آپ", re.sub(r" +", " ", o["UR"])), o["EN"], [q.strip(" ؟?۔") for q in o["Q"].split("|") if is_urdu(q)][:4]


def tidy(ur):
    """Drop a closing question the fact cannot support ("which time do you want?"): the agent should answer, not interview."""
    import zlib; ur = re.sub(r"(چیک|بیک|پک|سیٹ|میک|سٹارٹ|اسٹارٹ) آپ(?= )", r"\1 اپ", ur)
    if zlib.crc32(ur.encode()) % 2: ur = re.sub("^(جی|دیکھیں)، ", "", ur)  # half the answers start straight away: a "ji" every time sounds like a machine
    parts = re.findall(r"[^۔؟]+[۔؟]?", ur); return "".join(parts[:-1]).strip() if len(parts) > 1 and parts[-1].strip().endswith("؟") else ur


async def learn_fact(llm, company, head, fact, english=True):
    """english=False: the fact is already good spoken English. The model needs two slots, so that neither prompt is read twice."""
    why = ""; style = STYLE if english else re.sub(r"^EN: .*\n", "", STYLE, flags=re.M)
    for t in range(3):
        r = await llm.text([{"role": "system", "content": style}, {"role": "user", "content": f"Company: {company}\n{'Topic: ' + head + chr(10) if head else ''}Fact: {fact}{chr(10) + 'Your last try was wrong (' + why + '). Fix it.' if why else ''}"}], grammar=FORM % ('"EN: " e "\\n" ' if english else ""), max_tokens=330, temperature=0.2 + 0.25 * t, wait=240, slot=0)
        ur, en, qs = parse(r); why = problem(fact, ur, t == 2)
        if not why:
            v = await llm.text([{"role": "user", "content": f"Fact: {fact}\nReply: {ur}\nDoes the reply state anything that the fact does not say, or contradict it? Polite words and rewording are fine. Answer YES or NO."}], grammar='root ::= "YES" | "NO"', max_tokens=3, wait=240, slot=1)
            if v.startswith("NO"): return {"fact": fact, "ur": ur, "en": en if nums(en) <= nums(fact) | {x % 12 for x in nums(fact)} and en else fact, "questions": qs, "checked": 3}
            why = "it added or changed something"
    return {"fact": fact, "en": fact, "questions": [], "checked": 0, "failed": why}


async def learn_words(llm, texts, slot=-1):
    """Names and loan words the pronunciation dictionary lacks, spelled with their vowels in Hindi letters. Appends to config/ur2hi_learned.txt."""
    from . import urdu; from .text import speakable
    ws = urdu.unknown(" ".join(speakable(t, "ur") for t in texts)); got = {}
    for i in range(0, len(ws), 12):
        b = ws[i:i + 12]; g = "root ::= " + " ".join(f'"{w} = " h "\\n"' for w in b) + "\nh ::= [\u0900-\u097f]{1,24}"
        r = await llm.text([{"role": "user", "content": "These Urdu words are spoken in Pakistan; some are English words or names in Urdu letters. Write each in Hindi letters exactly as it is pronounced, with the right vowels.\nکمپیوٹر = कंप्यूटर\nمصنوعی = मसनूई\nلاہور = लाहौर\nWords: " + "، ".join(b)}], grammar=g, max_tokens=400, wait=240, slot=slot)
        got |= {l.split(" = ")[0]: l.split(" = ")[1].strip() for l in r.split("\n") if " = " in l}
    def bones(h):  # consonants only
        import unicodedata; h = unicodedata.normalize("NFD", h).translate({0x902: "न", 0x901: "", 0x93c: ""}); return re.sub("[^क-ह]", "", h).translate(str.maketrans("णञङषशथधखघभफठढछझय", "नननससतदकगबपटडचजइ")).replace("इ", "")
    import difflib; got = {k: v for k, v in got.items() if difflib.SequenceMatcher(None, bones(v), bones(urdu.guess(k))).ratio() >= 0.75}  # a changed consonant means it wrote another word
    if got: open(f"{urdu.R}/config/ur2hi_learned.txt", "a", encoding="utf8").write("".join(f"{k} {v}\n" for k, v in got.items() if v)); urdu.lexicon.cache_clear()
    return got
