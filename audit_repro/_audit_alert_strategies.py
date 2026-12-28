import pandas as pd, re, json
from collections import defaultdict
from _paths import DATA_DIR, OUT_DIR

def fw(s): return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""

def load(v):
    df=pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv",dtype=str,
        usecols=["LLT_CODE","PT_CODE","LLT_NAME","PT_NAME","PRIMARY_SOC_FG","LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE").set_index("LLT_CODE")

d27,d28=load("27_1"),load("28_0")
Q=d27[d27.LLT_CURRENCY=="Y"]; Qcodes=set(Q.index); qname=Q.LLT_NAME.to_dict()
ncur=d28[d28.LLT_CURRENCY=="Y"]

idx=defaultdict(list)
for c,nm in zip(ncur.index,ncur.LLT_NAME): idx[fw(nm)].append(c)
def state(c):
    H=idx.get(fw(qname[c]),[])
    return "lost" if not H else ("unique" if len(H)==1 else "amb")
st={c:state(c) for c in Qcodes}
lost={c for c,s in st.items() if s=="lost"}; amb={c for c,s in st.items() if s=="amb"}
print(f"查询集: unique={sum(1 for s in st.values() if s=='unique')} amb={len(amb)} lost={len(lost)}")

off=pd.read_excel(DATA_DIR / "version_report_28.0.long.cn.xlsx",dtype=str)
off=off[off.change_type=="rename"].copy()
off["lvl"]=off["detail"].map(lambda d: json.loads(d).get("28.0 层级","") if isinstance(d,str) else "")
ollt=off[off.lvl=="LLT"]; opt=off[off.lvl=="PT"]
A=set(ollt.old_code)&Qcodes

A_pt=set(ollt.old_code); by_pt=defaultdict(list)
for c,p in zip(d27.index,d27.PT_CODE): by_pt[p].append(c)
follow=set()
for p,ap in zip(opt.old_code,opt.old_name):
    for c in by_pt.get(p,[]):
        if c in A_pt: continue
        if fw(d27.at[c,'LLT_NAME'])==fw(ap): follow.add(c)
follow_Q=follow&Qcodes

A_warn=A; B_warn=A|follow_Q
hl=lambda W: len(W&lost); ha=lambda W: len(W&amb)

# Resolve 口径：norm_diff（空白折叠，不小写）
multi_names={fw(qname[c]) for c in amb}
g=defaultdict(int)
for nm in ncur.LLT_NAME: g[fw(nm)]+=1
allmulti={k for k,v in g.items() if v>=2}

# C 的人工单元
B_also_amb=len(B_warn&amb)       # B 预警中同属多候选的条目
C_units_item=len(B_warn)-B_also_amb
C_units_group=len(multi_names)
C_units=C_units_item+C_units_group
print(f"\n【§4.5 alert strategies】")
print(f"A: 预警={len(A_warn)}  lost命中={hl(A_warn)} ({hl(A_warn)/len(lost)*100:.1f}%)  amb命中={ha(A_warn)} ({ha(A_warn)/len(amb)*100:.1f}%)  单元={len(A_warn)}条")
print(f"B: 预警={len(B_warn)}  lost命中={hl(B_warn)} ({hl(B_warn)/len(lost)*100:.1f}%)  amb命中={ha(B_warn)} ({ha(B_warn)/len(amb)*100:.1f}%)  单元={len(B_warn)}条")
print(f"C: 预警={len(B_warn|amb)}  lost命中={hl(B_warn|amb)} ({hl(B_warn|amb)/len(lost)*100:.1f}%)  amb命中={ha(B_warn|amb)} ({ha(B_warn|amb)/len(amb)*100:.0f}%)  单元={C_units_item}条+{C_units_group}组")
print(f"\n[表注核对]")
print(f"  9,279? = {len(lost)}   17,948? = {len(amb)}")
print(f"  17,075 = {C_units_item}+{C_units_group} = {C_units}  是B的 {C_units/len(B_warn):.2f} 倍")
print(f"  组均覆盖 = {len(amb)}/{C_units_group} = {len(amb)/C_units_group:.2f} 条/组")
print(f"  9,221 = {len(B_warn)} - {B_also_amb} = {C_units_item}   (B预警同属多候选={B_also_amb})")
print(f"  9,221 = 9,175+46?  {C_units_item - hl(B_warn)} 为误判")
print(f"  8,653 = {len(allmulti)}  查询内={len(multi_names)}  不在={len(allmulti-multi_names)}")
print(f"  27,169 = {len(B_warn)}+{len(amb)}-{B_also_amb} = {len(B_warn)+len(amb)-B_also_amb}")
newB=B_warn-A_warn
print(f"  B新增={len(newB)} 真无匹配={len(newB&lost)} 边际精确率={len(newB&lost)/len(newB)*100:.1f}%")
print(f"  预警量增加={(len(B_warn)-len(A_warn))/len(A_warn)*100:.1f}%")
print(f"  C相对B多={len(B_warn|amb)-len(B_warn)}")
print(f"  仅官方漏掉无匹配: {(1-hl(A_warn)/len(lost))*100:.1f}%")
payload = {"lost":len(lost),"amb":len(amb),"A":[len(A_warn),hl(A_warn),ha(A_warn)],
 "B":[len(B_warn),hl(B_warn),ha(B_warn)],"C_warn":len(B_warn|amb),
 "C_unit_item":C_units_item,"C_unit_group":C_units_group,"allmulti":len(allmulti),
 "multi_in":len(multi_names),"B_also_amb":B_also_amb}
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_alert_strategies.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
