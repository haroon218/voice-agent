"""Teach the agent a company from its facts. Works for any business: one fact per line, optional "# Topic" headings.

  python scripts/learn.py myshop --company "My Shop" --company-ur "مائی شاپ" --facts facts.txt     new company
  python scripts/learn.py clinic                                                                     learn changed facts of an existing one

For each fact it writes a natural spoken answer and the ways callers may ask, checks the answer against the fact, and saves
config/answers/<id>.yaml. Only new or changed facts are learned again. Read the file before going live: these sentences are what callers hear.
Uses the running model server (scripts/llm.sh); --url points it at a stronger model for better wording."""
import argparse, asyncio, os, sys, time, yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent.llm import LLM; from voiceagent.kb import Knowledge, Embedder; from voiceagent.learn import learn_fact, learn_words
from voiceagent.text import is_urdu, numbers
A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
A.add_argument("id"); A.add_argument("--company"); A.add_argument("--company-ur"); A.add_argument("--facts"); A.add_argument("--voice", default="sana", choices=("sana", "hina", "omar")); A.add_argument("--number", default="")
A.add_argument("--name", default="Sana"); A.add_argument("--name-ur", default="ثنا"); A.add_argument("--url", default="http://127.0.0.1:8090"); A.add_argument("--again", action="store_true", help="learn every fact again")


def new(a):
    if not (a.company and a.facts): sys.exit(f"No company called {a.id}. To create it, give --company and --facts.")
    ur = a.company_ur or a.company; man = a.voice == "omar"
    if man and a.name == "Sana": a.name, a.name_ur = "Omar", "عمر"
    open(f"{R}/config/knowledge/{a.id}.md", "w", encoding="utf8").write(open(a.facts, encoding="utf8").read())
    c = dict(id=a.id, tenant=a.id, numbers=[a.number] if a.number else [], company=dict(ur=ur, en=a.company), persona=dict(name=dict(ur=a.name_ur, en=a.name), gender="male" if man else "female"), languages=["ur", "en"], default_language="ur",
             voices=dict(ur=a.voice, en=a.voice), timezone="Asia/Karachi", knowledge=[f"config/knowledge/{a.id}.md"], transfer=dict(context="agents", extension="2000"),
             greeting=dict(ur=f"السلام علیکم، {ur} سے {a.name_ur} بات کر {'رہا' if man else 'رہی'} ہوں۔ جی بتائیں، میں آپ کی کیا مدد کر {'سکتا' if man else 'سکتی'} ہوں؟", en=f"Hello, this is {a.name} from {a.company}. How can I help you?"))
    yaml.safe_dump(c, open(f"{R}/config/agents/{a.id}.yaml", "w", encoding="utf8"), allow_unicode=True, sort_keys=False, width=1000)


async def main(a):
    f = f"{R}/config/agents/{a.id}.yaml"
    if not os.path.exists(f): new(a)
    c = yaml.safe_load(open(f, encoding="utf8")); kb = Knowledge([f"{R}/{p}" for p in c["knowledge"]]); out = f"{R}/config/answers/{a.id}.yaml"; os.makedirs(os.path.dirname(out), exist_ok=True)
    old = {o["fact"]: o for o in (yaml.safe_load(open(out, encoding="utf8")) or [])} if os.path.exists(out) and not a.again else {}
    llm = LLM(a.url); res = []; t = time.time(); todo = sum(old.get(x, {}).get("checked", 0) < 3 for _, x in kb.facts)
    print(f"{c['company']['en']}: {len(kb.facts)} facts, {todo} to learn", flush=True)
    for h, x in kb.facts:
        o = old.get(x) if old.get(x, {}).get("checked", 0) >= 3 else await learn_fact(llm, c["company"]["en"], h, x)
        if o is not old.get(x): print("-", x, "\n   ", o.get("ur") or f"NOT LEARNED ({o['failed']}); the live model will phrase it", flush=True)
        res.append(o); yaml.safe_dump(res + [v for k, v in old.items() if k in {y for _, y in kb.facts} and k not in {r["fact"] for r in res}], open(out + ".tmp", "w", encoding="utf8"), allow_unicode=True, sort_keys=False, width=1000); os.replace(out + ".tmp", out)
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
