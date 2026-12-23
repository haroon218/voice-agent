"""Ask a company's agent questions as text: python tests/ask.py <company id> "question" "question" ..."""
import os, sys, asyncio,time; R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,R)
from voiceagent.llm import LLM; from voiceagent.kb import Embedder; from voiceagent.brain import *; from voiceagent.store import Store
async def m(id,Q):
    l=LLM(); a=Agent(f'{R}/config/agents/{id}.yaml',Store(),l,Embedder(R+'/models/e5'),R); await l.text([{"role":"system","content":a.system},{"role":"user","content":"["}],slot=0,max_tokens=1,wait=180); s,_=a.start('x','',slot=0)
    for q in Q:
        t=time.time(); f=None; o=[]
        async for x in a.turn(s,q,'ur' if is_urdu(q) else 'en'):
            f=f or time.time()-t; o.append(getattr(x,'text',type(x).__name__))
        print(f'{f:.2f}s',q,'=>',' '.join(o))
    await l.close()
asyncio.run(m(sys.argv[1],sys.argv[2:]))
