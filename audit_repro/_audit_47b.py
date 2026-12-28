import pandas as pd, re, json
from collections import defaultdict
from _paths import DATA_DIR

def fw(s): return re.sub(r"\s+"," ",s).strip() if isinstance(s,str) else ""

def load(v):
    df=pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv",dtype=str,
        usecols=["LLT_CODE","PT_CODE","LLT_NAME","PT_NAME","PRIMARY_SOC_FG","LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE").set_index("LLT_CODE")

A,B=load("27_1"),load("28_0")

def resolve(qdf,canddf):
    idx=defaultdict(list)
    for c,nm in zip(canddf.index,canddf.LLT_NAME): idx[fw(nm)].append(c)
    u=m=l=0
    for nm in qdf.LLT_NAME:
        H=idx.get(fw(nm),[])
        if not H: l+=1
        elif len(H)==1: u+=1
        else: m+=1
    return u,m,l

Q=A[A.LLT_CURRENCY=="Y"]
u1,m1,l1=resolve(Q,B[B.LLT_CURRENCY=="Y"])
u2,m2,l2=resolve(Q,B)          # 候选域含停用
print("=== 纳入停用术语（查询集不变，仅扩候选域）===")
print(f"  主口径: unique={u1} amb={m1} lost={l1}")
print(f"  含停用: unique={u2} amb={m2} lost={l2}")
print(f"  差: unique={u2-u1} amb={m2-m1} lost={l2-l1}")

# 官方覆盖：差分中与PT同名 vs 独立译名
def coverage(oldv,newv,ver):
    O,N=load(oldv),load(newv)
    com=O.index.intersection(N.index)
    diff={c for c in com if fw(O.at[c,'LLT_NAME'])!=fw(N.at[c,'LLT_NAME'])}
    off=pd.read_excel(DATA_DIR / f"version_report_{ver}.long.cn.xlsx",dtype=str)
    off=off[off.change_type=="rename"].copy()
    off["lvl"]=off["detail"].map(lambda d: json.loads(d).get(f"{ver} 层级","") if isinstance(d,str) else "")
    codes=set(off[off.lvl=="LLT"].old_code)
    same=[c for c in diff if fw(O.at[c,'LLT_NAME'])==fw(O.at[c,'PT_NAME'])]
    indep=[c for c in diff if fw(O.at[c,'LLT_NAME'])!=fw(O.at[c,'PT_NAME'])]
    print(f"  {oldv}->{newv}: 差分={len(diff)}  与PT同名={len(same)} 覆盖={len([c for c in same if c in codes])/len(same)*100:.1f}%"
          f"  独立={len(indep)} 覆盖={len([c for c in indep if c in codes])/len(indep)*100:.1f}%")
    return len([c for c in same if c in codes])/len(same)*100

print("\n=== 与PT同名条目的官方覆盖率（两侧）===")
coverage("27_1","28_0","28.0")
coverage("28_0","28_1","28.1")
