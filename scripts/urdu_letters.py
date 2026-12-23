"""Do the Urdu spelling and the Hindi letters of a word agree? ok(urdu, hindi). Used to throw broken entries out of config/ur2hi.tsv."""
import re
U=dict(zip("بپتٹثجچحخدڈذرڑزژسشصضطظغفقکگلمنںہۃھۂءؤئ",["b","p","t","T","s","j","c","h","K","d","D","z","r","R","z","Z","s","S","s","z","t","z","G","f","q","k","g","l","m","n","~","h","h","H","h","","",""]))
H={"ब":"b","भ":"bH","प":"p","फ":"pH","फ़":"f","त":"t","थ":"tH","ट":"T","ठ":"TH","स":"s","ष":"S","श":"S","ज":"j","झ":"jH","ज़":"z","झ़":"Z","च":"c","छ":"cH","ह":"h","ः":"h","ख":"kH","ख़":"K","क":"k","क़":"q","द":"d","ध":"dH","ड":"D","ढ":"DH","ड़":"R","ढ़":"RH","र":"r","ृ":"r","ऋ":"r","ग":"g","ग़":"G","घ":"gH","ल":"l","म":"m","न":"n","ण":"n","ङ":"n","ञ":"n","ं":"~","ँ":"~"}
def su(w): return [U[c] for c in re.sub("[\u064b-\u0652\u0670]","",w) if U.get(c)]
def sh(h):
    h=h.replace("क्ष","कश"); out=[]
    for x in re.findall("[क-ह]़?|[ृऋंँः]",h):
        if x in "वय": continue
        for c in H.get(x,H.get(x[0],"?")): out.append(c)
    return out
E1={frozenset(p) for p in [("n","~"),("m","~"),("k","q"),("k","K"),("g","G"),("K","k"),("j","z"),("j","Z"),("z","Z"),("p","f"),("s","S"),("t","T"),("d","D"),("R","r"),("R","D"),("h","H"),("f","p"),("s","z"),("d","D"),("t","T"),("T","tH")]}
eq=lambda a,b:a==b or frozenset((a,b)) in E1
def ok(w,h):
    w=w.replace("ۓ","ئے")
    if h.count("व")>w.count("و")+w.count("ؤ") or h.count("य")>len(re.findall("[یئےہ]",w)): return False
    if w.endswith(("یں","وں","اں")): return bool(re.search("[ंँ]$",h)) and ok(w[:-2]+"ا",re.sub("[ािीुूेैोौइईएओउऊआय]*[ंँ]$","ा",h))
    a,b=su(w),sh(h); i=j=0
    while i<len(a) or j<len(b):
        if i<len(a) and j<len(b) and eq(a[i],b[j]): i+=1; j+=1; continue
        if j<len(b) and j and b[j]==b[j-1]: j+=1; continue            # doubled letter
        if i<len(a) and i and a[i]==a[i-1]: i+=1; continue
        if i<len(a) and a[i] in "hH~" and (i==len(a)-1 or a[i]!="h" or 1): i+=1; continue  # silent h, nasal
        if j<len(b) and b[j] in "~H" : j+=1; continue
        if j<len(b) and b[j]=="f" or (j<len(b) and b[j]=="p"): 
            if i<len(a) and a[i] in "pf": i+=1;j+=1;continue
        return False
    e=re.sub("[ंँ]$","",h)[-1]; l=re.sub("[ںء]$","",w)[-1:]
    if l=="ی": return e in "ीईािेएै" if w.endswith("یٰ") else e in "ीईिै"
    if l=="ے": return e in "ेएैय"
    if l in "ہۂ" and w[-2:-1] not in "اویآ": return e in "ाहआेए"
    if l=="ا": return e in "ाआयॉ"
    if l=="و": return e in "ोूओऊवौॉुउ"
    if l in U and U[l] not in ("","h") and e in "ीई": return False
    if l in U and U[l] not in ("","h") and e in "ाेोूैौ": return False
    return True
