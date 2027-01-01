"""English 365: one year of daily English practice. No AI, no API keys, no database."""
import base64
import datetime as dt
import difflib
import html
import json
import random
import re
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
import streamlit.components.v1 as components
from streamlit import config

TOTAL = 365
TZ = ZoneInfo("Asia/Qatar")
st.set_page_config(page_title="English 365", page_icon="🧵", layout="centered")

# ---------------------------------------------------------------- look
INK, CRIMSON, GOLD, GREEN, PINK = "#1b2a4a", "#c2183f", "#eeb02e", "#35a27a", "#ee86a4"
FONT = "https://fonts.googleapis.com/css2?family=Readex+Pro:wght@300..700&display=swap"
for option, value in {"base": "light", "primaryColor": CRIMSON, "backgroundColor": "#edf1f7",
                      "secondaryBackgroundColor": "#ffffff", "textColor": INK, "borderColor": "#cbd5e4",
                      "baseRadius": "10px", "font": f"Readex Pro:{FONT}"}.items():
    try:
        config.set_option(f"theme.{option}", value)
    except Exception:  # an older or newer Streamlit may not know an option: keep its default
        pass

# ---------------------------------------------------------------- lessons
FINAL = {
    "topic": "Day 365: celebrate!", "ar": "يوم الاحتفال", "week": 53,
    "words": [("congratulations", "تهانينا", "Congratulations on finishing the year!"),
              ("keep going", "واصِل", "Keep going, one day at a time.")],
    "grammar": ["Everything together", "اليوم لا قاعدة جديدة. استخدمي كل ما تعلمته في هذه السنة.",
                "I study English since one year.", "I've been studying English for a year."],
    "quiz": ["I've been studying English ___ a year.", "for", "since", "from"],
    "talk": ("You did it! How do you feel?", "I'm so proud of myself. I practiced every day for a year."),
    "speak": "Talk for three minutes about your year, without notes",
    "write": "Write a letter to yourself on Day 1",
}


@st.cache_data
def load_lessons():
    days = []
    text = (Path(__file__).parent / "lessons.txt").read_text(encoding="utf-8")
    for week, block in enumerate(re.split(r"(?m)^(?=# )", text)[1:], 1):
        rows = {}
        for line in block.strip().splitlines():
            rows.setdefault(line[0], []).append(line[2:].split(" | "))
        for i in range(7):
            days.append({
                "topic": rows["#"][0][0], "ar": rows["#"][0][1], "week": week,
                "words": [tuple(w) for w in rows["W"][i * 2:i * 2 + 2]],
                "grammar": rows["G"][0], "quiz": rows["Q"][i], "talk": tuple(rows["C"][i]),
                "speak": rows["S"][0][i], "write": rows["R"][0][i],
            })
    return days + [FINAL]


LESSONS = load_lessons()


@st.cache_data
def load_stories():
    path = Path(__file__).parent / "stories.txt"
    if not path.exists():  # the app still works without the stories file
        return []
    out = []
    for block in re.split(r"(?m)^(?=# )", path.read_text(encoding="utf-8"))[1:]:
        title, text, *quiz = block.strip().splitlines()
        out.append((title[2:], text, [q[2:].split(" | ") for q in quiz]))
    return out


STORIES = load_stories()
ALL_WORDS = [w for x in LESSONS for w in x["words"]]  # word number n belongs to day n // 2 + 1


def lesson(day):
    return LESSONS[day - 1]


# ---------------------------------------------------------------- saved progress
# Progress lives in the browser (localStorage), so no database is needed.
STORE_HTML = """<!DOCTYPE html><script>
const KEY = "english365";
const send = (type, extra) => parent.postMessage({isStreamlitMessage: true, type, ...extra}, "*");
addEventListener("message", e => {
  if (e.data.type !== "streamlit:render") return;
  const data = e.data.args.data;
  try {
    if (data) localStorage.setItem(KEY, data);
    else send("streamlit:setComponentValue", {value: localStorage.getItem(KEY) || "{}", dataType: "json"});
  } catch (err) { if (!data) send("streamlit:setComponentValue", {value: "{}", dataType: "json"}); }
});
send("streamlit:componentReady", {apiVersion: 1});
send("streamlit:setFrameHeight", {height: 0});
</script>"""


@st.cache_resource
def make_store():
    folder = Path(tempfile.mkdtemp())
    (folder / "index.html").write_text(STORE_HTML, encoding="utf-8")
    return components.declare_component("english365_store", path=str(folder))


GAPS = (1, 3, 7, 14, 30, 60, 120)  # days until a word comes back, by level
NEEDED = 3  # right answers, on different days, before a mistake is cleared


def plan_words(progress, day, date):
    for n in (day * 2 - 2, day * 2 - 1):
        progress["words"].setdefault(str(n), [0, (date + dt.timedelta(days=GAPS[0])).isoformat()])


