"""Learn every niche: python tests/niches/learn_all.py [url]. Resumable; writes data/niches.json."""
import sys, os, json, asyncio, time, glob
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, R)
from voiceagent.llm import LLM; from voiceagent.learn import learn_fact
P = R + "/data/niches.json"
def niches():
    for f in sorted(glob.glob(R + "/tests/niches/?.txt")):
        for l in open(f, encoding="utf8"):
            r = l.rstrip("\n").split("|"); yield dict(id=r[0], company=r[1], facts=r[2:7], known=[(int(x[0]) - 1, x[2:]) for x in r[7:9]], unknown=r[9])
async def main(url, par):
    llm = LLM(url); D = json.load(open(P)) if os.path.exists(P) else {}; sem = asyncio.Semaphore(par); t0 = time.time(); k = 0
    N = list(niches()); N = [n for i in range(4) for n in N[i::4]]  # mixed order, so an early stop still covers every kind
    async def one(n):
        nonlocal k
        async with sem:
            if n["id"] in D and len(D[n["id"]]) == 5: return
            D[n["id"]] = [await learn_fact(llm, n["company"], "", f, english=False) for f in n["facts"]]; k += 1
            json.dump(D, open(P + ".tmp", "w"), ensure_ascii=False); os.replace(P + ".tmp", P); print(len(D), n["id"], round((time.time() - t0) / k), "s each", flush=True)
    await asyncio.gather(*(one(n) for n in N)); await llm.close(); print("ALL LEARNED")
if __name__ == "__main__": asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8095", int(sys.argv[2]) if len(sys.argv) > 2 else 1))
