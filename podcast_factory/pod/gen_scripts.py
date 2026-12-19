import json, re, os, sys
from vllm import LLM, SamplingParams

SEG = 10
OUT = "/workspace/scripts"
SYS = """You write natural, specific spoken dialogue for an English-language podcast. Two fictional speakers:
HOST (Maya): curious, warm, a bit skeptical, pushes for concrete detail.
GUEST (Daniel): practical, plain-spoken, dry humor. He is simply a regular guest: never give either speaker a job title, credential, client, employer or past career.
Rules:
- Every line starts with "HOST:" or "GUEST:". Nothing else: no headings, markdown, stage directions or music cues.
- Never invent statistics, studies, quotes, named real people, or personal success stories. Illustrate with clearly hypothetical examples ("say someone takes home three thousand a month").
- Predictions are scenarios with uncertainty, never certainties. No guaranteed income or investment returns, and no specific securities.
- Write numbers and symbols as spoken words. No URLs, no emoji, no abbreviations that sound odd aloud.
- Amounts in examples must be realistic and the arithmetic must add up.
- Never mention a website, sponsor, newsletter, social media or show notes.
- Never refer to the segment, outline or plan, and never announce what comes next.
- Guest turns are often three to six sentences with real reasoning; HOST reacts to the specific point, pushes back, or supplies a counterexample instead of paraphrasing it.
- Do not start turns with Exactly, Definitely, Absolutely, Right, Got it, Interesting, Makes sense, Sure, Spot on, or That is a great/good/fair point.
- Vary turn length. Sometimes disagree. Work through examples step by step. Avoid filler praise such as "absolutely" or "great point", and do not repeat points already made.
- Occasionally (at most twice) use <laugh>, <chuckle> or <sigh>."""
ALLOWED = re.compile(r"<(?!(?:laugh|chuckle|sigh)>)[^>]*>")
TRANS = {0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: ", ", 0x2014: ", "}


FILL = re.compile(r"^(?:(?:exactly|definitely|absolutely|right|got it|interesting|makes sense|that makes sense|spot on|for sure|totally|precisely|of course|that's a (?:great|good|fair|valid|excellent) (?:point|example|question|idea)|great (?:point|question)|good (?:point|question))[.,!]+\s*)+(?:(?:and|so)\s+)?", re.I)
BAD = re.compile(r"stud(?:y|ies) (?:show|found|suggest|have)|according to|research (?:shows|suggests|found)|statistics|surveys? (?:show|found)|our website|show notes|subscribe|social media pages?|guaranteed (?:income|return|profit)|seasoned|financial (?:advisor|expert|planner) (?:who|with)|years of experience|my clients?|one of my|next segment|this segment|our plan|\d+\s*%", re.I)


def clean(x):
    x = re.sub(r"50\s*[/-]\s*30\s*[/-]\s*20", "fifty thirty twenty", x)
    y = FILL.sub("", x)
    keep = [q for q in re.split(r"(?<=[.!?])\s+", y) if not BAD.search(q)]
    y = " ".join(keep).strip()
    return y[:1].upper() + y[1:]


def fix(s):
    return re.sub(r"\b[Aa]i\b", "AI", s)


def parse(t):
    r = []
    for line in t.splitlines():
        m = re.match(r"^\W*(HOST|GUEST)(?:\s*\([^)]*\))?\W*?:[\s*]*(.+)$", line.strip())
        if not m:
            continue
        x = ALLOWED.sub("", m[2])
        x = re.sub(r"\[[^\]]*\]|\([^)]*\)|[*_#`]", "", x).translate(TRANS)
        x = re.sub(r"\s+", " ", re.sub(r"[^\x20-\x7e]", "", x)).strip()
        x = clean(x)
        if len(re.findall(r"[A-Za-z]+", x)) >= 2:
            r.append([m[1], x])
    return r


def wc(e):
    return sum(len(t.split()) for _, t in e["turns"])