def clean_progress(raw):
    """Accept only the shape we expect, so a damaged file cannot break the app."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"done": {}, "writing": {}, "words": {}, "mistakes": {}}
    for name in ("done", "writing"):
        items = raw.get(name)
        for k, v in (items.items() if isinstance(items, dict) else []):
            if str(k).isdigit() and 1 <= int(k) <= TOTAL and isinstance(v, str):
                if name == "done":
                    try:
                        dt.date.fromisoformat(v)
                    except ValueError:
                        continue
                out[name][str(int(k))] = v
    # words: number -> [level, next date]. mistakes: day of the question -> [right answers, last date]
    for name, size, top in (("words", len(ALL_WORDS), len(GAPS) - 1), ("mistakes", TOTAL, NEEDED - 1)):
        items = raw.get(name)
        for k, v in (items.items() if isinstance(items, dict) else []):
            try:
                n, level, date = int(k), int(v[0]), dt.date.fromisoformat(v[1])
            except (ValueError, TypeError, IndexError, KeyError):
                continue
            if (0 <= n < size if name == "words" else 1 <= n <= size):
                out[name][str(n)] = [min(max(level, 0), top), date.isoformat()]
    for day, date in out["done"].items():  # days finished before word review existed
        plan_words(out, int(day), dt.date.fromisoformat(date))
    return out


ss = st.session_state
saved = make_store()(data=json.dumps(ss.progress) if "progress" in ss else None, key="store", default=None)
if "progress" not in ss:
    if saved is None:
        st.info("Loading your progress…")
        st.stop()
    try:
        ss.progress = clean_progress(json.loads(saved))
    except ValueError:
        ss.progress = clean_progress({})
    st.rerun()
P = ss.progress


def today():
    return dt.datetime.now(TZ).date()


def next_day():
    return next((d for d in range(1, TOTAL + 1) if str(d) not in P["done"]), TOTAL)


def streak():
    """Days practiced in a row. One missed day a week is a rest day and does not break the streak."""
    dates = {dt.date.fromisoformat(v) for v in P["done"].values()}
    one = dt.timedelta(days=1)
    day = today() if today() in dates else today() - one
    n, last_rest = 0, None
    while True:
        if day in dates:
            n += 1
        elif day - one in dates and (last_rest is None or (last_rest - day).days >= 7):
            last_rest = day
        else:
            return n
        day -= one


if "day" not in ss:
    ss.day = next_day()

# ---------------------------------------------------------------- helpers
st.markdown("""<style>
[data-testid="stHeader"]{background:transparent}
[data-testid="stMainBlockContainer"]{padding-top:3.2rem;padding-bottom:4rem;max-width:760px}
h2{font-weight:600!important;font-size:1.7rem!important}
h3{font-weight:600!important;font-size:1.3rem!important}
.ar{margin-bottom:.9rem;direction:rtl;text-align:right;font-size:1.05rem;line-height:1.95}
.word{display:flex;justify-content:space-between;align-items:baseline;gap:1rem;flex-wrap:wrap}
.word b{font-size:1.75rem;font-weight:600;line-height:1.3}
.word span{font-size:1.3rem;color:#c2183f}
.eg{font-size:1.05rem;color:#465574;margin:.15rem 0 .7rem}
.task{font-size:1.35rem;font-weight:500;line-height:1.45}
.bad,.good{font-size:1.15rem;line-height:1.9}
.bad{color:#b3372f;text-decoration:line-through;text-decoration-thickness:1.5px}
.good{color:#1c7a57;font-weight:600}
.story{font-size:1.12rem;line-height:1.8;max-width:62ch}
.bubble{padding:.75rem 1.05rem;max-width:88%;width:fit-content;font-size:1.12rem;line-height:1.5;margin-bottom:.7rem}
.them{margin-right:auto;background:#1b2a4a;color:#fff;border-radius:18px 18px 18px 4px}
.me{background:#fbdde5;border-radius:18px 18px 4px 18px;margin-left:auto}
[class*="st-key-card"]{background:#fff;border-radius:16px;padding:1.1rem 1.2rem}
/* the six steps */
[data-testid="stTabs"] [role="tablist"]{gap:4px;background:#dae2ee;border-radius:12px;padding:4px}
[data-testid="stTabs"] [role="tab"]{flex:1;justify-content:center;border-radius:9px;padding:.5rem .1rem;height:auto;margin:0;color:#1b2a4a}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:#1b2a4a;color:#fff}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p{color:#fff}
[data-testid="stTabs"] [role="tab"] p{font-size:.92rem;font-weight:500}
[data-testid="stTabs"] [role="tablist"]>div:not([role="tab"]){display:none}
[data-testid="stTabs"] .react-aria-SelectionIndicator,[data-testid="stTabs"] [data-baseweb="tab-highlight"],[data-testid="stTabs"] [data-baseweb="tab-border"]{display:none!important}
[data-testid="stButtonGroup"] button{padding-left:clamp(.55rem,3vw,1.1rem);padding-right:clamp(.55rem,3vw,1.1rem);min-height:2.6rem}
/* answers you can tap */
[data-testid="stRadio"] [role="radiogroup"]{gap:.5rem}
[data-testid="stRadio"] [role="radiogroup"] label{background:#edf1f7;border:1.5px solid transparent;border-radius:10px;padding:.5rem .9rem;margin:0}
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){border-color:#c2183f;background:#fdeef2}
[data-testid="stRadio"] [data-testid="stWidgetLabel"] p{font-size:1.12rem;font-weight:500}
.stButton button,.stDownloadButton button{min-height:2.9rem;font-weight:500}
</style>""", unsafe_allow_html=True)
esc = html.escape


TALK_JS = r"""<script>
function speak(text, rate, done) {
  const s = speechSynthesis; s.cancel();
  const parts = text.match(/[^.!?]+[.!?]*["\u201d]?\s*/g) || [text];
  const v = s.getVoices().find(v => v.lang.replace("_", "-") == "en-US");
  window.keep = parts.map((p, i) => {
    const u = new SpeechSynthesisUtterance(p); u.lang = "en-US"; u.rate = rate; if (v) u.voice = v;
    if (done && i == parts.length - 1) u.onend = done;
    s.speak(u); return u;
  });
}
speechSynthesis.getVoices();
</script>"""
BUTTON_CSS = f"""<style>@import url("{FONT}");
body{{margin:0;font:15px "Readex Pro",sans-serif;color:#465574}}
button{{font:500 15px "Readex Pro",sans-serif;padding:9px 18px;margin:0 8px 8px 0;border:0;border-radius:99px;background:#dae2ee;color:#1b2a4a;cursor:pointer}}
button.main{{background:#1b2a4a;color:#fff}}button.on{{background:#c2183f;color:#fff}}button:disabled{{opacity:.45;cursor:default}}
button:focus-visible{{outline:3px solid #eeb02e;outline-offset:-3px}}
</style>"""


def js_text(value):
    return json.dumps(value).replace("<", "\\u003c")


def say(text, stop=False):
    """Buttons that read the text aloud with the browser's own voice."""
    st.iframe(BUTTON_CSS + TALK_JS + f"""<script>const TEXT = {js_text(text)};</script>
<button class="main" onclick="speak(TEXT, .95)">▶ Listen</button><button onclick="speak(TEXT, .6)">Slowly</button>"""
              + ('<button onclick="speechSynthesis.cancel()">Stop</button>' if stop else ""), height=48)


# ---------------------------------------------------------------- shadowing and similar sounds
PAIRS = [("will", "well"), ("park", "bark"), ("fan", "van"), ("live", "leave"), ("think", "sink"), ("pen", "pan"),
         ("cap", "cup"), ("they", "day"), ("ship", "chip"), ("sit", "seat"), ("pull", "pool"), ("price", "prize"),
         ("fill", "feel"), ("pie", "buy"), ("ferry", "very"), ("thank", "tank"), ("hat", "hot"), ("full", "fool"),
         ("bit", "bet"), ("walk", "work"), ("cheap", "sheep"), ("then", "zen"), ("coat", "caught"), ("lap", "lab")]

SHADOW_JS = """<div id="b"></div><div id="note" role="status"></div><script>
const b = document.getElementById("b"), note = document.getElementById("note"); let url, busy = false;
const btn = (t, f, c) => { const e = document.createElement("button"); e.textContent = t; e.onclick = f; if (c) e.className = c; b.append(e); return e; };
btn("\u25b6 Listen", () => { if (!busy) speak(TEXT, .85); }, "main");
const rec = btn("Repeat it", async () => {
  if (busy) return; busy = true; speechSynthesis.cancel();
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
  catch (e) { busy = false; note.textContent = "Please allow the microphone for this website, then try again."; return; }
  const m = new MediaRecorder(stream), parts = [];
  const old = rec.onclick, stop = () => { if (m.state !== "inactive") m.stop(); };
  m.ondataavailable = e => parts.push(e.data);
  const limit = setTimeout(stop, 15000);
  m.onstop = () => {
    clearTimeout(limit); stream.getTracks().forEach(t => t.stop());
    if (url) URL.revokeObjectURL(url); url = URL.createObjectURL(new Blob(parts, {type: m.mimeType}));
    rec.textContent = "Repeat it"; rec.className = ""; rec.onclick = old; busy = false; both.disabled = false;
    note.textContent = "Now compare. Listen for the rhythm, not only the words.";
  };
  m.start(); rec.textContent = "\u25a0 Stop"; rec.className = "on"; rec.onclick = stop;
  note.textContent = "Say it now, with the same speed and music.";
});
const both = btn("Compare", () => { if (!busy) speak(TEXT, .85, () => new Audio(url).play()); });
both.disabled = true;
</script>"""

PAIR_JS = """<div id="b"></div><div id="note" role="status">Listen to both words. Then test your ear.</div><script>
const b = document.getElementById("b"), note = document.getElementById("note"); let secret = null, right = 0, total = 0;
PAIR.forEach(w => { const e = document.createElement("button"); e.textContent = w; b.append(e); e.onclick = () => {
  if (secret === null) { speak(w, .8); return; }
  total++; if (w === secret) right++;
  note.textContent = (w === secret ? "Correct! It was " : "Not this time. It was ") + secret + ". Score: " + right + " of " + total + ".";
  if (w !== secret) speak(secret, .7); secret = null; test.textContent = "Test me again";
}; });
const test = document.createElement("button"); test.textContent = "Test me"; test.className = "main"; b.append(test);
test.onclick = () => { if (secret === null) secret = PAIR[Math.floor(Math.random() * 2)]; speak(secret, .8);
  test.textContent = "Play again"; note.textContent = "Which word did you hear? Tap it."; };
</script>"""


def shadow(text):
    st.iframe(BUTTON_CSS + TALK_JS + f"<script>const TEXT = {js_text(text)};</script>" + SHADOW_JS, height=105)


def sound_pair(pair):
    st.iframe(BUTTON_CSS + TALK_JS + f"<script>const PAIR = {js_text(list(pair))};</script>" + PAIR_JS, height=105)


# 365 is exactly the number of stitches in a diamond 27 stitches wide.
# Day 1 is the centre, and the pattern grows outward one ring at a time.
def ring(k):
    if k == 0:
        return [(0, 0)]
    corners = [(0, -k), (k, 0), (0, k), (-k, 0)]
    steps = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    return [(x + dx * i, y + dy * i) for (x, y), (dx, dy) in zip(corners, steps) for i in range(k)]


STITCHES = [cell for k in range(14) for cell in ring(k)]


def thread(x, y):
    """The colour of one stitch: a small star inside a star, with a border."""
    a, b = sorted((abs(x), abs(y)))
    k = a + b
    if k == 13 or k == 0:
        return GOLD
    if k == 12 or k == 11:
        return CRIMSON if (b - a) % 4 < 2 else GREEN
    if a == b or a == 0:
        return GOLD if k <= 4 else PINK
    if k <= 4:
        return CRIMSON
    return CRIMSON if b - a <= 3 else GREEN if a <= 2 else PINK


def embroidery(current):
    parts = []
    for d, (x, y) in enumerate(STITCHES, 1):
        done = str(d) in P["done"]
        css = ' class="new"' if done and ss.get("just_done") == d else ""
        parts.append(f'<path{css} d="M{x - .36:.2f} {y - .36:.2f}l.72 .72m0-.72l-.72 .72" stroke="{thread(x, y)}" '
                     f'opacity="{1 if done else .26}"/>')
        if d == current:
            parts.append(f'<rect x="{x - .62:.2f}" y="{y - .62:.2f}" width="1.24" height="1.24" rx=".2" '
                         'stroke="#fff" stroke-width=".18"/>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-14 -14 28 28" width="560" height="560" fill="none" '
           'stroke-width=".3" stroke-linecap="round"><style>.new{animation:sew .9s ease-out;transform-box:fill-box;'
           'transform-origin:center}@keyframes sew{0%{transform:scale(5);opacity:0}60%{opacity:1}}'
           '@media (prefers-reduced-motion:reduce){.new{animation:none}}</style>' + "".join(parts) + "</svg>")
    data = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{data}" alt="{len(P["done"])} of 365 stitches finished">'


HERO_CSS = """<style>
.hero{background:#1b2a4a;color:#fff;border-radius:20px;padding:1.3rem 1.4rem;display:flex;gap:1rem;align-items:center;justify-content:space-between}
.hero .t{min-width:0;flex:1}.hero .day{font-size:1rem;color:#cdd7ea}
.hero h1{font-size:clamp(1.5rem,5.6vw,2.3rem);line-height:1.2;font-weight:600;margin:.2rem 0 .3rem;padding:0;color:#fff}
.hero .topic{font-size:1.15rem;color:#ffc9d7}.hero .n{margin-top:.8rem;font-size:.95rem;color:#cdd7ea}.hero .n b{color:#fff}
.hero img{height:auto;width:clamp(138px,34vw,230px);flex:none}.hero.year{flex-direction:column;text-align:center}
.hero.year img{width:min(100%,430px)}
</style>"""


def ar(text):
    st.markdown(f'<div class="ar">{esc(text)}</div>', unsafe_allow_html=True)


def past(day, gaps):
    return [day - g for g in gaps if day - g >= 1]


def note_mistake(key, answer, day):
    """Remember a wrong answer in a lesson, so that it comes back in Review."""
    if ss.get(key) not in (None, answer):
        P["mistakes"][str(day)] = [0, today().isoformat()]


def choice(key, label, options, answer, seed, explain, on_change=None, args=(), locked=False):
    """A multiple-choice question with instant feedback."""
    options = options[:]
    random.Random(seed).shuffle(options)
    with st.container(key=f"card_{key}"):
        pick = st.radio(label, options, index=None, key=key, horizontal=True, on_change=on_change, args=args,
                        disabled=locked)
        if pick == answer:
            st.success("Correct! " + explain[0])
        elif pick:
            st.error(f"Not “{pick}”. The answer is “{answer}”. " + explain[0])
            if explain[1]:
                ar("السبب: " + explain[1])


def grammar_question(key, day, seed, on_change, args, locked=False):
    q, good, *bad = lesson(day)["quiz"]
    full = q.replace("___ ", "").capitalize() if good == "—" else q.replace("___", good)
    choice(key, q.replace("___", "\\_\\_\\_"), [good] + bad, good, seed, (full, lesson(day)["grammar"][1]),
           on_change, args, locked)


# ---------------------------------------------------------------- review that adapts to you
def due_words():
    now = today().isoformat()
    return sorted((date, int(n)) for n, (level, date) in P["words"].items() if date <= now)


def grade_word(n, knew):
    level = min(P["words"][str(n)][0] + 1, len(GAPS) - 1) if knew else 0
    P["words"][str(n)] = [level, (today() + dt.timedelta(days=GAPS[level])).isoformat()]
    ss.pop("open_word", None)
    gap = GAPS[level]
    ss.word_note = f"“{ALL_WORDS[n][0]}” comes back {'tomorrow' if gap == 1 else f'in {gap} days'}."


def open_word(n):
    ss.open_word = n
    ss.pop("word_note", None)


def review_words():
    due = due_words()
    if note := ss.get("word_note"):
        st.caption(note)
    if not due:
        st.write("No words to review now. Finished words come back the next day.")
        return
    n = due[0][1]
    word, meaning, example = ALL_WORDS[n]
    with st.container(key="card_review"):
        st.markdown(f'<div class="task" dir="rtl">{esc(meaning)}</div>', unsafe_allow_html=True)
        if ss.get("open_word") == n:
            st.markdown(f'<div class="word"><b>{esc(word)}</b></div><div class="eg">{esc(example)}</div>',
                        unsafe_allow_html=True)
            say(f"{word}. {example}")
            a, b = st.columns(2)
            a.button("I knew it (عرفتها)", key="knew", on_click=grade_word, args=(n, True), type="primary", width="stretch")
            b.button("I forgot (نسيتها)", key="forgot", on_click=grade_word, args=(n, False), width="stretch")
        else:
            st.write("Say the word in English, then check.")
            st.button("Show the word", key="show_word", on_click=open_word, args=(n,), width="stretch")
    st.caption(f"{len(due)} {'word is' if len(due) == 1 else 'words are'} waiting. You can stop at any time.")


def answer_mistake(key, day, answer):
    if ss.get(key) is None:
        return
    count = P["mistakes"].get(str(day), [0, ""])[0]
    count = count + 1 if ss[key] == answer else 0
    ss.setdefault("answered", {})[day] = count
    if count >= NEEDED:
        P["mistakes"].pop(str(day), None)
    else:
        P["mistakes"][str(day)] = [count, today().isoformat()]


def review_mistakes():
    now = today().isoformat()
    if ss.get("answered_on") != now:
        ss.answered, ss.answered_on = {}, now
    due = sorted(int(d) for d, (_, last) in P["mistakes"].items() if last < now)
    shown = sorted(set(due) | set(ss.answered))
    later = sum(1 for d in P["mistakes"] if int(d) not in shown)
    if not shown:
        st.write("Nothing to fix now." + ("" if later else " When you miss a grammar question, it comes here."))
    for d in shown:
        key = f"mis{now}_{d}"
        grammar_question(key, d, d * 31 + today().toordinal(), answer_mistake, (key, d, lesson(d)["quiz"][1]),
                         locked=d in ss.answered)
        count = ss.answered.get(d, P["mistakes"].get(str(d), [0])[0])
        st.caption("Fixed! This question is finished." if count >= NEEDED else
                   f"{count} of {NEEDED} right answers. " + ("It comes back tomorrow." if d in ss.answered else ""))
    if later:
        st.caption(f"{later} more {'question comes' if later == 1 else 'questions come'} back tomorrow.")


def page_review():
    st.header("Review")
    st.subheader("Words")
    review_words()
    st.subheader("My mistakes")
    st.write(f"Answer each question correctly on {NEEDED} different days to finish it.")
    review_mistakes()


def story(week, where):
    if week > len(STORIES):
        return
    title, text, quiz = STORIES[week - 1]
    st.subheader(f"Story {week}: {title}")
    st.write("Read the questions first. Then listen two times, and answer.")
    with st.container(key=f"card_story{where}{week}"):
        say(text, stop=True)
        if st.toggle("Show the text", key=f"st{where}{week}"):
            st.markdown(f'<div class="story">{esc(text)}</div>', unsafe_allow_html=True)
    for i, (q, good, *bad) in enumerate(quiz):
        choice(f"sq{where}{week}_{i}", q, [good] + bad, good, week * 10 + i, ("", ""))
    st.caption("Now close the text and tell the story aloud in your own words.")


def tokens(text):
    return re.findall(r"[a-z0-9']+", text.lower().replace("’", "'"))


def compare(typed, target):
    """Mark each word of the target green if typed, red if wrong or missing."""
    a, b = tokens(typed), tokens(target)
    words = [w for w in target.split() if tokens(w)]
    ok = [False] * len(b)
    for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        ok[m.b:m.b + m.size] = [True] * m.size
    if a == b:
        return True, ""
    out, i = [], 0
    for w in words:
        n = len(tokens(w))
        style = "good" if all(ok[i:i + n]) else "bad"
        out.append(f'<span style="text-decoration:none" class="{style}">{esc(w)}</span>')
        i += n
    return False, " ".join(out)


# (pattern, correct form, reason in Arabic): simple rules, not AI
RULES = [
    (r"\b(?:go|goes|went|going) to shopping\b", "go shopping / went shopping", "لا نضع to قبل shopping."),
    (r"\bto (?:bought|went|did|made|saw|took|gave|ate|told|came|wrote|got|had|was|were)\b", "to + buy / go / do…", "بعد to يأتي الفعل في صورته الأصلية."),
    (r"\bsince (?:\w+ )?(?:years?|months?|weeks?|days?|hours?|minutes?)\b(?! ago)", "for three months", "مع المدة نستخدم for، ومع نقطة البداية since."),
    (r"\byesterday,? (?:it'?s|it is|i am|i'm|he is|she is|we are|they are|is|are)\b", "yesterday … was / were", "أمس زمن ماضٍ، فنستخدم was أو were."),
    (r"\b(?:did not|didn't|did) (?:i |you |he |she |we |they |it )?(?:went|bought|saw|ate|made|took|came|told|got|had|was|were)\b", "didn't go / did you go", "بعد did يعود الفعل إلى أصله."),
    (r"\b(?:he|she|it) (?:have|do|go|like|want|need|work|live|make|say)\b", "he has / she does / it goes", "مع he/she/it نضيف s للفعل في المضارع."),
    (r"\b(?:he|she|it) don't\b", "he doesn't / she doesn't", "مع he/she/it نستخدم doesn't."),
    (r"\b(?:i|we|you|they) (?:has|does|goes|likes|wants|needs)\b", "I have / they go", "مع I/you/we/they لا نضيف s."),
    (r"\bi (?:is|are)\b|\b(?:you|we|they) (?:is|am|was)\b|\b(?:he|she|it) (?:are|am|were)\b", "I am, you are, he is / was, were", "الفعل لا يوافق الفاعل."),
    (r"\bmakes? sense for\b", "makes sense to me", "نقول make sense to."),
    (r"\banother (?:questions|things|problems|words|days|people)\b", "another question", "بعد another يأتي اسم مفرد."),
    (r"\bmany (?:time|money|water|information|work|homework|advice)\b", "much time / a lot of time", "هذه أسماء غير معدودة."),
    (r"\b(?:informations|advices|homeworks|furnitures|equipments|childs|peoples|mans|womans)\b", "information, advice, children, people…", "هذه الكلمة لا تُجمع بهذا الشكل."),
    (r"\b(?:can|should|must|will|could|would|might) to\b", "can go / should rest", "لا نضع to بعد هذه الأفعال."),
    (r"\bmore (?:better|easier|bigger|faster|cheaper|older|worse|happier)\b", "better / easier", "لا نجمع more مع صيغة er."),
    (r"\bgood (?:in|on) (?:math|english|drawing|cooking|\w+ing)\b", "good at", "نقول good at."),
    (r"\b(?:enjoy|enjoyed|enjoys|finish|finished|avoid) to\b", "enjoy learning", "بعد هذه الأفعال نستخدم ing."),
    (r"\bi (?:agree|am agree) (?:for|to) you\b|\bi am agree\b", "I agree with you", "agree فعل، فلا نضع am قبله."),
    (r"\b(\w+) \1\b", "one word only", "الكلمة مكرّرة."),
    (r"(?<![A-Za-z'’])i(?![A-Za-z.])", "I", "الضمير I يُكتب دائمًا بحرف كبير."),
]


def check_writing(text):
    found = []
    text = text.replace("’", "'")
    for n, (pattern, fix, why) in enumerate(RULES):
        m = re.search(pattern, text, 0 if n == len(RULES) - 1 else re.I)
        if m and m.group(0).lower() not in ("had had", "that that"):
            found.append((m.group(0), fix, why))
    if re.search(r"(?:^|(?<!\.)[.!?]\s+)(?!i\b)[a-z]", text):
        found.append(("small letter", "Capital letter", "تبدأ الجملة بحرف كبير."))
    if text.strip() and text.strip()[-1] not in ".!?\"":
        found.append(("no full stop", "Add . or ? or !", "تنتهي الجملة بعلامة ترقيم."))
    return found


# ---------------------------------------------------------------- recordings
# Recordings stay on the device, in the browser's IndexedDB. They are never sent to the server.
VOICE_JS = """<style>@import url("https://fonts.googleapis.com/css2?family=Readex+Pro:wght@300..700&display=swap");
body{margin:0;font:15px "Readex Pro",sans-serif;color:#465574}
button{font:500 15px "Readex Pro",sans-serif;padding:9px 18px;margin:0 8px 8px 0;border:0;border-radius:99px;background:#dae2ee;color:#1b2a4a;cursor:pointer}
button.main{background:#c2183f;color:#fff;padding:12px 22px}button.on{background:#1b2a4a;color:#fff}audio{width:100%;margin:8px 0}
.rec{background:#fff;border-radius:16px;padding:14px 16px;margin-bottom:12px}b{font-size:17px;font-weight:600;color:#1b2a4a}
</style><div id="app"></div><script>
const app = document.getElementById("app");
const open = () => new Promise((ok, no) => {
  const r = indexedDB.open("english365", 1);
  r.onupgradeneeded = () => r.result.createObjectStore("voice", {keyPath: "day"});
  r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
});
async function db(mode, fn) {
  const d = await open();
  try {
    return await new Promise((ok, no) => {
      const t = d.transaction("voice", mode), q = fn(t.objectStore("voice"));
      t.oncomplete = () => ok(q.result); t.onerror = t.onabort = () => no(t.error);
    });
  } finally { d.close(); }
}
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };
const clock = s => Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
function card(r, title, refresh) {
  const box = el("div", "", "rec"), blob = new Blob([r.data], {type: r.type}), url = URL.createObjectURL(blob);
  const audio = el("audio"); audio.controls = true; audio.src = url;
  const save = el("button", "Download"), del = el("button", "Delete");
  save.onclick = () => { const a = el("a"); a.href = url;
    a.download = "english365-day" + r.day + (r.type.includes("mp4") ? ".m4a" : r.type.includes("ogg") ? ".ogg" : ".webm"); a.click(); };
  del.onclick = async () => {
    if (!del.dataset.sure) { del.dataset.sure = 1; del.textContent = "Tap again to delete"; del.className = "on"; return; }
    await db("readwrite", s => s.delete(r.day)); refresh();
  };
  box.append(el("b", title), el("div", r.date + ", " + clock(r.seconds)), audio, save, del);
  return box;
}
const failed = () => app.replaceChildren(el("p", "This browser cannot save recordings. Try a normal window, not a private one."));
</script>"""

RECORDER_JS = """<script>
const DAY = __DAY__, LIMIT = 300;
async function show(message) {
  const old = await db("readonly", s => s.get(DAY));
  const rec = el("button", old ? "Record again (replaces this one)" : "● Record", "main"), note = el("div", message || "");
  app.replaceChildren(rec, note);
  if (old) app.append(card(old, "Day " + DAY, show));
  rec.onclick = async () => {
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
    catch (e) { note.textContent = "Please allow the microphone for this website, then try again."; return; }
    const m = new MediaRecorder(stream), parts = [], start = Date.now();
    const secs = () => Math.round((Date.now() - start) / 1000);
    m.ondataavailable = e => parts.push(e.data);
    const timer = setInterval(() => { rec.textContent = "■ Stop  " + clock(secs()); if (secs() >= LIMIT) stop(); }, 250);
    const stop = () => { if (m.state !== "inactive") m.stop(); };
    m.onstop = async () => {
      const seconds = secs(); clearInterval(timer); stream.getTracks().forEach(t => t.stop());
      const blob = new Blob(parts, {type: m.mimeType || "audio/webm"}), d = new Date();
      const date = [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(n => String(n).padStart(2, "0")).join("-");
      const row = {day: DAY, date, seconds, type: blob.type, data: await blob.arrayBuffer()};
      try {
        await db("readwrite", s => s.put(row));
        if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
        show("Saved on this device.");
      } catch (e) {
        await show("Not saved: the browser storage is full or blocked. Download it now if you want to keep it.");
        app.append(card(row, "New recording (not saved)", show));
      }
    };
    m.start(); rec.className = "on"; rec.textContent = "■ Stop  0:00"; rec.onclick = stop;
  };
}
show().catch(failed);
</script>"""

LIST_JS = """<script>
async function show() {
  const all = await db("readonly", s => s.getAll());
  app.replaceChildren();
  if (!all.length) { app.append(el("p", "No recordings yet. Record yourself in the Speak step.")); return; }
  if (all.length > 1) {
    app.append(el("p", "Compare: your first and your latest"));
    app.append(card(all[0], "First: Day " + all[0].day, show), card(all[all.length - 1], "Latest: Day " + all[all.length - 1].day, show));
    if (all.length > 2) app.append(el("p", "All the others"));
    all.slice(1, -1).reverse().forEach(r => app.append(card(r, "Day " + r.day, show)));
  } else app.append(card(all[0], "Day " + all[0].day, show));
}
show().catch(failed);
</script>"""


# ---------------------------------------------------------------- the six steps
def step_words(d, L):
    st.subheader("New words")
    for word, meaning, example in L["words"]:
        with st.container(key=f"card_w{d}_{L['words'].index((word, meaning, example))}"):
            st.markdown(f'<div class="word"><b>{esc(word)}</b><span dir="rtl">{esc(meaning)}</span></div>'
                        f'<div class="eg">{esc(example)}</div>', unsafe_allow_html=True)
            say(f"{word}. {example}")
    st.subheader("Do you remember?")
    review_words()


def step_grammar(d, L):
    name, rule, wrong, right = L["grammar"]
    st.subheader(name)
    with st.container(key=f"card_rule{d}"):
        ar(rule)
        st.markdown(f'<span class="bad">{esc(wrong)}</span><br><span class="good">{esc(right)}</span>',
                    unsafe_allow_html=True)
        say(right)
    st.subheader("Choose the right word")
    for r in [d] + past(d, (2, 9, 30)):
        key = f"gr{d}_{r}"
        grammar_question(key, r, d * 7 + r, note_mistake, (key, lesson(r)["quiz"][1], r))


def step_listen(d, L):
    if d % 7 == 0:
        story(d // 7, "day")
    if d % 7 in (3, 6):
        with st.container(key=f"card_bbc{d}"):
            st.markdown('<div class="task">Hear real people today</div>', unsafe_allow_html=True)
            st.write("Choose one short episode. Listen once, then read the text while you listen again.")
            st.link_button("Open 6 Minute English (BBC)",
                           "https://www.bbc.co.uk/learningenglish/english/features/6-minute-english")
    st.subheader("Listen and write")
    st.write("Listen first. Then type exactly what you hear.")
    lines = [lesson(r)["words"][(d + r) % 2][2] for r in past(d, (1, 4))] or [L["words"][0][2]]
    lines.append(lesson(max(1, d - 2))["talk"][1])
    for i, line in enumerate(lines):
        with st.container(key=f"card_li{d}_{i}"):
            say(line)
            typed = st.text_input(f"Sentence {i + 1}: type what you hear", key=f"li{d}_{i}", autocomplete="off")
            if typed:
                ok, marked = compare(typed, line)
                if ok:
                    st.success("Perfect, every word!")
                else:
                    st.markdown(f"Red words were wrong or missing:<br>{marked}", unsafe_allow_html=True)


def step_talk(d, L):
    st.subheader("Conversation")
    st.write("Play the question, answer aloud, then look at an example answer.")
    for i, r in enumerate([d] + past(d, (1, 5))):
        q, a = lesson(r)["talk"]
        if i == 1:
            st.subheader("Again, from memory")
        with st.container(key=f"card_ta{d}_{r}"):
            st.markdown(f'<div class="bubble them">{esc(q)}</div>', unsafe_allow_html=True)
            say(q)
            if st.toggle("Show an example answer", key=f"ta{d}_{r}"):
                st.markdown(f'<div class="bubble me">{esc(a)}</div>', unsafe_allow_html=True)
                say(a)


def step_speak(d, L):
    seconds = 30 if d <= 90 else 60 if d <= 200 else 90 if d <= 300 else 120
    st.subheader("Be an echo")
    st.write("Listen, then repeat at once with the same speed and music. Compare the two voices.")
    for i, line in enumerate((L["grammar"][3], L["talk"][1])):
        with st.container(key=f"card_sh{d}_{i}"):
            st.markdown(f'<div class="eg">{esc(line)}</div>', unsafe_allow_html=True)
            shadow(line)
    st.subheader("Two similar sounds")
    with st.container(key=f"card_pair{d}"):
        sound_pair(PAIRS[(d - 1) // 2 % len(PAIRS)])
    st.subheader("Speak")
    with st.container(key=f"card_sp{d}"):
        st.markdown(f'<div class="task">{esc(L["speak"])}</div>', unsafe_allow_html=True)
        st.write(f"Speak for **{seconds} seconds**. Try to use **{L['words'][0][0]}** and **{L['words'][1][0]}**.")
    st.iframe(VOICE_JS + RECORDER_JS.replace("__DAY__", str(d)), height=250)
    st.caption("Your recording is saved in this browser. Hear them all in My work.")
    for i, t in enumerate(("I spoke without reading", "I used one new word", "I checked my verbs: past or present?")):
        st.checkbox(t, key=f"sc{d}_{i}")


def save_writing(d):
    P["writing"][str(d)] = ss.get(f"wr{d}", "")


def step_write(d, L):
    goal = 3 if d <= 60 else 5 if d <= 180 else 8
    st.subheader("Write")
    with st.container(key=f"card_wr{d}"):
        st.markdown(f'<div class="task">{esc(L["write"])}</div>', unsafe_allow_html=True)
    ss.setdefault(f"wr{d}", P["writing"].get(str(d), ""))
    text = st.text_area(f"Write about {goal} sentences or more", key=f"wr{d}", height=180, max_chars=5000,
                        on_change=save_writing, args=(d,))
    st.button("Save and check my writing", key=f"wb{d}", on_click=save_writing, args=(d,))
    if text.strip():
        st.caption(f"{len(tokens(text))} words")
        problems = check_writing(text)
        for bad, fix, why in problems:
            st.warning(f"**{bad}** → **{fix}**")
            ar("السبب: " + why)
        if not problems:
            st.success("I found none of the common mistakes.")
        st.caption("This check uses simple rules. It finds common mistakes, not every mistake.")


STEPS = {"Words": step_words, "Grammar": step_grammar, "Listen": step_listen,
         "Talk": step_talk, "Speak": step_speak, "Write": step_write}


# ---------------------------------------------------------------- pages
def complete(d):
    P["done"].setdefault(str(d), today().isoformat())
    plan_words(P, d, today())
    ss.just_done = d


def go_to(d):
    ss.day, ss.page = d, "Today"
    ss.pop("just_done", None)


def page_practice():
    d = ss.day
    L = lesson(d)
    n = streak()
    streak_text = f"<b>{n} {'day' if n == 1 else 'days'}</b> in a row" if n else "Finish today to add a stitch"
    st.html(HERO_CSS + f'<div class="hero"><div class="t"><div class="day">Day {d} of {TOTAL}</div>'
            f'<h1>{esc(L["topic"])}</h1><div class="topic" lang="ar">{esc(L["ar"])}</div>'
            f'<div class="n">{streak_text}</div></div>{embroidery(d)}</div>')
    for tab, step in zip(st.tabs(list(STEPS)), STEPS.values()):
        with tab:
            step(d, L)
    st.write("")
    if str(d) in P["done"]:
        st.success(f"Day {d} is finished. You added a stitch!")
        if d < TOTAL:
            st.button(f"Go to Day {d + 1}", on_click=go_to, args=(d + 1,), type="primary", width="stretch")
        elif ss.get("just_done") == d:
            st.balloons()
    else:
        st.button(f"I finished Day {d}", on_click=complete, args=(d,), type="primary", width="stretch")


def page_days():
    st.header("All days")
    st.html(HERO_CSS + f'<div class="hero year">{embroidery(ss.day)}<div>Every finished day adds one stitch. '
            f'<b>{len(P["done"])} of {TOTAL}</b> are done.</div></div>')
    weeks = [f"Week {w + 1}: {LESSONS[w * 7]['topic']}" for w in range(52)] + ["Day 365"]
    st.caption("You can rest one day a week. It does not break your days in a row.")
    w = st.selectbox("Choose a week", range(53), index=(ss.day - 1) // 7, format_func=lambda i: weeks[i])
    for d in range(w * 7 + 1, min(w * 7 + 7, TOTAL) + 1):
        words = ", ".join(x[0] for x in lesson(d)["words"])
        st.button(f"Day {d}: {words}", key=f"go{d}",
                  icon=":material/check_circle:" if str(d) in P["done"] else ":material/circle:", on_click=go_to, args=(d,), width="stretch")
    if w < 52 and str(w * 7 + 1) in P["done"]:
        story(w + 1, "week")


def page_work():
    st.header("My work")
    writing, voice = st.tabs(["Writing", "Voice"])
    with writing:
        page_writing()
    with voice:
        page_voice()


def page_writing():
    items = [(int(k), v) for k, v in P["writing"].items() if v.strip()]
    if not items:
        st.info("Your texts will appear here after you write one.")
    for d, text in sorted(items, reverse=True):
        with st.expander(f"Day {d}: {lesson(d)['write']}"):
            st.text(text)


def page_voice():
    st.write("Recordings are saved in this browser only. Download the ones you want to keep, "
             "because clearing the browser data deletes them.")
    st.iframe(VOICE_JS + LIST_JS, height=620)


def restore():
    try:
        data = json.loads(ss.backup.getvalue().decode("utf-8"))
        if not isinstance(data, dict) or "done" not in data:
            raise ValueError
    except (ValueError, AttributeError):
        ss.restore_msg = "This is not an English 365 backup file."
        return
    for k in [k for k in ss if str(k).startswith("wr")]:
        del ss[k]
    ss.progress = clean_progress(data)
    ss.pop("day", None)
    ss.restore_msg = "Your progress is back."


def page_backup():
    st.header("Backup")
    st.write("Your progress is saved in this browser only. Download a copy sometimes, "
             "or to move to another phone or computer. Recordings are not in this copy: "
             "download them in My work.")
    st.download_button("Download my progress", json.dumps(P, ensure_ascii=False),
                       f"english365-{today()}.json", "application/json")
    if st.file_uploader("Restore from a copy", type="json", key="backup"):
        st.button("Restore (replaces the progress here)", on_click=restore)
    if msg := ss.pop("restore_msg", None):
        st.info(msg)


PAGES = {"Today": page_practice, "Review": page_review, "Days": page_days, "My work": page_work,
         "Backup": page_backup}
ss.page = ss.get("page") or "Today"
page = st.segmented_control("Menu", list(PAGES), key="page", label_visibility="collapsed")
PAGES[page or "Today"]()
