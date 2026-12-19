#!/usr/bin/env python3
# Genera 200 angulos unicos de episodio en 3 pilares, sin repetir.
import json, itertools, random
random.seed(42)

# ---- Pilar 1: Personal finance (70 eps) ----
pf_subjects = [
 "emergency funds","getting out of credit card debt","budgeting that actually sticks",
 "cutting subscriptions and silent leaks","building a second income stream",
 "negotiating a raise","beating lifestyle creep","saving on a low income",
 "the psychology of overspending","automating your savings","paying off student loans",
 "frugal living without misery","sinking funds for big expenses","the 50/30/20 rule rethought",
 "credit scores demystified","buy vs rent in 2026","starting to invest with little money",
 "index funds explained simply","building a 6-month runway","surviving a layoff financially",
 "money habits of people who stay afloat","the real cost of 'small' daily spending",
 "how to stop living paycheck to paycheck","sinking into and climbing out of overdraft",
 "financial boundaries with family and friends","the one-page money plan",
 "when to use debt and when to run","insurance you actually need","taxes without the panic",
 "the quiet power of a cut dollar vs an earned dollar",
]
pf_angles = [
 "a step you can take this week","the mistake almost everyone makes",
 "what nobody tells you","the fastest path","the honest math","a beginner's first move",
]

# ---- Pilar 2: AI to monetize (70 eps) ----
ai_subjects = [
 "AI freelancing services you can sell today","automating a boring job with AI",
 "selling AI-generated content ethically","building a faceless AI content channel",
 "AI voice and podcast production as a business","using AI to find freelance clients",
 "AI-powered e-commerce product research","prompt engineering as a paid skill",
 "turning one skill into an AI micro-service","AI note-taking and admin for small businesses",
 "AI for local businesses that don't have it yet","reselling AI automations to clients",
 "building a simple AI tool and charging for it","AI-assisted writing for hire",
 "AI image and design services","dropshipping research with AI",
 "AI customer-support bots for small shops","AI-generated courses and digital products",
 "scaling a one-person business with AI agents","AI bookkeeping and invoicing help",
 "finding underserved niches with AI","AI-driven market research you can sell",
 "the realistic income from AI side hustles","avoiding AI side-hustle scams",
 "AI tools that pay for themselves","from AI hobby to first paying customer",
 "AI content repurposing as a service","building recurring revenue with AI automations",
 "the skills that stay valuable in an AI economy","pricing your AI services",
]
ai_angles = [
 "a realistic first dollar","the trap to avoid","what works in 2026",
 "zero to first client","the honest effort required","a weekend experiment",
]

# ---- Pilar 3: Predictions (60 eps) ----
pred_subjects = [
 "the 2026 job market","AI's impact on white-collar work","interest rates and your wallet",
 "where inflation goes next","the future of remote work","housing affordability ahead",
 "which skills survive AI","the gig economy in an AI world","the next wave of automation",
 "digital currencies and everyday money","the creator economy's next phase",
 "small business in an AI decade","what retirement looks like for younger workers",
 "the widening gap between AI-users and non-users","energy costs and household budgets",
 "the shift from jobs to portfolios of income","AI and the cost of education",
 "the future of personal banking","how spending habits change by 2030",
 "the resilience playbook for the next downturn","AI agents doing your financial admin",
 "the end of the single-salary household","where new wealth gets created next",
 "automation-proofing your career","the economics of attention and content",
 "predictions for freelancing rates","what cheap AI does to prices",
 "the comeback of practical skills","financial independence in an AI era",
 "the one prediction that matters most for your money",
]
pred_angles = [
 "what it means for you","the smart bet","how to position now",
 "the risk and the opportunity","preparing without panic","the contrarian view",
]

def build(subjects, angles, pillar, n):
    # all (subject,angle) pairs are unique; spread angles evenly across subjects
    combos=[]
    for k,subj in enumerate(subjects):
        # rotate angle start per subject so variety is balanced
        ordered=angles[k % len(angles):]+angles[:k % len(angles)]
        for ang in ordered:
            combos.append((subj,ang,pillar))
    # interleave so first picks cover all subjects once before repeating a subject
    by_rank={}
    for subj,ang,pil in combos:
        by_rank.setdefault(subj,[]).append((subj,ang,pil))
    out=[]
    r=0
    while len(out)<n:
        added=False
        for subj in subjects:
            if r < len(by_rank[subj]):
                out.append(by_rank[subj][r]); added=True
                if len(out)>=n: break
        if not added: break
        r+=1
    assert len({(s,a) for s,a,_ in out})==len(out), "dup pair"
    return out[:n]

eps=[]
eps+=build(pf_subjects, pf_angles, "personal_finance", 70)
eps+=build(ai_subjects, ai_angles, "ai_monetization", 70)
eps+=build(pred_subjects, pred_angles, "predictions", 60)
random.shuffle(eps)

def title(subj, ang, pillar):
    return f"{subj.capitalize()}: {ang}"

records=[]
for i,(subj,ang,pillar) in enumerate(eps,1):
    records.append({
        "id": f"ep{i:03d}",
        "pillar": pillar,
        "title": title(subj,ang,pillar),
        "topic": subj,
        "angle": ang,
        "premise": f"A host and a pragmatic expert discuss {subj}; the episode focuses on {ang} for a listener trying to survive and get ahead financially in 2026, including where AI fits.",
    })

with open("topics_200.json","w",encoding="utf-8") as f:
    json.dump(records,f,indent=2,ensure_ascii=False)

from collections import Counter
c=Counter(r["pillar"] for r in records)
print("TOTAL",len(records),"| unique titles",len(set(r["title"] for r in records)))
print("by pillar:",dict(c))
print("--- sample 12 ---")
for r in records[:12]:
    print(f'{r["id"]} [{r["pillar"]}] {r["title"]}')
