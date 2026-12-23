"""Teach the agent any company from any knowledge: a text, Word, PDF or web page file in English or Urdu, or a list with one fact per line.

  python scripts/learn.py myshop --company "My Shop" --company-ur "مائی شاپ" --facts info.pdf      new company
  python scripts/learn.py clinic                                                                     learn changed facts of an existing one
  python scripts/learn.py myshop --facts new.docx prices.txt                                          replace what an existing one knows

A document is first turned into single facts in config/knowledge/<id>.md. Check that file: the agent knows only what is in it.
For each fact it writes a natural spoken answer and the ways callers may ask, checks the answer against the fact, and saves
config/answers/<id>.yaml. Only new or changed facts are learned again. Read the file before going live: these sentences are what callers hear.
Uses the running model server (scripts/llm.sh); --url points it at a stronger model for better wording."""
import argparse, asyncio, os, sys, time, yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent.llm import LLM; from voiceagent.kb import Knowledge, Embedder; from voiceagent.learn import learn_fact, english_questions, learn_words, learn_names, read_document, tidy_document, to_facts
from voiceagent.text import is_urdu, numbers
A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
A.add_argument("id"); A.add_argument("--company"); A.add_argument("--company-ur"); A.add_argument("--facts", nargs="+", help="one or more files"); A.add_argument("--voice", default="noor", choices=("noor", "bilal", "sana", "hina", "omar")); A.add_argument("--number", default="")
A.add_argument("--name", default="Sana"); A.add_argument("--name-ur", default="ثنا"); A.add_argument("--url", default="http://127.0.0.1:8090"); A.add_argument("--again", action="store_true", help="learn every fact again")


def new(a):
    if not (a.company and a.facts): sys.exit(f"No company called {a.id}. To create it, give --company and --facts.")
    ur = a.company_ur or a.company; man = a.voice in ("omar", "bilal")
    if man and a.name == "Sana": a.name, a.name_ur = "Omar", "عمر"
    c = dict(id=a.id, tenant=a.id, numbers=[a.number] if a.number else [], company=dict(ur=ur, en=a.company), persona=dict(name=dict(ur=a.name_ur, en=a.name), gender="male" if man else "female"), languages=["ur", "en"], default_language="ur",
             voices=dict(ur=a.voice, en={"noor": "sana", "bilal": "omar"}.get(a.voice, a.voice)), timezone="Asia/Karachi", knowledge=[f"config/knowledge/{a.id}.md"], transfer=dict(context="agents", extension="2000"),
             greeting=dict(ur=f"السلام علیکم، {ur} سے {a.name_ur} بات کر {'رہا' if man else 'رہی'} ہوں۔ جی بتائیں، میں آپ کی کیا مدد کر {'سکتا' if man else 'سکتی'} ہوں؟", en=f"Hello, this is {a.name} from {a.company}. How can I help you?"))
    yaml.safe_dump(c, open(f"{R}/config/agents/{a.id}.yaml", "w", encoding="utf8"), allow_unicode=True, sort_keys=False, width=1000)


async def main(a):
    f = f"{R}/config/agents/{a.id}.yaml"; llm = LLM(a.url)
    if not os.path.exists(f): new(a)
    if a.facts:
        t, rules = tidy_document("\n\n".join(read_document(x) for x in a.facts)); t, lost = await to_facts(llm, t); k = f"{R}/" + yaml.safe_load(open(f, encoding="utf8"))["knowledge"][0]
        if os.path.exists(k): os.replace(k, k + ".old")
        open(k, "w", encoding="utf8").write(t); print(f"Facts written to {k}. Please check them.")
        if rules: c = yaml.safe_load(open(f, encoding="utf8")); c["rules"] = rules; yaml.safe_dump(c, open(f, "w", encoding="utf8"), allow_unicode=True, sort_keys=False, width=1000); print(f"  {len(rules)} rules for the agent saved in {f}")
        if lost: print("  These numbers of the document are in no fact:", ", ".join(lost))
    c = yaml.safe_load(open(f, encoding="utf8")); kb = Knowledge([f"{R}/{p}" for p in c["knowledge"]]); out = f"{R}/config/answers/{a.id}.yaml"; os.makedirs(os.path.dirname(out), exist_ok=True)
    old = {o["fact"]: o for o in (yaml.safe_load(open(out, encoding="utf8")) or [])} if os.path.exists(out) and not a.again else {}
    res = []; t = time.time(); todo = sum(old.get(x, {}).get("checked", 0) < 3 for _, x in kb.facts)
    print(f"{c['company']['en']}: {len(kb.facts)} facts, {todo} to learn", flush=True)
    done = {}; todo = [(h, x) for h, x in kb.facts]
    async def work(base):  # every worker has two slots of the model server
        while todo:
            h, x = todo.pop(0); o = old.get(x) if old.get(x, {}).get("checked", 0) >= 3 else await learn_fact(llm, c["company"]["en"], h, x, base=base)
            if o is not old.get(x): print("-", x, "\n   ", o.get("ur") or f"NOT LEARNED ({o['failed']}); the live model will phrase it", flush=True)
            if "ur" in o and not any(q.isascii() for q in o["questions"]) and "asked" not in o: o["questions"] = o["questions"] + await english_questions(llm, c["company"]["en"], h, x, base); o["asked"] = "en"
            done[x] = o; keep = [done.get(y) or old.get(y) for _, y in kb.facts]
            yaml.safe_dump([k for k in keep if k], open(out + ".tmp", "w", encoding="utf8"), allow_unicode=True, sort_keys=False, width=1000); os.replace(out + ".tmp", out)
    await asyncio.gather(*(work(2 * i) for i in range(max(1, await llm.slots() // 2)))); res = [done[x] for _, x in kb.facts]
    nm = await learn_names(llm, " ".join(x for _, x in kb.facts), f"{R}/config/lexicon.yaml")
    if nm: print("\nWeb names, spoken as:", ", ".join(f"{k} = {e} / {u}" for k, (e, u) in nm.items()), "(config/lexicon.yaml)")
    w = await learn_words(llm, [o["ur"] for o in res if "ur" in o] + [c["greeting"]["ur"]])
    if w: print("\nNew words, spoken as:", ", ".join(f"{k} = {v}" for k, v in w.items()), "(correct them in config/ur2hi_learned.txt if one sounds wrong)")
    await llm.close(); kb.embed = Embedder(f"{R}/models/e5"); kb.add_answers(res); v = kb.embed(["passage: " + x for _, x in kb.facts])
    ok = tot = 0; mix = []
    for i, o in enumerate(res):  # does each prepared question lead back to its own fact?
        for q in o.get("questions", []):
            g = kb.search(q, 1)[0]; tot += 1; ok += g == i
            if g != i: mix.append(f'"{q}": meant for "{kb.facts[i][1]}", closest is "{kb.facts[g][1]}"')
    print(f"\nLearned {sum('ur' in o for o in res)} of {len(res)} facts in {time.time() - t:.0f} s. Prepared questions that find their own fact: {ok} of {tot}")
    for m in mix[:12]: print("  easily confused:", m)
    for i in range(len(res)):
        for j in range(i):
            if v[i] @ v[j] > 0.97 and set(numbers(kb.facts[i][1])) != set(numbers(kb.facts[j][1])): print(f"  check: do these two disagree?\n    {kb.facts[j][1]}\n    {kb.facts[i][1]}")
if __name__ == "__main__": asyncio.run(main(A.parse_args()))
