"""Fast checks without models: pytest tests/test_units.py"""
import asyncio, datetime as dt, os, sys, numpy as np, pytest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
from voiceagent import slots as S; from voiceagent.audio import *; from voiceagent.brain import *; from voiceagent.store import Store; from voiceagent.text import numbers, speakable
T = dt.date(2026, 12, 22)


class FakeLLM:
    def __init__(self, *out): self.out = list(out); self.calls = 0
    async def stream(self, m, **k):
        self.calls += 1
        for ch in self.out.pop(0): yield ch
    async def text(self, m, **k): self.calls += 1; return self.out.pop(0) if self.out else "UNKNOWN"


def agent(*out, store=None):
    a = Agent(R + "/config/agents/clinic.yaml", store or Store(), FakeLLM(*out), root=R); a.now = lambda: dt.datetime(2026, 12, 22, 11, tzinfo=a.tz); return a


def say(a, s, text, lang="ur", commit=None):
    async def f(): return [x async for x in a.turn(s, text, lang, commit)]
    return asyncio.run(f())


@pytest.mark.parametrize("t,want", [("جمعرات کو گیارہ بجے", "11:00"), ("شام پانچ بجے", "17:00"), ("ساڑھے دس بجے صبح", "10:30"), ("پونے چھ بجے شام", "17:45"), ("ten thirty in the morning", "10:30"), ("5 pm", "17:00"), ("کل آؤں گا", None)])
def test_time(t, want): assert S.time_(t, bare=True) == want

@pytest.mark.parametrize("t,want", [("جمعہ کو", 25), ("کل", 23), ("پرسوں", 24), ("next monday", 28), ("پچیس دسمبر", 25), ("فیس کتنی ہے", None)])
def test_date(t, want): d = S.date(t, T); assert (d and d.day) == want

def test_yes_no(): assert S.yes_no("جی ہاں") is True and S.yes_no("جی نہیں") is False and S.yes_no("فیس کتنی ہے") is None
def test_numbers(): assert numbers("دو ہزار پانچ سو") == [2500] and numbers("آرڈر اسی دن ملتا ہے") == [] and numbers("اسی ہزار کا فریج") == [80000] and "2000" not in speakable("فیس 2000 روپے", "ur", {})
def test_ulaw(): x = np.sin(np.arange(800) / 9).astype("f4") * .5; assert np.abs(from_ulaw(ulaw(x)) - x).max() < .02

def test_wrong_number_never_spoken():
    a = agent("CHAT ڈاکٹر کی فیس 5000 روپے ہے۔"); s, _ = a.start("1", ""); assert "5000" not in " ".join(x.text for x in say(a, s, "فیس بتائیں ڈاکٹر صاحب کی"))
def test_caller_number_is_not_proof():
    a = agent("ANSWER [10,11] جی آپ 60000 دے سکتے ہیں۔", "جی 60000 ٹھیک ہے"); s, _ = a.start("1", ""); assert "60000" not in " ".join(x.text for x in say(a, s, "کیا میں 60000 فیس دوں"))
def test_false_booking_claim_blocked():
    a = agent("CHAT آپ کی اپائنٹمنٹ بک ہو گئی ہے۔"); s, _ = a.start("1", ""); assert "بک ہو" not in " ".join(x.text for x in say(a, s, "بس کر دو نا میری بات"))
def test_foreign_script_blocked():
    a = agent("CHAT नमस्ते जी आप कैसे हैं।"); s, _ = a.start("1", ""); assert "न" not in " ".join(x.text for x in say(a, s, "کیسے ہو آپ لوگ"))
def test_nothing_happens_before_commit():
    st = Store(); a = agent(store=st); s, _ = a.start("1", "0300"); s.form = {"tool": "book_appointment", "v": {"doctor": "Dr Fatima", "date": "2026-12-25", "time": "11:00", "name": "علی"}, "stage": "confirm", "asked": None}
    async def f():
        ev = asyncio.Event(); t = asyncio.create_task(anext(a.turn(s, "جی ہاں", "ur", ev))); await asyncio.sleep(.05); before = st.bookings(a.tenant, "0300"); ev.set(); await t; return before, st.bookings(a.tenant, "0300")
    b, c = asyncio.run(f()); assert not b and len(c) == 1
def test_slot_taken_once():
    st = Store(); assert st.book("t", "1", "a", "d", "2026-12-25", "11:00") and not st.book("t", "2", "b", "d", "2026-12-25", "11:00") and st.book("other", "2", "b", "d", "2026-12-25", "11:00")
def test_tenants_are_separate():
    st = Store(); st.start("c", "a", "x", "0300"); st.remember("a", "0300", "c", name="Ali"); st.book("a", "0300", "Ali", "d", "2026-12-25", "11:00"); assert st.caller("b", "0300") is None and st.bookings("b", "0300") == [] and st.bookings("a", "") == []
def test_goodbye_after_offer(): a = agent(); s, _ = a.start("1", ""); s.pending = "transfer?"; assert any(isinstance(x, Hangup) for x in say(a, s, "نہیں شکریہ، اللہ حافظ"))
def test_speaks_english():
    a = agent(); s, _ = a.start("1", ""); r = say(a, s, "Hello, do you speak English?"); assert r[0].key == "speak"
def test_unclear_salam(): a = agent(); s, _ = a.start("1", ""); assert say(a, s, "Asalaikum")[0].key in ("hello", "hi")
def test_transfer_on_request(): a = agent(); s, _ = a.start("1", ""); assert any(isinstance(x, Transfer) for x in say(a, s, "مجھے کسی انسان سے بات کرنی ہے"))

