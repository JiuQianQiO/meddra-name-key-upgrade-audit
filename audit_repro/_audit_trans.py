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
                     usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG", "LLT_CURRENCY"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE")

def states(old, new, nf):
    ncur = new[new.LLT_CURRENCY == "Y"]
    idx = defaultdict(list)
    for c, nm in zip(ncur.LLT_CODE, ncur.LLT_NAME):
        idx[nf(nm)].append(c)
    out = {}
    for c, nm in zip(old[old.LLT_CURRENCY == "Y"].LLT_CODE, old[old.LLT_CURRENCY == "Y"].LLT_NAME):
        H = idx.get(nf(nm), [])
        out[c] = "lost" if not H else ("unique" if len(H) == 1 else "amb")
    return out

d27, d28 = load("27_1"), load("28_0")
s_fw = states(d27, d28, fw)
s_nd = states(d27, d28, nd)

# 转移矩阵
trans = defaultdict(int)
for c in s_fw:
    trans[(s_fw[c], s_nd[c])] += 1
print("=== 精确 -> 删空白 转移矩阵 ===")
for k, v in sorted(trans.items()):
    print(f"  {k[0]:7s} -> {k[1]:7s} : {v}")

# 1,440 仍 lost 的构成
still = [c for c in s_fw if s_fw[c] == "lost" and s_nd[c] == "lost"]
nm27 = d27.set_index("LLT_CODE")["LLT_NAME"]
nm28 = d28.set_index("LLT_CODE")["LLT_NAME"]
cur28 = set(d28[d28.LLT_CURRENCY == "Y"].LLT_CODE)
c_del = c_one = c_oth = unchanged = stopped = 0
one_examples = []
for c in still:
    if c not in nm28.index:
        stopped += 1; continue
    if c not in cur28:
        stopped += 1; continue
    x, y = nm27[c], nm28[c]
    if fw(x) == fw(y):
        unchanged += 1
    elif nd(x) == nd(y):
        c_del += 1
    elif len(x) == len(y) and sum(i != j for i, j in zip(x, y)) == 1:
        c_one += 1
        if len(one_examples) < 5: one_examples.append((c, x, y))
    else:
        c_oth += 1
print(f"\n=== 1,440 仍 lost 构成 ===\n  合计={len(still)}  删空白={c_del} 一字={c_one} 其他={c_oth} 未变={unchanged} 停用/缺失={stopped}")
print("  一字样例:", one_examples[:3])
print(f"  名称变化合计={c_del+c_one+c_oth}")

# 其余七对 unique/amb/lost（fw 口径）
PAIRS = [("25_1","26_0"),("26_0","26_1"),("26_1","27_0"),("27_0","27_1"),
         ("28_0","28_1"),("28_1","29_0"),("29_0","29_1")]
print("\n=== 其余七对 (折叠空白,不小写) ===")
seven = []
for a, b in PAIRS:
    A, B = load(a), load(b)
    ncur = B[B.LLT_CURRENCY == "Y"]; idx = defaultdict(list)
    for c, nm in zip(ncur.LLT_CODE, ncur.LLT_NAME): idx[fw(nm)].append(c)
    ocur = A[A.LLT_CURRENCY == "Y"]; u = m = l = 0
    for nm in ocur.LLT_NAME:
        H = idx.get(fw(nm), [])
        if not H: l += 1
        elif len(H) == 1: u += 1
        else: m += 1
    n = len(ocur)
    print(f"  {a}->{b}: n={n} unique={u/n*100:.2f}% multi={m/n*100:.2f}% lost={l/n*100:.2f}%")
    seven.append((f"{a}->{b}", round(u/n*100,2), round(m/n*100,2), round(l/n*100,2)))

payload = {"transition": {f"{k[0]}->{k[1]}": v for k, v in trans.items()},
           "still_lost": {"total": len(still), "del": c_del, "one": c_one, "other": c_oth,
                          "unchanged": unchanged, "stopped": stopped},
           "seven": seven}
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_trans.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