def seg_prompt(e, i, words, extra=False):
    tail = "\n".join(f"{s}: {t}" for s, t in e["turns"][-8:])
    plan = "\n".join(f"{k+1}. {b}" for k, b in enumerate(e["beats"]))
    if extra:
        where = "Continue the conversation with a fresh, detailed hypothetical worked example and one listener objection not yet covered. Do not say goodbye."
    elif i == 0:
        where = "This is the opening. Start with a hook, then HOST briefly introduces the show and Daniel, then go into the segment."
    elif i == SEG - 1:
        where = "This is the ending: recap, one action for the week, a reminder that this is general information rather than financial advice, and sign off."
    else:
        where = "This is the middle of the episode. Continue directly: no greeting, no introduction, no summary, no goodbye."
    beat = "bonus example" if extra else e["beats"][i]
    return f"""Episode: "{e['title']}"
Full plan (for context, do not jump ahead):
{plan}

Dialogue so far ends with:
{tail or '(nothing yet)'}

Write ONLY this segment now: {beat}
{where}
Length: about {words} words, roughly {max(6, words // 45)} turns. Develop it in depth."""


def main():
    n = int(sys.argv[1])
    target = int(sys.argv[2]) if len(sys.argv) > 2 else 5430
    os.makedirs(OUT, exist_ok=True)
    eps = [e for e in json.load(open("/workspace/topics.json"))[:n]
           if not os.path.exists(f"{OUT}/{e['id']}.json")]
    if not eps:
        print("SCRIPTS_OK nothing to do")
        return
    for e in eps:
        e["title"], e["topic"] = fix(e["title"]), fix(e["topic"])
    llm = LLM("/workspace/qwen32", gpu_memory_utilization=0.93, max_model_len=8192,
              enable_prefix_caching=True, seed=7)

    def chat(prompts, mt, temp=0.8):
        p = SamplingParams(temperature=temp, top_p=0.95, repetition_penalty=1.05, max_tokens=mt)
        ms = [[{"role": "system", "content": SYS}, {"role": "user", "content": x}] for x in prompts]
        return [o.outputs[0].text for o in llm.chat(ms, p, use_tqdm=False)]

    plans = chat([f"""Plan a podcast episode titled "{e['title']}" for listeners managing money in 2026. Subject: {e['topic']}. Focus: {e['angle']}.
List exactly {SEG} distinct discussion segments, numbered 1 to {SEG}, one per line. Each: a specific claim or question plus the concrete hypothetical example used. No overlap. Segment {SEG} is recap and one action. Output only the list; the dialogue line format does not apply here.""" for e in eps], 900, 0.7)
    for e, p in zip(eps, plans):
        b = [m.strip() for m in re.findall(r"^\W*\d+[.)]\s*(.+)$", p, re.M)][:SEG]
        while len(b) < SEG:
            b.append(f"another distinct practical side of {e['topic']}")
        e["beats"], e["turns"] = b, []
    for i in range(SEG - 1):
        words = [max(220, int((target * 0.94 - wc(e)) / (SEG - 1 - i))) for e in eps]
        outs = chat([seg_prompt(e, i, w) for e, w in zip(eps, words)], 1500)
        for e, o in zip(eps, outs):
            t = parse(o)
            if len(t) > 3 and not t[-1][1].endswith((".", "?", "!", '"')):
                t = t[:-1]
            while len(t) > 2 and wc(e) + sum(len(x.split()) for _, x in t) > target * 0.97:
                t = t[:-1]
            e["turns"] += t
        print("seg", i + 1, flush=True)
    for _ in range(5):
        short = [e for e in eps if wc(e) < target * 0.92]
        if not short:
            break
        for e, o in zip(short, chat([seg_prompt(e, 0, 500, True) for e in short], 1500)):
            e["turns"] += parse(o)
    for e, o in zip(eps, chat([seg_prompt(e, SEG - 1, 300) for e in eps], 900)):
        e["turns"] += parse(o)
    for e in eps:
        seen, t2 = set(), []
        for s, t in e["turns"]:
            k = t.lower()
            if len(k) > 40 and k in seen:
                continue
            seen.add(k)
            t2.append([s, t])
        e["turns"] = t2
        e["words"] = wc(e)
        json.dump(e, open(f"{OUT}/{e['id']}.json", "w"), indent=1)
        with open(f"{OUT}/{e['id']}.txt", "w") as f:
            f.write(e["title"] + "\n\n" + "\n\n".join(f"{s}: {t}" for s, t in t2))
    w = sorted(e["words"] for e in eps)
    print("SCRIPTS_OK", len(eps), "words min/med/max", w[0], w[len(w) // 2], w[-1], flush=True)


if __name__ == "__main__":
    main()
