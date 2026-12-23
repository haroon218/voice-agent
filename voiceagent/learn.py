"""Learn a company from its list of facts: a natural spoken answer for each fact, plus the ways callers may ask for it.
Runs once, before any call, with a stronger model than the live one. Every answer is checked against its fact."""
import asyncio, difflib, re
from .text import numbers, norm, is_urdu

STYLE = """You prepare a phone agent (a warm, experienced Pakistani woman) for calls. For the given fact write:
UR: what she says when a caller asks about it, in everyday spoken Pakistani Urdu, Urdu script only
EN: the same in natural spoken English
Q: three different short questions callers would ask in Urdu whose answer is this fact, in the words ordinary people use
How real people talk on the phone:
- Start naturally when it fits: جی، جی ہاں، جی بالکل، دیکھیں، اچھا جی. Vary it; many answers need no opener.
- One to three short connected sentences: the answer first, then what else the fact says. Talk to the caller (آپ).
- Common English words as Pakistanis use them, in Urdu letters: ٹائم، ڈیلیوری، پیمنٹ، بکنگ، آرڈر، فیس، ڈسکاؤنٹ، ہوم سروس.
- Names of companies, products and technologies, and technical terms, stay in English letters exactly as in the fact (React, Google Cloud, VoIP, SEO). Everyday words stay in Urdu letters.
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
Q: کیا دوسرے بینک کا چیک جمع ہو جائے گا | میرے پاس الائیڈ بینک کا چیک ہے چلے گا | آپ کون سے چیک نہیں لیتے
Company: Soft Point
Fact: Online stores are built with WooCommerce or Magento, including payment gateway integration.
UR: آن لائن سٹور ہم WooCommerce یا Magento پر بناتے ہیں، اور ساتھ میں payment gateway بھی لگا دیتے ہیں۔
EN: We build online stores with WooCommerce or Magento, and we connect the payment gateway too.
Q: آن لائن سٹور کس پر بناتے ہیں | کیا سٹور میں پیمنٹ کا سسٹم بھی لگا دیں گے | مجھے آن لائن دکان بنوانی ہے"""
SPELL = {"MRI": "ایم آر آئی", "CT": "سی ٹی", "ECG": "ای سی جی", "WhatsApp": "واٹس ایپ", "AC": "اے سی", "CNIC": "شناختی کارڈ", "SMS": "ایس ایم ایس", "USB": "یو ایس بی", "PC": "پی سی", "CNG": "سی این جی", "CV": "سی وی", "UPS": "یو پی ایس", "CCTV": "سی سی ٹی وی", "SIM": "سم", "BP": "بی پی", "PTA": "پی ٹی اے", "ATM": "اے ٹی ایم", "BS": "بی ایس", "IVF": "آئی وی ایف", "IELTS": "آئلٹس", "CSS": "سی ایس ایس", "DHA": "ڈی ایچ اے", "UK": "یو کے", "kVA": "کے وی اے", "ml": "ایم ایل", "cc": "سی سی", "3D": "تھری ڈی", "am": "", "pm": ""}


FORM = 'root ::= "UR: " u "\\n" %s"Q: " q "| " q "| " q "\\n"\nu ::= ([^{}\\n*|] | "{" [A-H] "}"){8,330}\nq ::= [^A-Za-z\\n*|]{6,90}\ne ::= [^\\n*|]{4,330}'  # fixed layout
BOOKISH = re.compile("دستیاب|درکار|ادائیگی|مہیا|فراہم کی")


def nums(s): return set(numbers(s)) - {0, 1}


