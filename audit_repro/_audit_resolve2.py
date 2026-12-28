import pandas as pd, re, json
from collections import defaultdict
from _paths import DATA_DIR, OUT_DIR

ZW = dict.fromkeys(map(ord, "\u200b\ufeff"), " ")

def fw(s):
    return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""

def nd(s):
    return re.sub(r"\s+", "", str(s).translate(ZW)) if isinstance(s, str) else ""

def load(v):
    df = pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv", dtype=str,
                     usecols=["LLT_CODE", "LLT_NAME", "LLT_NAME_EN", "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE")

def resolve(old, new, col, nf, label):
    ncur = new[new.LLT_CURRENCY == "Y"]
    idx = defaultdict(list)
    for c, nm in zip(ncur.LLT_CODE, ncur[col]):
        idx[nf(nm)].append(c)
    ocur = old[old.LLT_CURRENCY == "Y"]
    u = a = l = uo = ao = an = 0
    for c, nm in zip(ocur.LLT_CODE, ocur[col]):
        H = idx.get(nf(nm), [])
        if not H:
            l += 1
        elif len(H) == 1:
            u += 1
            if H[0] == c:
                uo += 1
        else:
            a += 1
            if c in H:
                ao += 1
            else:
                an += 1
    n = len(ocur)
    other = u - uo
    print(f"[{label}] n={n} unique={u}({u/n*100:.2f}%) amb={a}({a/n*100:.2f}%) lost={l}({l/n*100:.2f}%)")
    print(f"    unique中=原码 {uo}({uo/u*100:.2f}%) 其他 {other}({other/n*100:.2f}%) | amb原码在内={ao} 不含={an} | 原码恢复率={uo/n*100:.2f}%")
    return dict(n=n, unique=u, amb=a, lost=l, uo=uo, uo_pct=round(uo/u*100, 2), other=other,
                ao=ao, an=an, rec=round(uo/n*100, 2), u_pct=round(u/n*100, 2),
                a_pct=round(a/n*100, 2), l_pct=round(l/n*100, 2))

d27, d28 = load("27_1"), load("28_0")
r = resolve(d27, d28, "LLT_NAME", fw, "主口径 折叠空白(不小写)")
r_del = resolve(d27, d28, "LLT_NAME", nd, "删空白")
r_en = resolve(d27, d28, "LLT_NAME_EN", fw, "英文 折叠空白(不小写)")

names = d27[d27.LLT_CURRENCY == "Y"].LLT_NAME.map(fw)
print("\n查询集唯一名称(折叠空白,不小写)=", names.nunique(), " 条目=", len(names))

# 唯一候选率(按名称去重口径)
uniq_name_res = None
ncur = d28[d28.LLT_CURRENCY == "Y"]
idx = defaultdict(list)
for c, nm in zip(ncur.LLT_CODE, ncur.LLT_NAME):
    idx[fw(nm)].append(c)
uniq_cnt = sum(1 for nm in set(names) if len(idx.get(nm, [])) == 1)
print(f"按名称去重: 唯一名称 {names.nunique()} 中唯一解析 {uniq_cnt} = {uniq_cnt/names.nunique()*100:.2f}%")

payload = {"main": r, "del": r_del, "en": r_en, "uniq_names": int(names.nunique()),
           "name_level_unique": uniq_cnt}
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_resolve2.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
