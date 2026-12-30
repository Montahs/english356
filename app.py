"""English 365: one year of daily English practice. No AI, no API keys, no database."""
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

TOTAL = 365
TZ = ZoneInfo("Asia/Qatar")
st.set_page_config(page_title="English 365", page_icon="📘", layout="centered")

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


def clean_progress(raw):
    """Accept only the shape we expect, so a damaged file cannot break the app."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"done": {}, "writing": {}}
    for name in out:
        items = raw.get(name)
        for k, v in (items.items() if isinstance(items, dict) else []):
            if str(k).isdigit() and 1 <= int(k) <= TOTAL and isinstance(v, str):
                if name == "done":
                    try:
                        dt.date.fromisoformat(v)
                    except ValueError:
                        continue
                out[name][str(int(k))] = v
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
    dates = {dt.date.fromisoformat(v) for v in P["done"].values()}
    day = today() if today() in dates else today() - dt.timedelta(days=1)
    n = 0
    while day in dates:
        n, day = n + 1, day - dt.timedelta(days=1)
    return n


if "day" not in ss:
    ss.day = next_day()

# ---------------------------------------------------------------- helpers
st.markdown("""<style>
.ar{direction:rtl;text-align:right;font-size:1.05rem;line-height:1.9}
.card{border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:.8rem 1rem;margin:.3rem 0}
.big{font-size:1.35rem;font-weight:650}
.bad{color:#d1383d;text-decoration:line-through}.good{color:#16915a;font-weight:650}
</style>""", unsafe_allow_html=True)
esc = html.escape


def say(text):
    """Two buttons that read the text aloud with the browser's own voice."""
    js = json.dumps(text).replace("<", "\\u003c")
    st.iframe(f"""<style>body{{margin:0}}button{{font:600 15px sans-serif;padding:9px 16px;margin-right:8px;
border:0;border-radius:9px;background:#2563c9;color:#fff;cursor:pointer}}button+button{{background:#52657f}}</style>
<button onclick="go(.95)">▶ Listen</button><button onclick="go(.6)">Slowly</button><script>
function go(rate){{const s=speechSynthesis;s.cancel();const u=new SpeechSynthesisUtterance({js});
u.lang="en-US";u.rate=rate;const v=s.getVoices().find(v=>v.lang.replace("_","-")=="en-US");if(v)u.voice=v;s.speak(u)}}
speechSynthesis.getVoices();</script>""", height=44)


def ar(text):
    st.markdown(f'<div class="ar">{esc(text)}</div>', unsafe_allow_html=True)


def past(day, gaps):
    return [day - g for g in gaps if day - g >= 1]


def choice(key, label, options, answer, seed, explain):
    """A multiple-choice question with instant feedback."""
    options = options[:]
    random.Random(seed).shuffle(options)
    pick = st.radio(label, options, index=None, key=key, horizontal=True)
    if pick == answer:
        st.success("Correct! " + explain[0])
    elif pick:
        st.error(f"Not “{pick}”. The answer is “{answer}”. " + explain[0])
        if explain[1]:
            ar("السبب: " + explain[1])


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
VOICE_JS = """<style>
body{margin:0;font:15px sans-serif;color:#7a8594}
button{font:600 15px sans-serif;padding:9px 16px;margin:0 8px 8px 0;border:0;border-radius:9px;background:#52657f;color:#fff;cursor:pointer}
button.main{background:#2563c9}button.on{background:#c93440}audio{width:100%;margin:6px 0}
.rec{border:1px solid rgba(128,128,128,.4);border-radius:12px;padding:10px 12px;margin-bottom:10px}b{font-size:16px}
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
  box.append(el("b", title), el("div", r.date + " · " + clock(r.seconds)), audio, save, del);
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
        st.markdown(f'<div class="card"><span class="big">{esc(word)}</span>'
                    f'<div class="ar">{esc(meaning)}</div>{esc(example)}</div>', unsafe_allow_html=True)
        say(f"{word}. {example}")
    old = past(d, (1, 3, 7, 14, 30, 60, 120))[:5]
    if old:
        st.subheader("Do you remember?")
        pool = [w for x in LESSONS for w in x["words"]]
        for r in old:
            word, meaning, example = lesson(r)["words"][d % 2]
            rng = random.Random(d * 1000 + r)
            others = rng.sample([w[0] for w in pool if w[0] != word and w[1] != meaning], 3)
            choice(f"rev{d}_{r}", meaning, [word] + others, word, d + r, (example, ""))


def step_grammar(d, L):
    name, rule, wrong, right = L["grammar"]
    st.subheader(name)
    ar(rule)
    st.markdown(f'<div class="card"><span class="bad">{esc(wrong)}</span><br>'
                f'<span class="good">{esc(right)}</span></div>', unsafe_allow_html=True)
    say(right)
    for r in [d] + past(d, (2, 9, 30)):
        q, good, *bad = lesson(r)["quiz"]
        full = q.replace("___ ", "").capitalize() if good == "—" else q.replace("___", good)
        choice(f"gr{d}_{r}", q.replace("___", "\\_\\_\\_"), [good] + bad, good, d * 7 + r,
               (full, lesson(r)["grammar"][1]))


def step_listen(d, L):
    st.subheader("Listen and write")
    st.write("Listen first. Then type exactly what you hear.")
    lines = [lesson(r)["words"][(d + r) % 2][2] for r in past(d, (1, 4))] or [L["words"][0][2]]
    lines.append(lesson(max(1, d - 2))["talk"][1])
    for i, line in enumerate(lines):
        st.markdown(f"**Sentence {i + 1}**")
        say(line)
        typed = st.text_input("Type what you hear", key=f"li{d}_{i}", autocomplete="off")
        if typed:
            ok, marked = compare(typed, line)
            if ok:
                st.success("Perfect, every word!")
            else:
                st.markdown(f"Red words were wrong or missing: {marked}", unsafe_allow_html=True)


def step_talk(d, L):
    st.subheader("Conversation")
    st.write("Play the question, answer aloud, then look at an example answer.")
    for i, r in enumerate([d] + past(d, (1, 5))):
        q, a = lesson(r)["talk"]
        st.markdown(f"**{'New' if i == 0 else 'Again, without looking'}**")
        st.markdown(f'<div class="card">💬 {esc(q)}</div>', unsafe_allow_html=True)
        say(q)
        if st.toggle("Show an example answer", key=f"ta{d}_{r}"):
            st.markdown(f'<div class="card">{esc(a)}</div>', unsafe_allow_html=True)
            say(a)


def step_speak(d, L):
    seconds = 30 if d <= 90 else 60 if d <= 200 else 90 if d <= 300 else 120
    st.subheader("Speak")
    st.markdown(f'<div class="card big">{esc(L["speak"])}</div>', unsafe_allow_html=True)
    st.write(f"Goal: **{seconds} seconds**. Try to use: *{L['words'][0][0]}*, *{L['words'][1][0]}*.")
    st.iframe(VOICE_JS + RECORDER_JS.replace("__DAY__", str(d)), height=240)
    st.caption("Your recording is saved in this browser. Hear them all in My voice.")
    for i, t in enumerate(("I spoke without reading", "I used one new word", "I checked my verbs: past or present?")):
        st.checkbox(t, key=f"sc{d}_{i}")


def save_writing(d):
    P["writing"][str(d)] = ss.get(f"wr{d}", "")


def step_write(d, L):
    goal = 3 if d <= 60 else 5 if d <= 180 else 8
    st.subheader("Write")
    st.markdown(f'<div class="card big">{esc(L["write"])}</div>', unsafe_allow_html=True)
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
    ss.just_done = d


def go_to(d):
    ss.day, ss.page = d, "Practice"
    ss.pop("just_done", None)


def page_practice():
    d = ss.day
    L = lesson(d)
    st.markdown(f"**Day {d}** of {TOTAL} · Completed: **{len(P['done'])}** · Streak: **{streak()}** 🔥")
    st.header(L["topic"])
    ar(L["ar"])
    for tab, step in zip(st.tabs(list(STEPS)), STEPS.values()):
        with tab:
            step(d, L)
    st.divider()
    if str(d) in P["done"]:
        st.success(f"Day {d} is complete. Well done!")
        if d < TOTAL:
            st.button(f"Go to Day {d + 1}", on_click=go_to, args=(d + 1,), type="primary")
        elif ss.get("just_done") == d:
            st.balloons()
    else:
        st.button(f"I finished Day {d}", on_click=complete, args=(d,), type="primary")


def page_days():
    st.header("All days")
    st.progress(len(P["done"]) / TOTAL, f"{len(P['done'])} of {TOTAL} days")
    weeks = [f"Week {w + 1}: {LESSONS[w * 7]['topic']}" for w in range(52)] + ["Day 365"]
    w = st.selectbox("Choose a week", range(53), index=(ss.day - 1) // 7, format_func=lambda i: weeks[i])
    for d in range(w * 7 + 1, min(w * 7 + 7, TOTAL) + 1):
        words = ", ".join(x[0] for x in lesson(d)["words"])
        st.button(f"{'✅' if str(d) in P['done'] else '⬜'} Day {d}: {words}", key=f"go{d}",
                  on_click=go_to, args=(d,), width="stretch")


def page_writing():
    st.header("My writing")
    items = [(int(k), v) for k, v in P["writing"].items() if v.strip()]
    if not items:
        st.info("Your texts will appear here after you write one.")
    for d, text in sorted(items, reverse=True):
        with st.expander(f"Day {d}: {lesson(d)['write']}"):
            st.text(text)


def page_voice():
    st.header("My voice")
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
             "download them in My voice.")
    st.download_button("Download my progress", json.dumps(P, ensure_ascii=False),
                       f"english365-{today()}.json", "application/json")
    if st.file_uploader("Restore from a copy", type="json", key="backup"):
        st.button("Restore (replaces the progress here)", on_click=restore)
    if msg := ss.pop("restore_msg", None):
        st.info(msg)


PAGES = {"Practice": page_practice, "All days": page_days, "My writing": page_writing, "My voice": page_voice,
         "Backup": page_backup}
ss.setdefault("page", "Practice")
page = st.segmented_control("Menu", list(PAGES), key="page", label_visibility="collapsed")
PAGES[page or "Practice"]()