def problem(fact, ur, last=False):
    """Why an Urdu answer cannot be used, or an empty string."""
    if not is_urdu(ur) or len(ur) < 8: return "empty"
    own = {w.lower().rstrip("s") for w in re.findall("[A-Za-z]+", fact)}; new = [w for w in re.findall("[A-Za-z]+", ur) if w.lower().rstrip("s") not in own]
    if new: return f"English words that are not in the fact: {', '.join(new[:4])}"
    if len(re.findall("[A-Za-z]+", ur)) > 1.5 * len(re.findall("[\u0600-\u06ff]+", ur)): return "too much English: only names and technical terms in English letters"
    if re.search("[\u0900-\u0dff\u0400-\u04ff\u4e00-\u9fff]", ur): return "not in Urdu script"
    if BOOKISH.search(ur) and not last: return "used a book word: " + BOOKISH.search(ur)[0]
    a, b = nums(re.sub(r"\bdo\b", "", re.sub(r"([\d:]+) ?(am|pm|noon)", r"\1", fact), flags=re.I)), nums(ur)  # "do" is Roman Urdu for two
    a |= {int(x) for x in re.findall(r"\d+", fact)} | {int(x) * 100000 for x in re.findall(r"(\d+) million", fact)} | {int(x) * 10 for x in re.findall(r"(\d+) million", fact)}  # 5th, 70cc; 5 million is 50 lakh
    a |= {n for w, n in {"twice": 2, "double": 2, "both": 2, "half": 50, "free for life": 0}.items() if w in fact}
    if re.search(r"\bor\b", fact): a |= {2}  # "two ways: this or that"
    if b - a - {x % 12 for x in a} - {x * 100 for x in a}: return f"numbers added: {sorted(b - a)}"
    a = nums(re.sub(r"\bdo\b|\d+ million", "", re.sub(r"([\d:]+) ?(am|pm|noon)", r"\1", fact), flags=re.I))  # the fact's own numbers must all be said
    if a - b and len(a - b) > (1 if re.search("two|three|five|six|seven|eight|half|double|twice|both|million|\\d(cc|st|nd|rd|th)", fact) else 0): return f"numbers missing: {sorted(a - b)}"
    return ""


def parse(r):
    o = {k: (m[1].strip() if (m := re.search(rf"^{k}: *(.+)$", r, re.M)) else "") for k in ("UR", "EN", "Q")}
    for k, v in SPELL.items(): o["UR"] = re.sub(rf"(?<![A-Za-z]){k}(?![A-Za-z])", v, o["UR"])
    o["UR"] = tidy(o["UR"])
    return re.sub(r"(?<!چیک )(?<!بیک )(?<!پک )(?<!میک )(?<!سیٹ )(?<!اسٹارٹ )(?<!سٹارٹ )(?<!فالو )\bاپ\b(?! ?(گریڈ|ڈیٹ|لوڈ|ٹائم))", "آپ", re.sub(r" +", " ", o["UR"])), o["EN"], [q.strip(" ؟?۔") for q in o["Q"].split("|") if is_urdu(q)][:4]


def tidy(ur):
    """Drop a closing question the fact cannot support ("which time do you want?"): the agent should answer, not interview."""
    import zlib; ur = re.sub(r"(چیک|بیک|پک|سیٹ|میک|سٹارٹ|اسٹارٹ|فالو) آپ(?= )", r"\1 اپ", ur)
    ur = re.sub(r"شام (کے )?(?=(8|9|10|11|آٹھ|نو|دس|گیارہ) بجے)", r"رات \1", ur)  # nobody says "ten in the evening"
    ur = re.sub(r"\bکا (?=\d+ روپے (لگتے|لگیں))", "کے ", ur); ur = ur.replace("قبول کرتے ہیں", "لے لیتے ہیں").replace("قبول کرتی ہیں", "لے لیتی ہیں").replace("قبول نہیں کرتے", "نہیں لیتے")
    if zlib.crc32(ur.encode()) % 2: ur = re.sub("^(جی|دیکھیں)، ", "", ur)  # half the answers start straight away: a "ji" every time sounds like a machine
    parts = re.findall(r"[^۔؟]+[۔؟]?", ur); return "".join(parts[:-1]).strip() if len(parts) > 1 and parts[-1].strip().endswith("؟") else ur


CONTACT = re.compile(r"(?:https?://|www\.)\S*[\w/]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\+\d[\d\s()-]{7,}\d|(?<!\d)0\d[\d-]{8,}\d")


