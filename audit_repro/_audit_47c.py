import pandas as pd, re, json

from _paths import DATA_DIR


def fw(s): return re.sub(r"\s+"," ",s).strip() if isinstance(s,str) else ""

def load(v):
    df=pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv",dtype=str,
        usecols=["LLT_CODE","LLT_NAME","PT_NAME","PRIMARY_SOC_FG","LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE").set_index("LLT_CODE")

def cov(oldv,newv,ver):
    O,N=load(oldv),load(newv)
    com=O.index.intersection(N.index)
    diff={c for c in com if fw(O.at[c,'LLT_NAME'])!=fw(N.at[c,'LLT_NAME'])}
    off=pd.read_excel(DATA_DIR / f"version_report_{ver}.long.cn.xlsx",dtype=str)
    off=off[off.change_type=="rename"].copy()
    off["lvl"]=off["detail"].map(lambda d: json.loads(d).get(f"{ver} 层级","") if isinstance(d,str) else "")
    codes=set(off[off.lvl=="LLT"].old_code)
    same=[c for c in diff if fw(O.at[c,'LLT_NAME'])==fw(O.at[c,'PT_NAME'])]
    indep=[c for c in diff if fw(O.at[c,'LLT_NAME'])!=fw(O.at[c,'PT_NAME'])]
    cs=len([c for c in same if c in codes])/len(same)*100 if same else 0
    ci=len([c for c in indep if c in codes])/len(indep)*100 if indep else 0
    print(f"{oldv}->{newv}: 差分={len(diff)} 同名={len(same)}({cs:.1f}%) 独立={len(indep)}({ci:.1f}%)")
    return cs,ci

PAIRS=[("25_1","26_0","26.0"),("26_0","26_1","26.1"),("26_1","27_0","27.0"),
       ("27_0","27_1","27.1"),("27_1","28_0","28.0"),("28_0","28_1","28.1"),
       ("28_1","29_0","29.0"),("29_0","29_1","29.1")]
print("=== 各对：与PT同名条目的官方覆盖率 ===")
for a,b,ver in PAIRS: cov(a,b,ver)

# 另试：28.0 版中 LLT名==PT名 的条数占差分集合的比例等变体
O,N=load("27_1"),load("28_0")
com=O.index.intersection(N.index)
diff=[c for c in com if fw(O.at[c,'LLT_NAME'])!=fw(N.at[c,'LLT_NAME'])]
same_new=[c for c in diff if fw(N.at[c,'LLT_NAME'])==fw(N.at[c,'PT_NAME'])]
print(f"\n[变体] 差分中 28.0新名==28.0的PT名: {len(same_new)}/{len(diff)} = {len(same_new)/len(diff)*100:.1f}%")
cur=N[N.LLT_CURRENCY=='Y']
samecur=[c for c in cur.index if fw(cur.at[c,'LLT_NAME'])==fw(cur.at[c,'PT_NAME'])]
print(f"[变体] 28.0现用LLT中 名==PT名: {len(samecur)}/{len(cur)} = {len(samecur)/len(cur)*100:.1f}%")