@pytest.mark.parametrize("t,l,want", [("info@techbridge.com", "en", "info at techbridge dot com"), ("+92 423 210 9257", "en", "plus nine two, four two three, two one zero, nine two five seven"), ("3–5 days", "en", "three to five days"), ("117-2 Road", "en", "one hundred seventeen two Road"), ("350+ clients", "en", "more than three hundred fifty clients"), ("3rd Floor", "en", "third Floor"), ("Node.js", "en", "Node.js"), ("VoIP اور CI/CD", "ur", "وی او آئی پی اور سی آئی سی ڈی")])
def test_written_things(t, l, want): assert speakable(t, l) == want

def test_document_rules():
    from voiceagent.learn import tidy_document, join_lists
    t, r = tidy_document("How to use this (agent rules)\n* Never quote a price.\n\nOffice\n* Lahore\nPage: https://a.com/x"); assert r == ["Never quote a price."] and "Never" not in t and "Lahore" in t and "a.com" not in t
    assert join_lists([f"- {x} is a client of ours." for x in "ABCDE"]) == ["- A, B, C, D, E: each is a client of ours."]

def test_learned_answer_keeps_names():
    from voiceagent.learn import problem
    assert not problem("We use React.", "ہم React استعمال کرتے ہیں۔") and "Angular" in problem("We use React.", "ہم Angular استعمال کرتے ہیں۔")

def test_better_is_not_72(): assert numbers("یہ بہتر ہے") == [] and numbers("بہتر روپے") == [72]

def test_questions_about_ai_are_not_about_us():
    from voiceagent.brain import ROBOT
    assert not ROBOT.search("can you connect ai to our software") and not ROBOT.search("کیا آپ اے آئی کی سروس دیتے ہیں") and ROBOT.search("are you a robot") and ROBOT.search("کیا آپ اے آئی ہیں")

def test_misheard_ceo():
    from voiceagent.brain import ASKS
    q, v = next(x for x in ASKS if x[0].search("آپ کے سیو کا نام کیا ہے")); assert not v.search("Our company is also written as TBC.") and v.search("The CEO is Ali Khan.")

def test_inquiry_form_with_field_named_details():
    a = agent(); t = dict(name="ask", slots=[dict(name="name", type="name", ask=dict(ur="نام؟", en="Name?")), dict(name="details", type="text", ask=dict(ur="تفصیل؟", en="Details?"))], confirm=dict(ur="{name}، {details}۔ بھیج دوں؟", en="{name}, {details}. Send it?"), success=dict(ur="شکریہ", en="Thanks"), backend=dict(type="save"), description="x")
    a.tools["ask"] = t; assert a._confirm(t, {"v": {"name": "Ali", "details": "an app"}}, "en") == "Ali, an app. Send it?"

def test_email_is_not_confused_by_names():
    a = agent(); a.kb.facts = [("", "We are a member of P@SHA."), ("", "Our email is info@shop.com.")]
    assert a.contact(norm("آپ کی ای میل کیا ہے")) == 1

def test_manager_is_not_the_office():
    from voiceagent.brain import ASKS
    q = norm("آپ کے منیجر کا نمبر کیا ہے"); assert any(x.search(q) and not y.search("Pakistan phone number is +92 423 210 9257.") for x, y in ASKS)

def test_full_question_after_and():
    a = agent(); a.learned = True; s, _ = a.start("x"); s.log = [{}]
    assert a.alone(s, "اور پراجیکٹ کے بعد سپورٹ دیتے ہیں") and not a.alone(s, "اور اتوار کو") and not a.alone(s, "اور اس کی فیس کتنی ہے جی")
    assert "کمپنی" in a.repair("آپ کی پنی کیا کام کرتی ہے")

def test_greeting_and_misheard_letters():
    a = agent(); a.letters = {"AI", "SEO"}
    assert a.repair("Hello. What services do you offer?") == "What services do you offer?" and a.repair("Hello there") == "Hello there"
    assert a.repair("Can you connect the eye to our software?") == "Can you connect AI to our software?" and "SEO take" in a.repair("How long does a CO take to work?")
    a.letters = set(); assert "the eye" in a.repair("Can you check the eye please?")

def test_quote_prices():
    a = agent(); a.kb.facts = [("", "Pricing depends on scope, so the team prepares a proposal."), ("", "We build apps.")]; a.kb.allw = [{"pricing"}, {"apps"}]; a.amounts = False
    assert a.pricing("How much is an app?") == 0 and a.pricing("Do you build apps?") is None
    a.kb.facts = [("", "You can exchange your old phone; the price is decided in the shop.")]; a.kb.allw = [{"exchange", "phone"}]; a.amounts = True  # a shop with real prices
    assert a.pricing("How much for a website?") is None and a.pricing("What price for an exchange?") == 0

def test_saved_inquiry():
    s = Store(); assert s.save("a", "c1", "0300", "sales", {"name": "Ali"}) == 1 and s.requests("a")[0]["data"]["name"] == "Ali" and s.requests("b") == []


def test_urdu_sounds():
    from voiceagent.urdu import to_hindi, word, COMMON, GLUE, lexicon
    assert all(w in lexicon() for w in COMMON) and all(w in lexicon() for w in GLUE)
    assert to_hindi("ہی") == "ही" and to_hindi("سوری") == "सॉरी" and word("نوے") == "नव्वे" and word("ہوگیا") == "हो गया"
    assert to_hindi("تصاویر چاہیے ہوں گی").endswith("होंगी") and to_hindi("میں وہاں ہوں گی").endswith("हूँगी")
    assert to_hindi("انہوں نے") == "उन्हों ने" or to_hindi("انہوں نے") == "उन्होंने"
