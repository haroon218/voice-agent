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
**Changes made after the voice calls** (a stricter check that the fact really answers the question, and others) have not yet been
measured in full voice calls. Work in progress: a fix for "when is my appointment", which these changes broke (conversation test: 39 of 44).

## Speech recognition
Real recordings at telephone quality (FLEURS): 14.0% of Urdu words wrong, 6.7% of English words.

## Earlier version, not yet repeated on this one
Conversations with bookings 44 of 44; web interface 16 of 16; Asterisk 20.6 over SIP 22 of 22 turns.

## Known limits
- Most misses are words misheard on the line, after which the agent says it does not know and offers a person.
- No speech or language model was retrained: that needs a GPU and recorded, transcribed calls.
- The three example companies in `config/answers/` still have the older, stiffer wording; run `scripts/learn.py <id> --again`.
- Not tested: the Docker image, Asterisk versions other than 20.6, more than two calls at once.
- Licences to settle before selling: see README, "Before going live".
