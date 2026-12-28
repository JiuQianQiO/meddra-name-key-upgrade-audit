import pandas as pd, re, json
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import combinations
from _paths import DATA_DIR, OUT_DIR

def fw(s): return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""
def norm(s): return fw(s).lower()

df = pd.read_csv(DATA_DIR / "MEDDRA_DATA_29_1.csv", dtype=str,
                 usecols=["LLT_CODE","LLT_NAME","LLT_NAME_EN","PRIMARY_SOC_FG","LLT_CURRENCY"])
cur = df[(df.PRIMARY_SOC_FG=="Y")&(df.LLT_CURRENCY=="Y")].drop_duplicates("LLT_CODE")

groups = defaultdict(list)
for c,zh,en in zip(cur.LLT_CODE,cur.LLT_NAME,cur.LLT_NAME_EN):
    groups[norm(zh)].append((c,en))
glist = {k:v for k,v in groups.items() if len(v)>=2}
print("同名多码组:",len(glist),"术语:",sum(len(v) for v in glist.values()))

def sim(a,b):
    a2=re.sub(r"[^a-z]","",str(a).lower()); b2=re.sub(r"[^a-z]","",str(b).lower())
    if not a2 or not b2: return 0.0
    return SequenceMatcher(None,a2,b2).ratio()

hi=mid=lo=0; hi_t=mid_t=lo_t=0
hi_g=[];mid_g=[];lo_g=[]
for k,v in glist.items():
    ens=[x[1] for x in v]
    if len(ens)==1:
        s=1.0; mn=mx=1.0
    else:
        ss=[sim(a,b) for a,b in combinations(ens,2)]
        mn=min(ss); mx=max(ss)
    if mn>=0.80: hi+=1; hi_t+=len(v); hi_g.append(k)
    elif mx<0.35: lo+=1; lo_t+=len(v); lo_g.append(k)
    else: mid+=1; mid_t+=len(v); mid_g.append(k)

n=sum(len(v) for v in glist.values())
print(f"高相似(两两均>=0.80): {hi} 组 / {hi_t} 术语 ({hi_t/n*100:.1f}%)")
print(f"中相似: {mid} 组 / {mid_t} 术语")
print(f"低相似(两两均<0.35): {lo} 组 / {lo_t} 术语")
print(f"中+低: {mid+lo} 组 / {mid_t+lo_t} 术语 ({(mid_t+lo_t)/n*100:.1f}%)")
print(f"上界(组级) = {mid+lo}/{len(glist)} = {(mid+lo)/len(glist)*100:.1f}%")
print(f"上界(条级) = {mid_t+lo_t}/{len(cur)} = {(mid_t+lo_t)/len(cur)*100:.2f}%")

# 敏感性：若用 max 判高相似（任一对>=0.80）
hi2=sum(1 for k,v in glist.items() if len(v)==1 or max(sim(a[1],b[1]) for a,b in combinations(v,2))>=0.80)
print(f"\n[敏感性] 高相似若按 max>=0.80: {hi2} 组")

payload = {"groups":len(glist),"terms":n,"hi":[hi,hi_t],"mid":[mid,mid_t],"lo":[lo,lo_t],
           "upper_group_pct":round((mid+lo)/len(glist)*100,1),
           "upper_term_pct":round((mid_t+lo_t)/len(cur)*100,2)}
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_collision_similarity.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
