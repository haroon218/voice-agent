"""8/16 kHz helpers. The engine works on 16 kHz mono float32 inside, whatever the phone line uses."""
import numpy as np
from math import gcd
from scipy.signal import resample_poly


def resample(x, a, b):
    if a == b or not len(x): return np.asarray(x, "f4")
    g = gcd(a, b); return resample_poly(x, b // g, a // g).astype("f4")


def pcm16(x): return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
def from_pcm16(b): return np.frombuffer(b, "<i2").astype("f4") / 32768


_i = np.arange(256, dtype=np.uint8) ^ 0xFF
_t = ((((_i & 0x0F).astype(int) << 3) + 0x84) << ((_i >> 4) & 7)) - 0x84
_DEC = np.where(_i & 0x80, -_t, _t).astype("f4") / 32768


def from_ulaw(b): return _DEC[np.frombuffer(b, np.uint8)]


def ulaw(x):
    s = np.clip(np.asarray(x) * 32768, -32635, 32635).astype(int); sign = (s < 0) * 0x80
    m = np.abs(s) + 0x84; e = np.floor(np.log2(m)).astype(int) - 7
    return (~(sign | (e << 4) | ((m >> (e + 3)) & 0x0F)) & 0xFF).astype(np.uint8).tobytes()


def phone(x, sr=16000):
    """Simulate a phone line: 8 kHz and mu-law, back at 16 kHz."""
    return resample(from_ulaw(ulaw(resample(x, sr, 8000))), 8000, 16000)
