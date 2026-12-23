"""Write an Urdu word with its vowel marks, from how it sounds (Hindi letters), for a voice that reads Urdu. marks("علیکم", "अलैकुम") -> عَلَیکُم"""
import re, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from urdu_letters import U, H, eq
SIGN = {"ि": "ِ", "ु": "ُ", "ी": "ِی", "ू": "ُو", "े": "ی", "ै": "َی", "ो": "و", "ौ": "َو", "ा": "ا", "ॉ": "ا", "ॅ": "ی"}
FULL = {"अ": "اَ", "आ": "آ", "इ": "اِ", "ई": "ای", "उ": "اُ", "ऊ": "اُو", "ए": "اے", "ऐ": "اَی", "ओ": "او", "औ": "اَو", "ऑ": "آ"}
MID = {"अ": "َ", "आ": "ا", "इ": "ئِ", "ई": "ئی", "उ": "ؤُ", "ऊ": "ؤ", "ए": "ئے", "ऐ": "ئے", "ओ": "ؤ", "औ": "ؤ", "ऑ": "ا"}
C = {"ब": "ب", "भ": "بھ", "प": "پ", "फ": "پھ", "फ़": "ف", "त": "ت", "थ": "تھ", "ट": "ٹ", "ठ": "ٹھ", "स": "س", "ष": "ش", "श": "ش", "ज": "ج", "झ": "جھ", "ज़": "ز", "झ़": "ژ", "च": "چ", "छ": "چھ", "ह": "ہ", "ख": "کھ", "ख़": "خ", "क": "ک", "क़": "ق", "द": "د", "ध": "دھ", "ड": "ڈ", "ढ": "ڈھ", "ड़": "ڑ", "ढ़": "ڑھ", "र": "ر", "ग": "گ", "ग़": "غ", "घ": "گھ", "ल": "ل", "म": "م", "न": "ن", "ण": "ن", "य": "ی", "व": "و"}


def marks(w, h, zabar=True):
    u = re.findall("[क-ह]़?[्]?[ािीुूेैोौॉॅ]?|[अ-औ]|[ंँ]", h); cons = [bool(re.match("[क-ह]", x)) for x in u]; mute = set(); end = len(u) - 1 - (u[-1] in "ंँ")
    if cons[end] and re.fullmatch("[क-ह]़?", u[end]): mute.add(end)
    for i in range(end - 1, 0, -1):  # sakatī is said saktī: a short a falls away between a vowel and a consonant with a vowel
        if re.fullmatch("[क-ह]़?", u[i]) and cons[i + 1] and i + 1 not in mute and "्" not in u[i + 1] and u[i - 1] not in "ंँ" and "्" not in u[i - 1]: mute.add(i)
    left = [c for c in w if U.get(c) and c != "ھ"]; out = []; prev = None
    for i, x in enumerate(u):
        last = i == len(u) - 1 or i == len(u) - 2 and u[-1] in "ंँ"; m = re.match("([क-ह]़?)(्?)([ािीुूेैोौॉॅ]?)", x)
        if m:
            c = m[1]; own = C.get(c, "")
            if prev and u[i - 1].endswith("्") and H.get(c, "?")[0] == H.get(prev, "!") and (prev == c or "ھ" in own): out[-1] = own[0] + "ّ" + own[1:]  # doubled letter
            else:
                for k, l in enumerate(left[:3]):   # the letter the word is really written with (ص, ط, ع ...)
                    if len(own) == 1 and own not in "یو" and eq(U[l], H.get(c, "?")[0]): own = l; del left[:k + 1]; break
                out.append(own)
            v = m[3]
            if v: out.append("ے" if v in "ेै" and i == len(u) - 1 else "ی" if v == "ी" and last else SIGN[v] if zabar or v not in "ैौूी" else SIGN[v][-1])
            elif not m[2] and i not in mute and zabar: out.append("َ")
            prev = c
        elif x in "ंँ": out.append("ں" if i == len(u) - 1 else "م" if u[i + 1][0] in "पफबभम" else "ن"); prev = None
        else: out.append(FULL[x] if i == 0 else "ئی" if x in "एऐ" and not i == len(u) - 1 else MID[x]); prev = None
    s = "".join(out)
    if w[:1] == "ع" and s[:1] in "اآ": s = "ع" + s[1:] if s[0] == "ا" else "عا" + s[1:]
    if w[-1:] in "ہۂ" and s.endswith("ا"): s = s[:-1] + w[-1]
    return s.replace("پھ", "ف") if "ف" in w else s
if __name__ == "__main__":
    for l in ["علیکم अलैकुम", "سوری सॉरी", "مدد मदद", "معلوم मालूम", "بتائیں बताएँ", "رابطہ राब्ता", "شکریہ शुक्रिया", "اچھا अच्छा", "کمپنی कंपनी", "صبح सुबह", "گھنٹے घंटे", "عزت इज़्ज़त", "سکتی सकती", "شہروں शहरों", "پہننا पहनना", "ستتر सतहत्तर", "کرنی करनी", "سڑک सड़क"]: a = l.split(); print(a[0], marks(*a), marks(*a, zabar=False))
