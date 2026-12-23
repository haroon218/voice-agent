"""Repeat the 200 recorded calls as text, exactly as the recognizer heard them: python tests/niches/replay.py [url] [1|2]
1 = businesses 1-100 (used while fixing), 2 = businesses 101-200 (only for checking). Much faster than real calls."""
import sys, os, json, asyncio, time, re
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = [R, os.path.dirname(os.path.abspath(__file__))]
import run_niches as N; from voiceagent.brain import Say, Transfer
async def main(url, half):
    D = json.load(open(R + "/data/niches.json")); X = {(r := json.loads(l))["id"]: r for l in open(R + "/data/live_calls.jsonl")}; al = list(N.niches()); al = al[:100] if half == 1 else al[100:]
    llm = N.LLM(url); emb = N.Embedder(R + "/models/e5"); st = N.Store(N.T + "/t.db"); res = []
    async def w(k):
        for n in al[k::2]:
            g = N.build(n, D[n["id"]], st, llm, emb); await llm.text([{"role": "system", "content": g.system}, {"role": "user", "content": "["}], slot=k, max_tokens=1, wait=180); s, _ = g.start(n["id"], "", slot=k)
            for x in X[n["id"]]["turns"]:
                h = x["heard"].split(" / ")[-1]
                if len(h) < 4: h = x["said"]
                out = []; t = time.time(); a = None; end = False
                async for y in g.turn(s, h, "ur" if N.is_urdu(h) else "en"):
                    if isinstance(y, Say) and y.key != "look": a = a or time.time() - t; out.append(y)
                    elif not isinstance(y, Say): end = True
                no = any(y.key == "unknown" for y in out); again = any(y.key == "unclear" for y in out); m = re.search(r"\[([\d,]+)\]", s.raw or ""); got = [int(i) - 1 for i in m[1].split(",")] if m else []
                ok = (no and x["want"] < 0) or (x["want"] in got and not no); wrong = not ok and not no and not again; res.append((x["want"] >= 0, ok, wrong, a or 0, again))
                if not ok: print("WRONG" if wrong else "asked again" if again else "declined", n["id"], h, "| wanted", n["facts"][x["want"]] if x["want"] >= 0 else "unknown", "|", " ".join(y.text for y in out)[:90], "ENDED" if end else "", flush=True)
                if end: break
    await asyncio.gather(w(0), w(1)); await llm.close(); K = [r for r in res if r[0]]; U = [r for r in res if not r[0]]; ts = sorted(r[3] for r in res)
    print(f"half {half}: known {sum(r[1] for r in K)}/{len(K)}, asked to repeat {sum(r[4] for r in K)}, wrong {sum(r[2] for r in K)} | unknown declined {sum(r[1] for r in U)}/{len(U)}, asked to repeat {sum(r[4] for r in U)}, wrong {sum(r[2] for r in U)} | median {ts[len(ts) // 2]:.2f} s, p90 {ts[int(len(ts) * .9)]:.2f} s")
if __name__ == "__main__": asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8090", int(sys.argv[2]) if len(sys.argv) > 2 else 1))
