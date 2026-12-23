# Voice agent: Urdu and English phone calls on your own server

Answers phone calls for any business from that business's own facts, and only from them. When the facts do not cover a
question it says so politely and offers a person. It stops talking when the caller speaks, remembers callers, and can
optionally run actions (tools) such as bookings or tickets. Everything runs on the CPU. There is no
charge per call for AI; you pay only for the server and the phone line.

## What it does
- **Urdu, English and mixed speech**, in and out, with three voices of our own (two female, one male).
- **Learns any business from a list of facts.** Tested on 200 kinds, from bakeries to ambulance services.
- **Answers only from those facts.** Every answer names its fact and is checked before it is spoken. Otherwise: a polite "I don't know".
- **Stops when interrupted**, in 0.15 seconds (typical), and carries on over a mere "ji" or "acha".
- **Remembers** the call so far, and a returning caller's earlier calls.
- **Connects** to Asterisk, or to anything through a WebSocket or HTTP. Tools can call your own systems.
- **Several companies on one server**, kept apart.

Measured results and limits: [STATUS.md](STATUS.md). How the code works: [CLAUDE.md](CLAUDE.md).

```
phone ── Asterisk / WebSocket ── voice detection ── speech to text ── instant match ──────────── recorded answer ── phone
                                                                          └─ language model ── checks ── text to speech ─┘
```

## Requirements
4 CPU cores with AVX-512 (or AVX2, slower), 12 GB free RAM, 9 GB disk. Python 3.12+.
Two calls at once were tested on 4 cores; see STATUS.md. `scripts/llm.sh` leaves one core free on purpose.

## Start
```
git clone https://github.com/haroon218/voice-agent && cd voice-agent
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
scripts/build_native.sh          # once per machine type
scripts/download_models.sh
scripts/llm.sh &                 # language model
python -m voiceagent.server      # wait for READY
```
Or all of that with one command: `scripts/start.sh [company]`. Then open http://localhost:8080, press **Call** and talk (headphones are best).
The page works on the same computer; from another one the browser needs https for the microphone.

Or: `docker build -t voiceagent . && docker run --network host -v ./models:/app/models -v ./data:/app/data voiceagent`
(run the download script first).

## Add your knowledge base
Give it any document: text, Word (.docx), PDF, a saved web page, or a simple list. English, Urdu or both. Nothing in the code changes
from one business to the next.
```
python scripts/learn.py myshop --company "My Shop" --company-ur "مائی شاپ" --facts info.pdf prices.docx --voice noor --number 1000
```
(the language model must be running). This takes three steps, about 10 to 15 seconds per fact on 4 cores:
1. The document becomes single facts in `config/knowledge/<id>.md`. **Check this file.** The agent knows only what is in it. Numbers
   that are not in the document are refused, and numbers it could not place are listed for you.
2. For each fact it prepares a natural spoken answer in Urdu and English and the ways callers may ask, and checks the answer.
3. It learns to pronounce new words, tests itself, and lists facts that are easily confused or seem to disagree.

Then have an Urdu speaker read `config/answers/<id>.yaml`: these sentences are what callers hear. A corrected sentence stays.
Try it with `python tests/ask.py myshop "your question"`, and restart the server.

To change what it knows, edit the `.md` file and run `python scripts/learn.py myshop` (only changed facts are learned again), or
replace everything with `--facts new.pdf`. Scanned pages without text cannot be read.

During a call, a question that clearly matches a learned one is answered at once from recorded speech. Anything else goes to
the language model, which must name the fact it uses; code then checks numbers and claims before a word is spoken.

Rules for the agent can be in the same document, as a list under a heading such as "Agent rules" ("Never quote a price", ...). They are
saved under `rules:` in `config/agents/<id>.yaml`: the agent follows them and never reads them out.

Emails, web addresses and phone numbers are copied letter by letter by code, not by the model. English names (React, VoIP) stay in
English letters in the Urdu answers and are pronounced from an English dictionary. A long document takes time: 20 pages gave about 250
facts and needed about an hour on 4 cores, once. Test any company with a file of questions: `tests/qa_file.py`.

