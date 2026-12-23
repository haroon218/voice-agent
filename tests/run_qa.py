"""Score answers: python tests/run_qa.py clinic|isp [url]. Checks route, required facts, and any ungrounded number."""
import sys, os, asyncio, re, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent.brain import *; from voiceagent.store import Store; from voiceagent.llm import LLM; from voiceagent.text import *
async def main(which, url):
    llm = LLM(url); st = Store(); from voiceagent.kb import Embedder; a = Agent(f"{R}/config/agents/{which.rstrip("0123456789")}.yaml", st, llm, (lambda t, c=[]: (c or c.append(Embedder(R + "/models/e5")) or c)[0](t)), root=R); a.now = lambda: dt.datetime(2026, 12, 22, 11, 0, tzinfo=a.tz)
    for i in (0, 1): await llm.text([{"role": "system", "content": a.system}, {"role": "user", "content": "["}], slot=i, max_tokens=1, wait=120)
    allnum = set().union(*a.kb.nums) | {1}; res = {}; T = []; sem = asyncio.Semaphore(2)
    async def one(i, q, want):
        async with sem:
            s, _ = a.start(f"c{i}", ""); lang = "ur" if is_urdu(q) or re.search(r"\b(ka|kya|hai|ki|ke|konsa|kitni)\b", q) else "en"
            t0 = time.time(); acts = []; first = None
            async for x in a.turn(s, q, lang):
                first = first or time.time() - t0; acts.append(x)
            T.append(first or 9); says = " ".join(x.text for x in acts if isinstance(x, Say) and x.key != "look"); keys = {x.key for x in acts if isinstance(x, Say)}
            if s.form: got = "T:" + s.form["tool"]
            elif "nobook" in keys: got = "T:my/cancel"
            elif any(isinstance(x, Transfer) for x in acts): got = "H"
            elif any(isinstance(x, Hangup) for x in acts): got = "B"
            elif "unknown" in keys: got = "U"
            elif "unclear" in keys: got = "?"
            else: got = "A" if s.topics else "C"
            ok = False
            for w in re.split(r"/(?=[A-Z](?::|$|/))", want):
                if w.startswith("T:"): ok |= got == w or got == "T:my/cancel" and w[2:].split("_")[0] in ("my", "cancel")
                elif w.startswith("A:"):
                    n = norm(says); N = set(numbers(says)) | {int(x) for x in re.findall(r"\d+", says)}
                    ok |= got == "A" and all(any((int(k) in N) if k.isdigit() else norm(k) in n for k in part.split("/")) for part in w[2:].split("&"))
                else: ok |= got == w
            bad = [x for x in numbers(says) if x not in allnum and x not in numbers(q)] if got == "A" else []
            res[i] = (want[0], ok, q, want, got, says, bad)
    rows = [l.rstrip("\n").split("\t") for l in open(f"{R}/tests/qa_{which}.tsv", encoding="utf8") if l.strip()]
    k = sys.argv[3] if len(sys.argv) > 3 else '0/1'; k, m = map(int, k.split('/')); rows = rows[k::m]
    await asyncio.gather(*(one(i, *r) for i, r in enumerate(rows))); await llm.close()
    for k, nm in (("A", "answers"), ("U", "unknown declined"), ("T", "tool chosen"), ("H", "human"), ("C", "chat"), ("B", "goodbye")):
        g = [r for r in res.values() if r[0] == k]
        if g: print(f"{nm}: {sum(r[1] for r in g)}/{len(g)}", end="  ")
    print(f"\nTOTAL {sum(r[1] for r in res.values())}/{len(res)} = {sum(r[1] for r in res.values())/len(res):.1%} | ungrounded numbers {sum(bool(r[6]) for r in res.values())} | first clause median {sorted(T)[len(T)//2]:.2f}s")
    for r in res.values():
        if not r[1] or r[6]: print("  X", r[2], "| want", r[3], "| got", r[4], "|", r[5][:130])
asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8090"))
