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

### Unseen half after later fixes (businesses 101-200, same repeated calls)
Known 148 of 200, asked to repeat 26, wrong 1; unknown declined 77 and asked to repeat 18 of 100, wrong 5. Asking callers to repeat had
cost right answers (it was 163), so the rule that caused it was removed. **Not measured again since.** Conversation test: 44 of 44.

## A real company's document (about 250 facts, technical, English; tested as text)
| Test | Result |
|---|---|
| First try, 60 questions in Urdu and English | 47 right, median 9.5 s |
| 40 new questions, first time asked | 30 right, median 3.0 s |
| Final version, the same 60 | 57 right, median 2.0 s |
| Final version, the same 40 | 35 right, median 2.1 s |
| **After the speed work**, those 100 and 40 more | 129 of 140 right (126 before), median 0.2 s (2.1 s before), 90% within 3.0 s |
| 30 questions never used before | 26 right on the first run, 28 after two fixes; all 8 without an answer declined |
| Recorded Urdu call, question to real answer | 0.35 to 1.5 s (0.4 to 4.4 s before) |
| Recorded English call | 0.9 to 2.7 s (1.2 to 7.1 s before) |
| Prices, promises, names or offices that are not in the document | never invented in any run |

- The final scores are on questions already used while fixing, so a fresh set would score somewhat lower.
- Learning took about 65 minutes for 249 facts on 4 cores, once. Turning the document into facts took 14 minutes.
- Several facts were merged or reworded by hand, and 27 of 241 Urdu answers were corrected by hand after reading all of them. Expect to
  do the same for every company: the learner still writes some odd or slightly wrong sentences.
- After changing facts, the first start needs about 2 minutes to read them; later starts load them from disk.
- The first run also crashed on a dropped connection to the model server. Requests are now repeated once.

## Interruptions (120 cases in real time, synthetic callers, final code)
| While the agent is speaking | Before | Now |
|---|---|---|
| Caller asks something, or says a quick "no" / "stop" | stopped 30 of 30 | 30 of 30, median 0.15 s, slowest 0.40 s |
| Caller asks something with a television on | question lost 15 of 15 | stopped and understood 15 of 15 |
| Caller asks something over strong speakerphone echo | stopped too early 15 of 15 | understood 14 of 15, but 4 of them paused too early |
| "ji", "acha", "okay" | gave up its answer 5 of 15 | 1 of 15 |
| Cough (shaped noise, not real coughs) | 0 of 15 disturbed | 0 of 15 |
| Television only | paused 15 of 15 | 0 of 15 |
| Speakerphone echo only | gave up its answer 12 of 15 | 1 of 15 (2 more paused and went on) |

A quiet caller over a television or strong echo is still often missed. A "no" cut very short may be taken for noise: the agent pauses, then goes on.
In 16 further live calls it stopped 31 of 31 times, median 0.15 s, 95% within 0.21 s.

## Speech recognition
Real recordings at telephone quality (FLEURS): 14.0% of Urdu words wrong, 6.7% of English words.

## Earlier version, not yet repeated on this one
Conversations with bookings 44 of 44; web interface 16 of 16; Asterisk 20.6 over SIP 22 of 22 turns.

## Urdu pronunciation (100 sentences, letters heard differently by a recognizer; lower is better, some errors are the recognizer's own)
| Voice | Urdu recognizer | Sound-level recognizer |
|---|---|---|
| `noor` before word fixes | 4.0% | 6.0% |
| `noor` after | 2.7% | 4.9% |

These sentences contain words that were tuned, and about ten more words were changed after this measurement. Of 1,046 words `noor` was not heard to say
exactly right, the mean error fell from 0.27 to 0.17. Around 250 are still doubtful, many of them short words the recognizer mishears alone.

## Known limits
- Small slips seen in the demo phone shop: "Do you sell laptops?" is answered with "we don't repair laptops", and "How long is the warranty?" only with the one for new phones.
- Most misses are words misheard on the line, after which the agent says it does not know and offers a person.
- No speech or language model was retrained: that needs a GPU and recorded, transcribed calls.
- A new company is added with a command and a restart. There is no web address yet for adding agents and knowledge from another system.
- With the current code not run again: web interface, Asterisk over SIP, `run_qa.py`, `short.py`, and the 200 live calls.
- Not tested: the Docker image, Asterisk versions other than 20.6, more than two calls at once.
- Licences to settle before selling: see README, "Before going live".
