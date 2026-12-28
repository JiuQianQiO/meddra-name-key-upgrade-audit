import pandas as pd, re, json
from collections import defaultdict
from _paths import DATA_DIR

ZW=dict.fromkeys(map(ord,"\u200b\ufeff")," ")
def fw(s): return re.sub(r"\s+"," ",s).strip() if isinstance(s,str) else ""
def nd(s): return re.sub(r"\s+","",str(s).translate(ZW)) if isinstance(s,str) else ""

def load(v):
    df=pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv",dtype=str,
        usecols=["LLT_CODE","PT_CODE","LLT_NAME","PT_NAME","PRIMARY_SOC_FG","LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE").set_index("LLT_CODE")

def resolve(A,B,use_currency=True,nf=fw):
    ncur=B if not use_currency else B[B.LLT_CURRENCY=="Y"]
    idx=defaultdict(list)
    for c,nm in zip(ncur.index,ncur.LLT_NAME): idx[nf(nm)].append(c)
    o=A if not use_currency else A[A.LLT_CURRENCY=="Y"]
    u=m=l=0
    for nm in o.LLT_NAME:
        H=idx.get(nf(nm),[])
        if not H: l+=1
        elif len(H)==1: u+=1
        else: m+=1
    return u,m,l

PAIRS=[("25_1","26_0"),("26_0","26_1"),("26_1","27_0"),("27_0","27_1"),("28_0","28_1"),("28_1","29_0"),("29_0","29_1")]
print("=== 归一化档位效应（除28.0外）unique率差异 ===")
mx=0
for a,b in PAIRS:
    A,B=load(a),load(b)
    u1,_,_=resolve(A,B,True,fw); n1=len(A[A.LLT_CURRENCY=='Y'])
    u2,_,_=resolve(A,B,True,nd)
    d=abs(u1-u2)/n1*100
    mx=max(mx,d)
    print(f"  {a}->{b}: 折叠unique={u1/n1*100:.3f}%  删空白unique={u2/n1*100:.3f}%  差={d:.3f}pp")
print(f"  最大差异={mx:.3f}pp")

A,B=load("27_1"),load("28_0")
u1,m1,l1=resolve(A,B,True,fw); n=len(A[A.LLT_CURRENCY=='Y'])
u2,m2,l2=resolve(A,B,False,fw)  # 不限 currency
print(f"\n=== 纳入停用术语（不限 currency）===")
print(f"  主口径: unique={u1} amb={m1} lost={l1}")
print(f"  含停用: unique={u2} amb={m2} lost={l2}")
print(f"  差: unique={u2-u1} amb={m2-m1} lost={l2-l1}")

# 与 PT 同名覆盖率
def same_pt_share(df):
    cur=df[df.LLT_CURRENCY=="Y"]
    return (cur.LLT_NAME.map(fw)==cur.PT_NAME.map(fw)).mean()*100
print(f"\n=== 与PT同名的LLT比例 ===")
print(f"  27.1 全体现用: {same_pt_share(A):.1f}%")
print(f"  28.0 全体现用: {same_pt_share(B):.1f}%")
