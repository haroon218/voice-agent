# CLAUDE.md

Guidance for Claude Code (and people) working in this repository. README.md is for users; STATUS.md has the measured results.

## What this is
A self-hosted phone agent for Urdu, English and mixed speech. It replaces paid services such as ElevenLabs or Vapi: no charge per
call, no GPU. It works for any business and answers **only** from that business's facts. If the facts do not cover a question, it
politely says it does not know and offers a person.

What the owner asked for, in order of weight:
1. It must feel like a real person: natural spoken Pakistani Urdu, warm, full answers, never robotic.
2. Fast, and it stops talking as soon as the caller speaks.
3. Answers only from the knowledge base; a polite "I don't know" otherwise. Never an invented fact.
4. Any business, not only bookings. Tools are optional.
5. CPU only, zero AI cost per call, connects to Asterisk or anything else.

## Run
```
python -m venv .venv && .venv/bin/pip install -r requirements.txt
scripts/build_native.sh && scripts/download_models.sh   # bin/, lib/, models/ are not in git
scripts/llm.sh e4 2 &                                   # language model on port 8090, two slots
.venv/bin/python -m voiceagent.server                   # config/server.yaml, wait for READY
.venv/bin/python tests/test_units.py                    # quick, needs no models running
```

## How one turn works
1. `call.py` receives 20 ms frames. Voice detection finds the pause; after 128 ms of silence it already starts recognizing and
   preparing a reply. Nothing is spoken or done until the caller has really finished (350 ms if the answer is certain, else 520 ms).
2. `stt.py`: an Urdu recognizer that writes English in Latin letters; clear English is redone by an English model.
3. `brain.py` `_route`: fixed cases first (goodbye, thanks, "are you a robot", a person please), then `instant`, then the form of a
   running tool, then the language model.
4. `instant` uses `kb.sure`: embeddings, letter groups and trained weights (`config/match.json`). If certain, the prepared answer
   for that fact plays at once from recorded speech.
5. `_model`: the language model must output one line, `ANSWER [n] ...`, `UNKNOWN`, `HUMAN`, `CHAT ...`, or `TOOL name`, enforced by a
   grammar. The fact number is verified (`_doubt`, `_fits`), then the prepared answer is played, or the model's sentence is checked by
   `_check` (numbers, language, claims) before it is spoken. `UNKNOWN` gets one second look (`_second`).
6. `tts.py` + `urdu.py`: Urdu text becomes Hindi letters, which show every vowel, then the Supertonic voice speaks it.
7. If the caller speaks while the agent talks, playback is cleared. Small words ("جی", "اچھا") let it carry on.
   If the answer takes longer than 750 ms, a short natural filler plays.

A question that makes sense by itself is judged without the earlier conversation (`alone`), because earlier answers tempt the model to
answer again. Follow-ups ("and how much is that?") get the conversation. If nothing answers and the sentence contains words that do not
exist, the agent asks once to repeat (`misheard`). Before anything else, `repair` replaces non-words by similar-sounding company words.

## What was done, in order
1. **First version**: call engine, recognition, facts, tools, Asterisk. The owner rejected it: slow, too short, robotic, stiff Urdu.
2. **New voices**: Supertonic 3 with our own mixes, and Urdu read through Hindi letters for correct vowels.
3. **Natural wording**: new prompt and fixed phrases that take turns; no focus on bookings.
4. **Learning**: any list of facts becomes checked spoken answers; done for 200 businesses, 1000 facts.
5. **Speed**: clear questions are answered from recordings; check rules moved into the prompt; the wait for "I don't know" halved.
6. **200 voice calls**, then fixes for what they showed: wrong facts mid-call, notes read aloud, a question taken as "yes".
7. **Any document as knowledge** (`to_facts` in `learn.py`): text, Word, PDF or web page, English or Urdu, becomes checked single facts.
8. **Human details** found by reading recorded calls: "do you speak English?", a goodbye after an offer, a slurred salaam, male word forms,
   and `repair`, which swaps a non-word for the closest-sounding word of the company's own knowledge.
9. **First real company document** (250 facts, technical): English names stay in English letters in Urdu answers, checked against the
   fact, and get their sound from an English dictionary (`urdu.english`); contacts are never written by the model; the document's agent
   rules go to `rules:`; `type: save` tools; `tests/qa_file.py`. Client data stays out of this public repository (`.gitignore`).

10. **Large companies** (more than 60 facts): `Agent.pick` shows the model only the question and the 6 closest facts, in a slot of its own
   (the last one; `llm.sh` starts one more than the calls). This replaced two slower steps and found far more: 44 of 52 against 17 of 26.
   All facts stay in the main prompt up to 450. `pricing` answers any price question of a business that works by quote.

11. **Speed and interruptions**: `Ranker` (kb.py) scores question and fact together in 0.15 s. When it agrees with the older search, a large
   company's answer needs no language model (`Knowledge.ranked`). `learn.py` also prepares English questions. `call.py` learns the agent's own
   echo and subtracts it (`_fit`, `_learn_echo`, `_cancel`); an echo path is believed only if it predicts sound it was not made from.
   Background voices are told apart by loudness. Change these only with `tests/interrupt_sim.py` at LOUD=1, 0.3 and 0.12.