Urdu voices trained on Urdu: `noor` (female), `bilal` (male). They read Urdu letters directly and speak Urdu only, so pair them:
`voices: {ur: noor, en: sana}` (`learn.py --voice noor` does this). If `noor` says a word wrong, add it to `config/marks_noor.txt` with its vowel marks and restart.

Voices for both languages: `sana` and `hina` (female), `omar` (male). They are our own mixes, not copies of real people.

### Optional: actions
Most businesses need none. To let the agent do things, add `tools:` as in `config/agents/clinic.yaml` (bookings) or `isp.yaml`
(tickets). `type: bookings` is built in; `type: save` keeps the collected details, for example a sales inquiry, in our own database (read them with GET `/v1/requests`); `type: http` posts the collected details as JSON to your URL and reads the reply into
the `success` sentence (`{ticket}` as an amount, `{ticket:digits}` digit by digit). Every tool repeats the details and waits for a yes.

## Connect
- **Asterisk 18+ (ARI):** copy the lines in `deploy/asterisk/`, set a password, and fill in `ari:` in `config/server.yaml`.
- **Asterisk without ARI:** POST `{"uuid": ..., "caller": ..., "agent": ...}` to `/v1/audiosocket`, then
  `AudioSocket(uuid,host:9092)` in the dialplan. Transfers need ARI.
- **Anything else:** WebSocket `/v1/stream`. First message `{"agent":"clinic","caller":"0300...","encoding":"ulaw","rate":8000}`,
  then binary audio both ways; JSON events arrive on the same socket (`caller`, `agent`, `interrupted`, `transfer`, `end`).
  On `clear`, drop audio you have not played yet.
- **Text:** POST `/v1/chat` `{"agent","session","text"}`. History: GET `/v1/calls`, `/v1/calls/{id}`.

## Before going live
- Set `api_keys` and put TLS in front before opening the port to a network. Keep ARI and the model port private.
- Tell callers if you record (`record: true`). Decide how long to keep `data/`.
- Licences to settle: `ggm.gguf` was partly trained on broadcast audio; `gg.gguf` is the version its author calls
  rights-clear (set `stt: {urdu: gg.gguf}`, about 1 point less accurate). The main voice model, Supertonic 3, is under
  OpenRAIL-M: commercial use is allowed, and you must pass its use restrictions on to your customers (for example, no
  impersonation; see `models/supertonic/LICENSE`). `noor` and `bilal` are
  Matcha-TTS models by AhsanTalal and the sound stage is `BSC-LT/vocos-mel-22khz`, all Apache 2.0; the recordings behind `noor` are not
  named by its author, those behind `bilal` are, so `bilal` is the safer one to sell. The Piper fallback voices for Urdu state no clear commercial rights, so do
  not use them for customers. The pronunciation list `config/ur2hi.tsv` is built from AI4Bharat Aksharantar and wordfreq
  (CC BY-SA 4.0): credit them and share changes to that file under the same licence. The `piper-tts` package is GPL-3: hosting it is fine, but giving
  the program to customers brings source-code duties. This is not legal advice.

## Tests
`tests/run_qa.py` (answers), `tests/multi.py` (conversations), `tests/short.py` (short spoken answers),
`tests/test_api.py` (web interface, company separation, http tool), `tests/live.py [--sip]` (real-time calls). `tests/niches/` holds 200 businesses with 600 questions kept away from learning:
`learn_all.py` teaches them, `run_niches.py` asks the questions as text, `live_calls.py` phones each business, `replay.py` repeats those calls as text; `scripts/train_match.py`
trains the instant matcher on half of them and tests it on the other half. `VOICE_DEBUG=1` logs every request to the language model. `--sip` expects a local Asterisk with an endpoint named `loop` that calls itself.

The niche tests need the learned answers: `mkdir -p data && cp tests/niches/learned.json data/niches.json`.
