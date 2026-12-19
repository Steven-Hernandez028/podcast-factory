import json, re, os, sys, time, glob, subprocess
import numpy as np, torch, soundfile as sf
from concurrent.futures import ThreadPoolExecutor
from vllm import LLM, SamplingParams
from vllm.inputs import TokensPrompt
from transformers import AutoTokenizer
from snac import SNAC

SR, GROUP = 24000, 25
OUT = "/workspace/podcasts"
# Voces del modelo es/it: espanol -> Maria (fem), Sergio (masc, profesional), Javi (masc, calido).
V = {"HOST": "Maria", "GUEST": "Sergio"}
MODEL = "/workspace/orpheus_es"


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:80]


def chunks(t, lim=240):
    out, cur = [], ""
    for s in re.split(r"(?<=[.!?])\s+", t):
        parts = [s]
        if len(s) > lim:
            parts, c = [], ""
            for w in s.split():
                if len(c) + len(w) + 1 > lim:
                    parts.append(c)
                    c = w
                else:
                    c = (c + " " + w).strip()
            parts.append(c)
        for p in parts:
            if not p:
                continue
            if len(cur) + len(p) + 1 <= lim:
                cur = (cur + " " + p).strip()
            else:
                if cur:
                    out.append(cur)
                cur = p
    if cur:
        out.append(cur)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs("/workspace/tmpwav", exist_ok=True)
    files = sorted(glob.glob("/workspace/scripts/*.json"))
    if len(sys.argv) > 1:
        files = files[:int(sys.argv[1])]
    eps = []
    for f in files:
        e = json.load(open(f))
        e["mp3"] = f"{OUT}/{e['id']}_{slug(e['title'])}.mp3"
        if not os.path.exists(e["mp3"]):
            eps.append(e)
    tok = AutoTokenizer.from_pretrained(MODEL)
    llm = LLM(MODEL, dtype="bfloat16", gpu_memory_utilization=0.90,
              max_model_len=2560, max_num_seqs=256)
    snac = SNAC.from_pretrained("/workspace/snac").eval().cuda()

    def decode(ids):
        if 128257 in ids:
            ids = ids[len(ids) - ids[::-1].index(128257):]
        c = [t - 128266 for t in ids if t >= 128266]
        c = c[:len(c) // 7 * 7]
        if not c:
            return None, 1.0
        a = np.array(c).reshape(-1, 7) - np.arange(7) * 4096
        ok = ((a >= 0) & (a < 4096)).all(1)
        bad = 1 - ok.mean()
        a = a[ok]
        if len(a) < 4:
            return None, 1.0

        def T(x):
            return torch.tensor(x.reshape(1, -1).copy(), device="cuda", dtype=torch.long)
        with torch.inference_mode():
            w = snac.decode([T(a[:, [0]]), T(a[:, [1, 4]]), T(a[:, [2, 3, 5, 6]])])
        w = w.squeeze().float().cpu().numpy()
        nz = np.where(np.abs(w) > 0.008)[0]
        if len(nz) == 0:
            return None, 1.0
        return w[max(0, nz[0] - 1200): nz[-1] + 2400], bad

    def encode(e, wav):
        tmp = f"/workspace/tmpwav/{e['id']}.wav"
        sf.write(tmp, wav, SR)
        part = e["mp3"] + ".part"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-af",
                        "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "24000", "-ac", "1",
                        "-b:a", "64k", "-metadata", f"title={e['title']}", "-f", "mp3", part],
                       check=True)
        os.rename(part, e["mp3"])
        os.remove(tmp)

    pool = ThreadPoolExecutor(8)
    futs, T0, A = [], time.time(), 0.0
    stats = open("/workspace/stats.jsonl", "a")
    for g in range(0, len(eps), GROUP):
        grp = eps[g:g + GROUP]
        jobs = []
        for e in grp:
            for ti, (s, t) in enumerate(e["turns"]):
                for c in chunks(t):
                    jobs.append(dict(e=e["id"], turn=ti, v=V[s], text=c, best=None, score=9e9))
        todo, tg, ntok = jobs, time.time(), 0
        for att in range(4):
            if not todo:
                break
            pr = [TokensPrompt(prompt_token_ids=[128259] + tok(f"{j['v']}: {j['text']}").input_ids
                               + [128009, 128260, 128261, 128257]) for j in todo]
            outs = llm.generate(pr, SamplingParams(
                temperature=0.6, top_p=0.95 if att == 0 else 0.9, repetition_penalty=1.1,
                max_tokens=2000, stop_token_ids=[128258], seed=100 + att), use_tqdm=False)
            nxt = []
            for j, o in zip(todo, outs):
                r = o.outputs[0]
                ntok += len(r.token_ids)
                w, bad = decode(list(r.token_ids))
                txt = re.sub(r"<[^>]*>", "", j["text"])
                exp = len(txt) / 15.5 + 0.6 * j["text"].count("<") + 0.4
                if w is None:
                    score = 9e8
                else:
                    score = abs(np.log(len(w) / SR / exp)) + 5 * bad
                    score += 3 if r.finish_reason != "stop" else 0
                if score < j["score"]:
                    j["best"], j["score"] = w, score
                if j["score"] > 0.65:
                    nxt.append(j)
            todo = nxt
        fails = [(j["e"], round(float(j["score"]), 2), j["text"]) for j in todo]
        for e in grp:
            segs, last, missing = [], None, 0
            for j in jobs:
                if j["e"] != e["id"]:
                    continue
                if j["best"] is None:
                    missing += 1
                    continue
                if last is not None:
                    segs.append(np.zeros(int((0.32 if j["turn"] != last else 0.12) * SR), np.float32))
                segs.append(j["best"].astype(np.float32))
                last = j["turn"]
            wav = np.concatenate(segs)
            A += len(wav) / SR
            stats.write(json.dumps(dict(id=e["id"], min=round(len(wav) / SR / 60, 2),
                                        words=e["words"], missing=missing,
                                        suspect=[f for f in fails if f[0] == e["id"]])) + "\n")
            stats.flush()
            futs.append(pool.submit(encode, e, wav))
        el, dt = time.time() - T0, time.time() - tg
        print(f"[{g+len(grp)}/{len(eps)}] audio {A/60:.0f}min elapsed {el/60:.1f}min RTF {el/A:.4f} "
              f"tok/s {ntok/dt:.0f} chunks {len(jobs)} suspect {len(fails)}", flush=True)
    for f in futs:
        f.result()
    print("TTS_OK", len(glob.glob(OUT + "/*.mp3")), flush=True)


if __name__ == "__main__":
    main()
