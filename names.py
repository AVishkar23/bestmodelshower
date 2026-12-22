"""Turns source model names into readable ones, and decides when two names are the same model."""
import re

EFFORT = r"(?:thinking(?:-\d+k)?|xhigh|high|max|medium|low|minimal|high-fidelity)"
CASE = {"gpt": "GPT", "chatgpt": "ChatGPT", "glm": "GLM", "mimo": "MiMo", "minimax": "MiniMax", "deepseek": "DeepSeek",
        "mai": "MAI", "happyhorse": "HappyHorse", "ltx": "LTX", "ai": "AI", "xhigh": "xHigh"}


def _word(w):
    if w in CASE:
        return CASE[w]
    if re.fullmatch(r"a?\d+b", w):        # sizes such as 235b
        return w.upper()
    if re.fullmatch(r"o\d.*|\d.*", w):
        return w
    return w[:1].upper() + w[1:]


def split(raw):
    """'GPT-6.3 Astra (Max)' -> ('GPT-6.3 Astra', 'Max'). Slugs such as
    'claude-opus-4-6-thinking' come out as ('Claude Opus 4.6', 'Thinking')."""
    s = re.sub(r"\s*\[[^\]]*\]", "", (raw or "").strip())
    notes = re.findall(r"\(([^)]*)\)", s)
    s = re.sub(r"\s*\([^)]*\)", "", s).strip()
    if s and s == s.lower() and " " not in s:
        s, more = _from_slug(s)
        notes = [] if any(re.fullmatch(r"\d{8}", n) for n in notes) else [_note(n) for n in notes]
        notes = more + notes
    return s or (raw or "").strip(), ", ".join(notes)


def _note(n):
    return " ".join(_word(w) for w in n.replace("-", " ").split())


def _from_slug(s):
    notes = []
    s = re.sub(r"-(?:\d{4}-\d{2}-\d{2}|20\d{6})(?=-|$)", "", s)
    s = re.sub(r"-(?:generate-\d+|multi-agent|latest|search|grounding|audio)(?=-|$)", "", s)
    s = re.sub(r"-(?:preview|beta\d*)(?=-|$)", "", s)
    s = re.sub(r"-(?:0\d|1[0-2])[0-3]\d$", "", s)
    m = re.search(r"-(\d{3,4}p|\dk)$", s)
    if m:
        notes.append(m[1])
        s = s[:m.start()]
    if not s.startswith("qwen"):          # "max" is part of Qwen's model names
        m = re.search(rf"-({EFFORT})$", s)
        if m:
            notes.insert(0, _note(re.sub(r"-\d+k$", "", m[1])))
            s = s[:m.start()]
    s = re.sub(r"(?<=-)(\d)-(\d)(?=-|$)", r"\1.\2", s)
    s = re.sub(r"^(wan|qwen)(\d)", r"\1-\2", s)
    words = [_word(w) for w in s.split("-")]
    out = words[0]
    for prev, w in zip(words, words[1:]):
        gpt = prev in ("GPT", "GLM") or (prev == "ChatGPT" and w[0].isdigit()) or (words[0] == "GPT" and prev == "Image" and w[0].isdigit())
        out += ("-" if gpt else " ") + w
    return out, notes


def same_key(name):
    """Key shared by every setting and spelling of one model."""
    return re.sub(r"[^a-z0-9.]", "", split(name)[0].lower())


def listed(key, ranked):
    """Whether a ranking holds this model, allowing for a family name in front
    ('Gemini Nano Banana 3' for 'Nano Banana 3') and for a full date behind."""
    short = lambda k: re.sub(r"20\d\d(\d{4})$", r"\1", k)
    key = short(key)
    return any(r == key or (len(key) > 7 and r.endswith(key)) for r in map(short, ranked))


def org_key(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())
