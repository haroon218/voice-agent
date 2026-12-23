"""Learn pronunciation from real speakers, step 1: write down the sounds in every recording (about 0.1 x real time per core).
Needs torch, transformers, soundfile, soxr, pyarrow. Put the parquet files of khawajaaliarshad/common-voice-urdu-processed (CC0) in <folder>/cv and make <folder>/lp.
python scripts/learn_from_speech_hear.py <folder> <part> <parts>"""
import torch,sys,time,io,os,numpy as np,soundfile as sf,soxr,pyarrow.parquet as pq,json,pickle
torch.set_num_threads(1); S,k,n=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
from transformers import AutoModelForCTC
M=AutoModelForCTC.from_pretrained('Harveenchadha/vakyansh-wav2vec2-hindi-him-4200').eval()
j=0
for f in ('validation','train','test'):
    out=[]
    for x in (r for b in pq.ParquetFile(f'{S}/cv/{f}-00000-of-00001.parquet').iter_batches(64) for r in b.to_pylist()):
        j+=1
        if j%n!=k: continue
        try:
            a,r=sf.read(io.BytesIO(x['audio']['bytes']),dtype='float32'); a=a if a.ndim==1 else a.mean(1); a=soxr.resample(a,r,16000) if r!=16000 else a
            if not 0.8*16000<len(a)<15*16000: continue
            a=(a-a.mean())/(a.std()+1e-7)
            with torch.inference_mode(): y=M(torch.tensor(a)[None]).logits[0].log_softmax(-1).half().numpy()
            out.append((x['sentence'],x['client_id'][:12],x['down_votes'],y))
        except Exception as e: print(repr(e)[:80],flush=True)
        if len(out)%200==0: print(f,k,len(out),flush=True)
    pickle.dump(out,open(f'{S}/lp/{f}_{k}.pkl','wb'))
print('DONE',k,flush=True)