async def learn_fact(llm, company, head, fact, english=True, base=0):
    """Emails, web addresses and phone numbers are set aside, so that the model cannot change a single letter of them."""
    keep = list(dict.fromkeys(CONTACT.findall(fact))); f = fact
    for i, k in enumerate(keep): f = f.replace(k, "{%s}" % "ABCDEFGH"[i % 8])
    o = await _learn_fact(llm, company, head, f, english, len(keep), base); o["fact"] = fact
    for k in ("ur", "en"):
        for i, x in enumerate(keep): o[k] = re.sub(r"\{\s*%s\s*\}" % "ABCDEFGH"[i % 8], x, o[k]) if k in o else None
        if o.get(k) is None: o.pop(k, None)
    return o


async def _learn_fact(llm, company, head, fact, english, slots, base):
    """english=False: the fact is already good spoken English. The model needs two slots, so that neither prompt is read twice."""
    why = ""; style = STYLE if english else re.sub(r"^EN: .*\n", "", STYLE, flags=re.M)
    for t in range(3):
        r = await llm.text([{"role": "system", "content": style}, {"role": "user", "content": f"Company: {company}\n{'Topic: ' + head + chr(10) if head else ''}Fact: {fact}{chr(10) + 'Your last try was wrong (' + why + '). Fix it.' if why else ''}"}], grammar=FORM % ('"EN: " e "\\n" ' if english else ""), max_tokens=330, temperature=0.2 + 0.25 * t, wait=240, slot=base)
        ur, en, qs = parse(r); hold = ["{%s}" % c for c in "ABCDEFGH"[:slots]]; plain = lambda x: re.sub(r"\{\s*[A-H]\s*\}", "", x); why = problem(plain(fact), plain(ur), t == 2) or next((f"{h} is missing: write it exactly like that" for h in hold if h not in ur), "")
        if english and not why and any(h not in en for h in hold): en = fact
        if not why:
            v = await llm.text([{"role": "user", "content": f"Fact: {fact}\nReply: {ur}\nDoes the reply state anything that the fact does not say, or contradict it? Polite words and rewording are fine. Answer YES or NO."}], grammar='root ::= "YES" | "NO"', max_tokens=3, wait=240, slot=base + 1)
            if v.startswith("NO"): return {"fact": fact, "ur": ur, "en": en if nums(en) <= nums(fact) | {x % 12 for x in nums(fact)} and en else fact, "questions": qs, "checked": 3}
            why = "it added or changed something"
    return {"fact": fact, "en": fact, "questions": [], "checked": 0, "failed": why}


async def english_questions(llm, company, head, fact, slot=0):
    """Three short questions a caller would ask in English. With them most English questions are answered at once, without the language model."""
    r = await llm.text([{"role": "system", "content": "You help a company's phone agent. Write three different short questions that callers would say in English on the phone and that this one fact answers completely. Everyday spoken words, 4 to 12 words each. Name the thing asked about, never only \"it\" or \"this service\". Speak to the company as \"you\": never say its name. Do not put the answer in the question. One question per line."},
                        {"role": "user", "content": f"Company: {company}\n{'Topic: ' + head + chr(10) if head else ''}Fact: {fact}"}], slot=slot, grammar='root ::= q "\\n" q "\\n" q "\\n"\nq ::= [A-Z] [^\\n?]{8,90} "?"', max_tokens=90, wait=120)
    out = []
    for q in r.split("\n"):
        if len(q.split()) >= 3 and not re.search(r"\b(this|these|that) (service|company|fact|product)\b|\bthe fact\b", q, re.I) and norm(q) not in map(norm, out): out.append(q.strip())
    return out


def read_document(path):
    """Plain text of a .txt, .md, .csv, .html, .docx or .pdf file."""
    import html, zipfile; e = path.lower().rsplit(".", 1)[-1]
    if e == "docx":
        x = zipfile.ZipFile(path).read("word/document.xml").decode("utf8"); return html.unescape(re.sub("<[^>]+>", "", re.sub(r"</w:p>|<w:br/>", "\n", re.sub(r"</w:tc>", " | ", x))))
    if e == "pdf":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)
    t = open(path, encoding="utf-8-sig").read()
    if e in ("html", "htm"): t = html.unescape(re.sub("<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>|</(p|li|h\d|tr|div)>|<br ?/?>", "\n", t)))
    return t


