"""A caller's voice as a .wav for the browser's simulated microphone: python tests/page_mic.py out.wav"""
import sys, os, wave, numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, R + "/tests/niches"]
import live_calls as L; from voiceagent.audio import resample, pcm16
C = L.Callers(); s = lambda t: np.zeros(int(t * 48000)); x = lambda t: resample(C(3, t), 8000, 48000)
y = np.concatenate([s(10), x("لاہور میں آپ کا آفس کہاں ہے"), s(6), x("ویب سائٹ بنوانے کے کتنے پیسے لگیں گے"), s(16), x("نہیں شکریہ اللہ حافظ"), s(30)]); y = y + np.random.default_rng(1).normal(0, .001, len(y))
w = wave.open(sys.argv[1], "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(pcm16(y.astype("f4")))
