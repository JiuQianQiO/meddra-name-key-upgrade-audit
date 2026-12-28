import pandas as pd, json, re, sys, unicodedata
from collections import Counter
from _paths import DATA_DIR, OUT_DIR

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ZW = dict.fromkeys(map(ord, "\u200b\ufeff"), " ")
def fw(s): return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""
def nd(s): return re.sub(r"\s+", "", str(s).translate(ZW)) if isinstance(s, str) else ""

def load(v):
    df = pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv", dtype=str,
                     usecols=["LLT_CODE","PT_CODE","LLT_NAME","PT_NAME","PRIMARY_SOC_FG"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE").set_index("LLT_CODE")

PAIRS=[("25_1","26_0","26.0"),("26_0","26_1","26.1"),("26_1","27_0","27.0"),("27_0","27_1","27.1"),
       ("27_1","28_0","28.0"),("28_0","28_1","28.1"),("28_1","29_0","29.0"),("29_0","29_1","29.1")]

def off_req(ver):
    df=pd.read_excel(DATA_DIR / f"version_report_{ver}.long.cn.xlsx",dtype=str)
    r=df[df.change_type=="rename"].copy()
    r["lvl"]=r["detail"].map(lambda d: json.loads(d).get(f"{ver} 层级","") if isinstance(d,str) else "")
    return r

allmiss=[]
for a,b,ver in PAIRS:
    A,B=load(a),load(b)
    com=A.index.intersection(B.index)
    chg={c for c in com if fw(A.loc[c,"LLT_NAME"])!=fw(B.loc[c,"LLT_NAME"])}
    off=off_req(ver); ollt=off[off.lvl=="LLT"]; opt=off[off.lvl=="PT"]
    codes=set(ollt.old_code); direct=codes&chg
    by_pt={}
    for l,row in A.iterrows(): by_pt.setdefault(row["PT_CODE"],[]).append(l)
    follow=set()
    for p,ap in zip(opt.old_code,opt.old_name):
        for l in by_pt.get(p,[]):
            if l in codes: continue
            if fw(A.loc[l,"LLT_NAME"])==fw(ap): follow.add(l)
    covered=direct|(follow&chg)
    for c in chg-covered:
        allmiss.append((a,b,c,A.loc[c,"LLT_NAME"],B.loc[c,"LLT_NAME"] if c in B.index else ""))

print("残余合计:",len(allmiss))

def classify(x,y):
    dx=[ch for ch in set(x)-set(y)]; dy=[ch for ch in set(y)-set(x)]
    chars=dx+dy
    if any(ch in "\u200b\u200c\u200d\ufeff\u2060" for ch in chars): return "不可见"
    if any(unicodedata.category(ch).startswith("P") for ch in chars): return "标点"
    # 非常用码位替换：CJK 扩展区、私用区或替换字符。
    def rare(ch):
        o=ord(ch)
        return (0x3400<=o<=0x4DBF) or (0x20000<=o<=0x2FFFF) or (0xE000<=o<=0xF8FF) or ch=="\ufffd"
    if any(rare(ch) for ch in chars): return "非常用码位替换"
    return "其他"

cnt=Counter(); buckets={}
for a,b,c,x,y in allmiss:
    k=classify(x,y); cnt[k]+=1
    buckets.setdefault(k,[]).append((a,b,c,x,y))
print("分类:",dict(cnt))
for k,v in buckets.items():
    print(f"\n--- {k} ({len(v)}) 前 8 例 ---")
    for e in v[:8]: print("   ",e)

payload = [{"pair":f"{a}->{b}","code":c,"old":x,"new":y,"cls":classify(x,y)} for a,b,c,x,y in allmiss]
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_missing_all.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
