"""Ask a company's agent a file of questions: python tests/qa_file.py <company id> <questions.tsv> [part/parts]
Each line: question <tab> words the answer must contain (a|b|c), with UNKNOWN when "I don't know" is right (alone or as one of the choices)."""
import os, sys, asyncio, hashlib, time, re; R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent.llm import LLM; from voiceagent.kb import Embedder; from voiceagent.brain import *; from voiceagent.store import Store


async def main(id, file, part="1/1"):
    i, n = map(int, part.split("/")); l = LLM(); a = Agent(f"{R}/config/agents/{id}.yaml", Store(), l, Embedder(R + "/models/e5"), R); k = i - 1
    Q = [x.rstrip("\n").split("\t") for x in open(file, encoding="utf8") if "\t" in x][k::n]; ok = known = kok = 0; T = []; F = []
    f = f"qa-{id}-{hashlib.md5(a.system.encode()).hexdigest()[:8]}.bin"; t = time.time()
    if not await l.slot(k, "restore", f): await l.text([{"role": "system", "content": a.system}, {"role": "user", "content": "["}], slot=k, max_tokens=1, wait=600); await l.slot(k, "save", f)
    print(f"instructions and facts ready after {time.time() - t:.0f} s", flush=True)
    for q, want in Q:
        s, _ = a.start(f"q{time.time()}", "", slot=k); t = time.time(); first = None; out = []; un = False
        async for x in a.turn(s, q, "ur" if is_urdu(q) else "en"):
            if isinstance(x, Say) and x.key == "look": first = first or time.time() - t; continue
            if isinstance(x, Say): out.append(x.text); un |= x.key in ("unknown", "dontknow") or any(x.text in v for v in P["unknown"])
        t = time.time() - t; r = " ".join(out); hit = un if want == "UNKNOWN" else bool(re.search(want, r, re.I)) or un and "UNKNOWN" in want
        real = "UNKNOWN" not in want; known += real; kok += real and hit; ok += hit; T.append(t); print("ok   " if hit else "MISS ", f"{t:4.1f}s {q} => {r}", flush=True)
    T.sort(); print(f"TOTAL part {part}: {ok}/{len(Q)} right | known {kok}/{known} | should not be known or promised {ok - kok}/{len(Q) - known} | median {T[len(T) // 2]:.1f} s, slowest {T[-1]:.1f} s"); await l.close()
asyncio.run(main(*sys.argv[1:]))