SPLIT = """You turn a company's document into a list of facts for its phone agent. Output only lines of these two kinds:
# Topic
- one fact
Rules: Simple English, also when the document is in Urdu or Roman Urdu. One fact per line, 5 to 30 words, understandable alone: name the thing, never "it" or "this". Copy every number, price, name, time and condition exactly. Keep things that go together together (a price with its condition). Include what is NOT offered. If the document says something is not known, keep whom to ask instead. In a price list or table, one line for each item. A list of short items (features, tools, names) becomes one or two facts, not one each. Question and answer pairs: write the answer as a fact. Skip slogans, greetings and repeated text. Add nothing that is not in the document, and never write what the document does not mention. In Urdu, "چھٹی 12 بجے ہوتی ہے" means it closes at 12 pm. Say each thing once. After the last fact output END."""


RULES = re.compile(r"(agent|assistant|bot) (rules|instructions)|how to use this|rules for the (agent|assistant)|instructions for", re.I)


def tidy_document(text):
    """Take out what no caller should hear: links to the page itself, and the company's rules for the agent. Returns (text, rules)."""
    text = re.sub(r"(?m)^\W*(Page|Source|Read more|All services|Learn more):? *https?://\S+.*$", "", text); L = text.split("\n"); out, rules, on = [], [], False
    for i, x in enumerate(L):
        bullet = re.match(r"\s*([*•-]|\d+[.)])\s", x)
        if not bullet and len(x) < 90 and RULES.search(x): on = True; continue
        if on and bullet: rules.append(re.sub(r"^\s*([*•-]|\d+[.)])\s*", "", x).strip()); continue
        if on and x.strip(): on = not rules or False
        if on and x.strip(): rules.append(x.strip()); continue
        out.append(x)
    return "\n".join(out), rules


def simple(t):
    """Already a list with one short English fact per line?"""
    L = [x.strip() for x in t.split("\n") if x.strip() and not x.strip().startswith("#")]
    return bool(L) and all(len(x) <= 220 and not is_urdu(x) and len(re.findall(r"[.!?]\s+[A-Z]", x)) < 2 and len(x.split()) > 2 and "|" not in x and not x.endswith(("?", ":")) for x in L)


def join_lists(lines):
    """"A is a client", "B is a client", ... said thirty times becomes a few facts that name them all. Lines with numbers stay single."""
    out, i = [], 0
    while i < len(lines):
        best = (1, None)
        for back in (False, True):  # lines that begin alike, or end alike
            w = lines[i].rstrip(".").split()[::-1 if back else 1]
            for n in range(len(w) - 1, 2, -1):
                j = i
                while j < len(lines) and lines[j][0] == "-" and not re.search(r"\d{2}", lines[j]) and lines[j].rstrip(".").split()[::-1 if back else 1][:n] == w[:n] and len(lines[j].split()) > n: j += 1
                if j - i >= 4 and j - i > best[0]: best = (j - i, (back, n))
        if best[1] is None: out.append(lines[i]); i += 1; continue
        back, n = best[1]; rows = [x[2:].rstrip(".").split() for x in lines[i:i + best[0]]]; i += best[0]; n -= not back  # the dash counted as a word
        same = " ".join(rows[0][-n:] if back else rows[0][:n]); items = [" ".join(r[:-n] if back else r[n:]) for r in rows]; cur = []
        for x in items + [None]:
            if cur and (x is None or len("; ".join(cur + [x])) > 170): out.append(f"- {', '.join(cur)}: each {same}." if back else f"- {same} {'; '.join(cur)}."); cur = []
            cur.append(x)
    return out


