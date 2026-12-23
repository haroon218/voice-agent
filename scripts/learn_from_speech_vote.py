"""Step 2: line the sounds up with the sentences and count how people say each word. Lists the words where we differ, for a person to check
(the recognizer mishears too). Needs <folder>/vocab.json from Harveenchadha/vakyansh-wav2vec2-hindi-him-4200 (MIT).
python scripts/learn_from_speech_vote.py <folder>"""
import sys,pickle,json,re,collections,glob; S=sys.argv[1]; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from voiceagent.urdu import word; from rapidfuzz.distance import Levenshtein as L; import numpy as np
I=json.load(open(S+'/vocab.json')); I={i:c for c,i in I.items()}
def n(s):
    s=s.replace('़','').replace('ँ','ं'); s=re.sub('[ङञणनम]्(?=[क-ह])','ं',s)
    for a,b in (('यी','ई'),('ये','ए'),('ण','न'),('ष','श'),('्',''),('ॅ','े')): s=s.replace(a,b)
    return s
V=collections.defaultdict(collections.Counter); who=collections.defaultdict(lambda:collections.defaultdict(set)); clips=words=0
for f in sorted(glob.glob(S+'/lp/*.pkl')):
    for sent,cid,down,y in pickle.load(open(f,'rb')):
        y=y.argmax(-1).tolist(); h=''.join(I[i] for k,i in enumerate(y) if (k==0 or y[k-1]!=i) and len(I[i])==1).replace('|',' ').split()
        u=re.findall('[آ-ےئؤأۂۃۓ\u064b-\u0652\u0670]+',sent); 
        if not u or not h: continue
        U=[n(word(w)) for w in u]; H=[n(x) for x in h]; c=np.zeros((len(U)+1,len(H)+1)); c[:,0]=np.arange(len(U)+1)*.8; c[0]=np.arange(len(H)+1)*.8; b={}
        for i in range(1,len(U)+1):
            for j in range(1,len(H)+1):
                o=[(c[i-1,j-1]+L.normalized_distance(U[i-1],H[j-1]),0),(c[i-1,j]+.8,1),(c[i,j-1]+.8,2)]; c[i,j],b[i,j]=min(o)
        if c[-1,-1]/len(U)>.45: continue      # badly heard clip
        clips+=1; i,j=len(U),len(H)
        while i and j:
            k=b[i,j]
            if k==0:
                if L.normalized_distance(U[i-1],H[j-1])<.7: V[u[i-1]][h[j-1]]+=1; who[u[i-1]][H[j-1]].add(cid); words+=1
                i-=1;j-=1
            elif k==1: i-=1
            else: j-=1
print('clips used',clips,'words heard',words,'different words',len(V)); json.dump(V,open(S+'/votes.json','w'),ensure_ascii=False)
agree=tot=0; bad=[]
for w,c in V.items():
    g=collections.Counter()
    for x,k in c.items(): g[n(x)]+=k
    N=sum(g.values()); o=n(word(w)); t,k=g.most_common(1)[0]
    if N>=4:
        tot+=1; agree+=t==o
        if t!=o and k/N>=.4 and g[o]/N<=.25 and len(who[w][t])>=2: bad.append((N,w,word(w),max((x for x in c if n(x)==t),key=c.get),round(k/N,2),round(g[o]/N,2)))
print('words heard 4+ times',tot,'our sound = most common real sound',f'{agree/max(tot,1):.1%}','to review',len(bad)); bad.sort(reverse=True)
json.dump(bad,open(S+'/bad.json','w'),ensure_ascii=False); print(' '.join(f"{w}:{a}>{h}({N},{p},{q})" for N,w,a,h,p,q in bad[:260]))