12. **Pronunciation**: the owner heard wrong Urdu words. The old word list was wrong for 361 of 2,088 everyday words, so
   `build_urdu_core.py` now holds about 3,100 by hand, checked against 15,474 real recordings (Common Voice Urdu, CC0) with
   `learn_from_speech_*.py`. The owner chose `noor`, a voice trained on Urdu (`tts.Native`). It guesses unwritten short vowels, so
   2,358 words were spoken and heard by a sound-level recognizer, and about 400 are respelled in `config/marks_noor.txt`. No voice was retrained.
   Test a respelling in several sentences, not alone: "سوَری" was right alone and wrong in 3 of 4 sentences.

## Files
| Path | Purpose |
|---|---|
| `voiceagent/call.py` | Real-time call: turn taking, interruption, fillers, preparing early |
| `voiceagent/brain.py` | Decisions, guardrails, system prompt, all fixed phrases (`P`), tools and forms |
| `voiceagent/kb.py` | Facts, search, instant matcher |
| `voiceagent/learn.py`, `scripts/learn.py` | Teach a new company from its facts |
| `voiceagent/stt.py`, `expect.py` | Recognition, language choice, expected short answers |
| `voiceagent/tts.py`, `urdu.py` | Voices and Urdu pronunciation |
| `voiceagent/slots.py`, `text.py` | Dates, times, names, yes/no; number reading and text clean-up |
| `voiceagent/store.py` | SQLite: calls, returning callers, bookings, separated by tenant |
| `voiceagent/server.py`, `transports/` | HTTP, WebSocket, Asterisk ARI, AudioSocket |
| `config/agents`, `knowledge`, `answers` | One company each: settings, facts, learned answers |
| `config/ur2hi*.txt/.tsv` | Pronunciation. `_fixed` is by hand and wins, `_learned` is written by the learner |
| `config/ur2hi_core.txt` | Everyday words, highest priority; made by `scripts/build_urdu_core.py`, edit that and run it |
| `config/marks_noor.txt` | Words the voice `noor` misreads, with vowel marks (`scripts/spell_marks.py` writes them) |
| `voiceagent/page.html` | The page with the Call button; `tests/page.js` calls it in a real browser |
| `config/voices/*.npz` | Our own voices: `sana`, `hina` (female), `omar` (male) |
| `tests/niches/` | 200 businesses, 1000 facts, 600 questions, and the tests that use them |

## "Training"
There is no GPU here, so no neural network was retrained. What is learned instead:
- **Per company** (`scripts/learn.py`): a natural answer and likely questions for each fact, each checked against the fact; new words' pronunciation.
- **Across 200 businesses** (`scripts/train_match.py`): when a prepared answer may be played without asking the model. Trained on
  businesses 1-100, tested on 101-200.
- **Voices**: mixed from the voice model's own styles, not copied from real people.

## Tests
| Command | What it checks | Time |
|---|---|---|
| `tests/test_units.py` | logic, guardrails, tenants | seconds |
| `tests/multi.py`, `tests/run_qa.py`, `tests/short.py`, `tests/test_api.py` | conversations, question sets, one-word answers, API | minutes |
| `tests/niches/run_niches.py` | 600 unseen questions as text | 25 min |
| `tests/niches/live_calls.py` | 200 real-time voice calls with interruptions; measures delay from the sound | 2 h |
| `tests/niches/replay.py URL 1\|2` | what the recognizer heard in those calls, asked again as text | 8 min per half |
| `tests/interrupt.py`, `tests/interrupt_sim.py` | 8 kinds of interruption, television and echo; real time, and fast without recognition | 4 min, 1 min |
| `tests/ask.py ID "question"` | ask one company's agent as text | seconds |
| `tests/record_calls.py ID OUT a b c` | records demo calls through the real engine | 1 min each |
| `tests/live.py --sip` | calls through a real Asterisk | minutes |

The niche tests read learned answers from `data/niches.json`; start with `mkdir -p data && cp tests/niches/learned.json data/niches.json`
or run `learn_all.py` (about 2.5 hours).

## Rules for changes
- Tune only on businesses 1-100 (`a.txt`, `b.txt`). Report 101-200 (`c.txt`, `d.txt`) separately, and do not fix single test questions.
- A wrong fact is worse than "I don't know". A doubtful instant match must go to the language model.
- Keep the system prompt's shared text first and the company part last, and put fixed rules there rather than in later messages: the
  model has read the prompt before the call, while each new word costs about 20 ms.
- One request at a time per slot. Use separate slots for different prompts, or each one is read again from the start.
- Never restore a slot from a file that may not exist: a failed restore empties the slot (this once made answers take 12 s).
- Urdu shown to callers: spoken words (ٹائم، فیس، مل جائے گا), not book words (دستیاب، درکار، ادائیگی). Every fixed phrase has a male form through `male()`.
- If asked, the agent says honestly that it is a digital assistant.
- Check that a model's or voice's licence allows commercial use before adding it. Do not clone real people's voices.
- Do not commit models, call recordings, `data/`, keys or passwords. This repository is public.
- Measure delay with one call at a time and nothing else running; other work on the CPU makes the model several times slower.

## Known traps
- `python tests/test_units.py` runs nothing and looks fine; use `python -m pytest tests/test_units.py`.
- `اسی دن` is "the same day", not eighty; `ٹو ٹرک` is a tow truck, not two; `رنگ` also sits inside `میٹرنگ`. Use word boundaries.
- Rejected after trying: OmniVoice, F5, Kokoro, Indic Parler, VoxCPM2 (quality, speed or licence); a 12B language model (about 5 tokens a second here).
