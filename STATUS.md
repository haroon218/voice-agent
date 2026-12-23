# Status (23 December 2026)

Measured on 4 CPU cores, no GPU. **Every caller was a synthetic voice or a public recording. No real Pakistani phone call has been
tested, and no person has rated how natural the voices sound.** Being as good as ElevenLabs or Gemini is not proven. The 200
businesses and their 600 questions were written for this test by the same author as the program.

## 200 different businesses
Each has 5 facts. The agent learned from the facts alone and never saw the questions.

| Test | Result |
|---|---|
| 600 questions as text: known questions right | 380 of 400 (businesses 101-200, never used for tuning: 188 of 200) |
| ... wrong fact given for a known question | 0 |
| ... questions the facts do not cover: politely declined | 199 of 200 |
| 200 real-time voice calls: known questions right | 353 of 400 |
| ... questions the facts do not cover: politely declined | 177 of 200 |
| Stopped when the caller talked over it | 384 of 384, median 0.15 s, 95% within 0.21 s |
| Caller stops speaking to first sound (often a short "ji") | median 0.85 s, 95% within 0.94 s |
| Caller stops speaking to the real answer | median 1.65 s, 90% within 2.4 s, 95% within 4.2 s |

The text test asks each question in a fresh conversation, partly by repeating only the questions that need the language model after a
fix. The voice calls are harder: words are misheard, and three questions follow each other.

### After the voice calls
The calls showed that the agent sometimes gave a similar but wrong fact in the middle of a conversation. New questions are now judged
without the earlier conversation. The same calls, repeated as text exactly as the recognizer heard them:

| Repeated calls | Extra fact check only | Plus judging new questions alone |
|---|---|---|
| Known questions right | 355 of 399 | 333 of 399 |
| Unknown questions politely declined | 180 of 199 | 193 of 199 |
| Wrong fact, or call ended, on a known question | 2 | 5 |

So it invents less for questions it cannot answer, but says "I don't know" more often, mostly when words were misheard.

## Where work stopped
Paused at the owner's request on 23 December 2026. In the code but **not measured**:
- Asking "could you say that again?" when a sentence contains non-existent words (the test was stopped halfway).
- The fix for "when is my appointment". Before it, the conversation test scored 39 of 44: four misses were this question, the fifth was
  a correct reply that the test did not expect.
- Voice calls with any of the changes above.

Next steps, in order:
1. `tests/multi.py`, then `tests/niches/replay.py` for both halves.
2. `scripts/learn.py clinic --again`, and the same for `isp` and `store`: they still have the older, stiffer wording.
3. `tests/run_qa.py`, `tests/short.py`, `tests/test_api.py`, `tests/live.py --sip`.
4. Make new recordings of the three voices and have Urdu speakers judge them.
5. Test with real callers on a real phone line.

## Speech recognition
Real recordings at telephone quality (FLEURS): 14.0% of Urdu words wrong, 6.7% of English words.

## Earlier version, not yet repeated on this one
Conversations with bookings 44 of 44; web interface 16 of 16; Asterisk 20.6 over SIP 22 of 22 turns.

## Known limits
- Most misses are words misheard on the line, after which the agent says it does not know and offers a person.
- No speech or language model was retrained: that needs a GPU and recorded, transcribed calls.
- `scripts/learn.py` itself was not yet run from start to finish; the 200 businesses were taught with the same learning code through
  `tests/niches/learn_all.py`.
- Not tested: the Docker image, Asterisk versions other than 20.6, more than two calls at once.
- Licences to settle before selling: see README, "Before going live".
