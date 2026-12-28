"""Recompute official direct LLT coverage for current Table 2."""
import pandas as pd, json, re
from _paths import DATA_DIR, OUT_DIR

ZW = dict.fromkeys(map(ord, "\u200b\ufeff"), " ")

def fw(s):
    return re.sub(r"\s+", " ", s).strip() if isinstance(s, str) else ""

def load(v):
    df = pd.read_csv(DATA_DIR / f"MEDDRA_DATA_{v}.csv", dtype=str,
                     usecols=["LLT_CODE", "LLT_NAME", "PRIMARY_SOC_FG"])
    return df.query("PRIMARY_SOC_FG=='Y'").drop_duplicates("LLT_CODE").set_index("LLT_CODE")["LLT_NAME"]

PAIRS = [("25_1","26_0","26.0"),("26_0","26_1","26.1"),("26_1","27_0","27.0"),
         ("27_0","27_1","27.1"),("27_1","28_0","28.0"),("28_0","28_1","28.1"),
         ("28_1","29_0","29.0"),("29_0","29_1","29.1")]

def official_llt(ver):
    df = pd.read_excel(DATA_DIR / f"version_report_{ver}.long.cn.xlsx", dtype=str)
    r = df[df.change_type == "rename"].copy()
    def lvl(d):
        try: return json.loads(d).get(f"{ver} 层级", "")
        except: return ""
    r["lvl"] = r["detail"].map(lvl)
    return r

rows = []
tot_off = tot_chg = tot_direct = 0
for a, b, ver in PAIRS:
    A, B = load(a), load(b)
    com = A.index.intersection(B.index)
    chg = {c for c in com if fw(A[c]) != fw(B[c])}
    off = official_llt(ver)
    off_llt = off[off.lvl == "LLT"]
    off_codes = set(off_llt.old_code)
    direct = len(off_codes & chg)
    only_off = len(off_codes - chg)
    rows.append(dict(pair=f"{a}->{b}", official=len(off_llt), changed=len(chg),
                     direct=direct, direct_pct=round(direct/len(chg)*100,1),
                     only_official=only_off))
    tot_off += len(off_llt); tot_chg += len(chg); tot_direct += direct
    print(f"{a}->{b}: 官方LLT={len(off_llt):5d}  差分={len(chg):5d}  直接覆盖={direct:5d} ({direct/len(chg)*100:5.1f}%)  仅官方={only_off}")

print(f"\n合计: 官方LLT={tot_off}  差分={tot_chg}  直接覆盖={tot_direct} ({tot_direct/tot_chg*100:.1f}%)")

# 27.1->28.0 四层分布 + 删空白占比
off = official_llt("28.0")
print("\n=== 官方 28.0 报告 rename 四层分布 ===")
print(dict(off.lvl.value_counts()))
r27 = off[off.lvl == "LLT"]
def nd(s): return re.sub(r"\s+", "", str(s).translate(ZW)) if isinstance(s, str) else ""
c_del = sum(1 for x, y in zip(r27.old_name, r27.new_name) if nd(x) == nd(y))
print(f"LLT 记录={len(r27)} 其中删空白类={c_del} ({c_del/len(r27)*100:.1f}%)")

payload = {"rows": rows, "total": {"official": tot_off, "changed": tot_chg, "direct": tot_direct,
                                   "direct_pct": round(tot_direct/tot_chg*100,1)}}
OUT_DIR.mkdir(parents=True, exist_ok=True)
(OUT_DIR / "_audit_table2_expand.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
)
