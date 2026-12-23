"""Ask 200 different businesses the 600 questions the learning step never saw. python tests/niches/run_niches.py [url] [part/parts]
Known questions must be answered from the right fact, unknown ones politely declined. Writes data/niche_results.jsonl (resumable)."""
import sys, os, json, asyncio, time, tempfile, yaml, re
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = [R, os.path.dirname(os.path.abspath(__file__))]
from learn_all import niches; from voiceagent.brain import Agent, Say; from voiceagent.store import Store; from voiceagent.llm import LLM; from voiceagent.kb import Embedder; from voiceagent.learn import tidy; from voiceagent.text import is_urdu
OUT = R + "/data/niche_results.jsonl"; T = tempfile.mkdtemp()


def build(n, cards, store, llm, emb):
    for d in ("config/agents", "config/answers", "config/knowledge"): os.makedirs(f"{T}/{d}", exist_ok=True)
    open(f"{T}/config/knowledge/{n['id']}.md", "w").write("\n".join(n["facts"])); yaml.safe_dump([{**o, "ur": tidy(o["ur"])} if "ur" in o else o for o in cards], open(f"{T}/config/answers/{n['id']}.yaml", "w"), allow_unicode=True)
    c = dict(id=n["id"], tenant=n["id"], company=dict(ur=n["company"], en=n["company"]), persona=dict(name=dict(ur="ثنا", en="Sana"), gender="female"), languages=["ur", "en"], knowledge=[f"config/knowledge/{n['id']}.md"], greeting=dict(ur="السلام علیکم", en="Hello")); f = f"{T}/config/agents/{n['id']}.yaml"
    yaml.safe_dump(c, open(f, "w"), allow_unicode=True); return Agent(f, store, llm, emb, T)


async def main(url, part):
    a, b = map(int, part.split("/")); D = json.load(open(R + "/data/niches.json")); store = Store(T + "/t.db"); llm = LLM(url); emb = Embedder(R + "/models/e5")
    seen = {(json.loads(l)["id"], json.loads(l)["q"]) for l in open(OUT)} if os.path.exists(OUT) else set(); N = list(niches()); N = [n for i in range(4) for n in N[i::4]]
    for n in N[a - 1::b]:
        if n["id"] not in D or len(D[n["id"]]) < 5: continue
        Q = [*n["known"], (-1, n["unknown"])]
        if all((n["id"], q) in seen for _, q in Q): continue
        g = build(n, D[n["id"]], store, llm, emb)
        await llm.text([{"role": "system", "content": g.system}, {"role": "user", "content": "["}], slot=a - 1, max_tokens=1, wait=180)  # the call engine has this ready before the caller speaks
        for k, (want, q) in enumerate(Q):
            s, _ = g.start(f"{n['id']}{k}", "", slot=a - 1); t = time.time(); first = None; out = []; l = "ur" if is_urdu(q) else "en"; inst = g.instant(s, q, l) is not None
            async for x in g.turn(s, q, l):
                if isinstance(x, Say) and x.key != "look": first = first or time.time() - t; out.append(x)
            m = re.search(r"\[([\d,]+)\]", s.raw or ""); got = [int(x) - 1 for x in m[1].split(",")] if m else []; no = any(x.key == "unknown" for x in out)
            ok = (no and want < 0) or (want in got and not no)
            open(OUT, "a").write(json.dumps(dict(id=n["id"], q=q, want=want, got=got, ok=ok, declined=no, instant=inst, ms=round((first or 0) * 1000), card=any(x.key.startswith("card") for x in out), reply=" ".join(x.text for x in out)), ensure_ascii=False) + "\n")
    await llm.close()


def report():
    X = [json.loads(l) for l in open(OUT)]; K = [x for x in X if x["want"] >= 0]; U = [x for x in X if x["want"] < 0]; p = lambda v, q: sorted(v)[int(q * (len(v) - 1))] if v else 0
    print(f"businesses {len({x['id'] for x in X})} | known: {sum(x['ok'] for x in K)}/{len(K)} right, {sum(x['declined'] for x in K)} wrongly declined, {sum(not x['ok'] and not x['declined'] for x in K)} wrong fact | unknown: {sum(x['ok'] for x in U)}/{len(U)} politely declined")
    i = [x["ms"] for x in X if x["instant"]]; o = [x["ms"] for x in X if not x["instant"]]; print(f"instant {len(i)} (median {p(i, .5)} ms) | model {len(o)} (median {p(o, .5)} ms, p95 {p(o, .95)} ms)")
    return X
if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        for x in report():
            if not x["ok"]: print(x["id"], "|", x["q"], "| want", x["want"], "got", x["got"], "| instant" if x["instant"] else "|", x["reply"][:110])
    else: asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8090", sys.argv[2] if len(sys.argv) > 2 else "1/1")); report()
