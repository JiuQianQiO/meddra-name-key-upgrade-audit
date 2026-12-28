import pandas as pd, re, json
from collections import defaultdict
from _paths import DATA_DIR, OUT_DIR

def fw(s): return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""
def norm(s): return fw(s).lower()

VER=["25_1","26_0","26_1","27_0","27_1","28_0","28_1","29_0","29_1"]

def load(v):
    df=pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv",dtype=str,
        usecols=["LLT_CODE","PT_CODE","LLT_NAME","PT_NAME","PRIMARY_SOC_FG","LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE")

# 九版 PT 层同名多码
print("=== PT 层同名多码（九版）===")
for v in VER:
    d=load(v); pt=d.drop_duplicates("PT_CODE")
    g=defaultdict(int)
    for nm in pt.PT_NAME: g[norm(nm)]+=1
    bad={k:c for k,c in g.items() if c>=2}
    print(f"  {v}: 现用PT={len(pt)}  同名组={len(bad)}")

# 31 条：27.1->28.0 multi 中 PT 归属变化
d27,d28=load("27_1"),load("28_0")
nc28=d28[d28.LLT_CURRENCY=="Y"]
idx=defaultdict(list)
for c,nm,pt in zip(nc28.LLT_CODE,nc28.LLT_NAME,nc28.PT_CODE): idx[norm(nm)].append((c,pt))
ocur=d27[d27.LLT_CURRENCY=="Y"]
multi=0; changed=0; multi_pt=0; ex=[]
for c,nm,pt in zip(ocur.LLT_CODE,ocur.LLT_NAME,ocur.PT_CODE):
    H=idx.get(norm(nm),[])
    if len(H)>=2:
        multi+=1
        pts={p for _,p in H}
        if len(pts)>=2: multi_pt+=1
        if pt not in pts:
            changed+=1
            if len(ex)<5: ex.append((c,nm,pt,list(pts)[:3]))
print(f"\n27.1->28.0 多候选={multi}")
print(f"  候选跨多个PT的条目={multi_pt}  (若>0则'同名不跨PT'不成立)")
print(f"  PT归属变化(原PT不在候选PT集)={changed} ({changed/multi*100:.2f}%)")
print("  样例:",ex)
payload = {"multi":multi,"pt_changed":changed,"multi_pt":multi_pt}
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_pt.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