async def to_facts(llm, text, say=print):
    """Any document as a list of facts. Returns the lines and the numbers of the document that no fact contains."""
    if simple(text): return text, []
    text = re.sub(r"\n\s*\n(?=\s*([*•-]|\d+[.)])\s)", "\n", text); parts, cur = [], ""  # a list stays with the line above it
    for x in re.split(r"\n\s*\n|(?<=\n)(?=#)", text):  # whole paragraphs, about 1500 characters at a time
        for y in ([x] if len(x) < 1800 else re.findall(r"(?s).{1,1500}(?:\n|[.۔!?](?=\s)|$)", x)):
            if cur and len(cur) + len(y) > 1500: parts.append(cur); cur = ""
            cur += y.strip() + "\n\n"
    parts += [cur] if cur.strip() else []; out = []; seen = set(); lost = []
    digits = lambda t: {n for n in re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d)", "", t))}
    for i, x in enumerate(parts):
        say(f"reading part {i + 1} of {len(parts)}"); have = digits(x) | {str(n) for n in numbers(x)}; best = None
        for t in range(2):
            L, r = [], ""; gen = llm.stream([{"role": "system", "content": SPLIT}, {"role": "user", "content": "Document:\n" + x}], grammar='root ::= line+ "END"\nline ::= ("# " | "- ") [^\\n]{3,260} "\\n"', max_tokens=200 + len(x), temperature=0.3 * t, wait=300, slot=0)
            async for d in gen:
                r += d
                while "\n" in r:
                    l, r = r.split("\n", 1); L.append(l.strip())
                f = [l for l in L if l[0] == "-"]  # a model that has nothing left to say repeats itself or lists what is missing: stop there
                if f and (re.search("document does not|not (mention|specif)", f[-1]) or any(difflib.SequenceMatcher(None, f[-1].lower(), y.lower()).ratio() > 0.93 and digits(y) == digits(f[-1]) for y in f[:-1])): L = L[:len(L) - 1 - L[::-1].index(f[-1])]; break
            await gen.aclose(); good = [l for l in L if l[0] == "#" or all(n in have or str(int(n) - 12) in have or str(int(n) + 12) in have for n in digits(l))]  # a number the document lacks: drop that line
            good = [l for i, l in enumerate(good) if l[0] == "-" or i + 1 < len(good) and good[i + 1][0] == "-"]  # no empty headings
            miss = digits(x) - digits("\n".join(good)) - {str(n) for n in numbers("\n".join(good))}
            if best is None or len(miss) < len(best[1]): best = (good, miss)
            if not miss: break
        out += [l for l in best[0] if l[0] == "#" or not (l.lower() in seen or seen.add(l.lower()))]; lost += sorted(best[1])
    lost = [n for n in lost if not re.search(rf"(?m)^\s*{n}[.)]\s", text)]  # the numbering of a list is no fact
    return "\n".join(l if l[0] == "#" else l[2:] for l in join_lists(out)) + "\n", lost


async def learn_names(llm, text, path):
    """Web names run words together (techbridgeconsultancy): learn how to say them. Saved in config/lexicon.yaml."""
    import yaml; lex = yaml.safe_load(open(path, encoding="utf8")) or {}; new = {}
    for w in {x.lower() for m in CONTACT.findall(text) for x in re.findall(r"[A-Za-z]{9,}", re.sub("^https?", "", m.split("/contact")[0]))} - set(lex.get("en") or {}):
        r = await llm.text([{"role": "user", "content": f"Split this web name into its words with spaces, changing no letter: {w}"}], grammar="root ::= " + ' " "? '.join(f'"{c}"' for c in w), max_tokens=40, wait=240, slot=0)
        u = await llm.text([{"role": "user", "content": f"Write these English words in Urdu letters as they sound, words separated by spaces: {r}"}], grammar='root ::= [\u0621-\u06d3 ]{4,60} "\\n"', max_tokens=40, wait=240, slot=0)
        if " " in r: new[w] = (r, u.strip())
    for w, (e, u) in new.items(): lex["en"] = {**(lex.get("en") or {}), w: e}; lex["ur"] = {**(lex.get("ur") or {}), w: u}
    if new: yaml.safe_dump(lex, open(path, "w", encoding="utf8"), allow_unicode=True)
    return new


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
