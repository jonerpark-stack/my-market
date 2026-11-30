"""미국 히트맵: 시총 상위 200종목의 프리장 / 본장 / 애프터장 등락률 → docs/usmap.json
종목·시총·섹터: Nasdaq 스크리너, 세션별 가격: Yahoo 5분봉(장전·장후 포함)
데이장(주간거래, 미국 야간)은 무료 데이터가 없어 프리장에 포함하지 못함.
"""
import os, json, time, datetime as dt, urllib.request, urllib.parse
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "usmap.json")
KST = dt.timezone(dt.timedelta(hours=9)); ET = ZoneInfo("America/New_York")
N = 200
SEC_KO = {"Technology": "기술", "Finance": "금융", "Health Care": "헬스케어", "Consumer Discretionary": "경기소비재", "Consumer Staples": "필수소비재",
          "Industrials": "산업재", "Energy": "에너지", "Utilities": "유틸리티", "Real Estate": "부동산", "Telecommunications": "통신", "Basic Materials": "소재", "Miscellaneous": "기타", "": "기타"}

def get(url, hdr=None):
    req = urllib.request.Request(url, headers=hdr or {"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def run():
    try:
        rows = get("https://api.nasdaq.com/api/screener/stocks?tableonly=true&download=true")["data"]["rows"]
    except Exception as e:
        print("[USMAP] 종목 목록 실패", e); return
    num = lambda v: float(str(v or 0).replace(",", "").replace("$", "").replace("%", "") or 0)
    rows = [r for r in rows if num(r.get("marketCap")) > 0 and "^" not in r["symbol"] and "/" not in r["symbol"]]
    rows.sort(key=lambda r: -num(r["marketCap"]))
    top = rows[:N]
    sess = {}
    for i in range(0, len(top), 20):
        syms = [r["symbol"].replace(".", "-") for r in top[i:i + 20]]
        try:
            j = get("https://query1.finance.yahoo.com/v7/finance/spark?" + urllib.parse.urlencode({"symbols": ",".join(syms), "range": "5d", "interval": "5m", "includePrePost": "true"}))
        except Exception as e:
            print("[USMAP] 가격 실패", syms[0], e); continue
        for res in j.get("spark", {}).get("result", []):
            try:
                rr = res["response"][0]; ts = rr["timestamp"]; cl = rr["indicators"]["quote"][0]["close"]
            except Exception: continue
            bars = []
            for t, c in zip(ts, cl):
                if c is None: continue
                e = dt.datetime.fromtimestamp(t, ET); m = e.hour * 60 + e.minute
                s = "pre" if 240 <= m < 570 else "reg" if 570 <= m < 960 else "post" if 960 <= m < 1200 else None
                if s: bars.append((e.date(), s, c))
            regd = sorted({d for d, s, _ in bars if s == "reg"})
            if len(regd) < 2: continue
            regc = {d: [c for dd, s, c in bars if dd == d and s == "reg"][-1] for d in regd}
            D = regd[-1]; P = regd[-2]
            out = {"reg": round((regc[D] / regc[P] - 1) * 100, 2), "regd": str(D)}
            post = [c for d, s, c in bars if d == D and s == "post"]
            if post: out["post"] = round((post[-1] / regc[D] - 1) * 100, 2)
            pd = max((d for d, s, _ in bars if s == "pre"), default=None)
            if pd:
                prevreg = max((d for d in regd if d < pd), default=None)
                pre = [c for d, s, c in bars if d == pd and s == "pre"]
                if prevreg and pre: out["pre"] = round((pre[-1] / regc[prevreg] - 1) * 100, 2); out["pred"] = str(pd)
            sess[res["symbol"]] = out
        time.sleep(0.3)
    st = []
    for r in top:
        s = sess.get(r["symbol"].replace(".", "-"))
        if not s: continue
        st.append([r["symbol"], r["name"].split(" Common")[0].split(" Class")[0][:40], num(r["marketCap"]) / 1e8, SEC_KO.get(r.get("sector") or "", r.get("sector") or "기타"), s.get("pre"), s.get("reg"), s.get("post")])
    if not st: print("[USMAP] 데이터 없음"); return
    ds = [v for v in sess.values()]
    json.dump({"generated": dt.datetime.now(KST).isoformat(timespec="minutes"), "regd": max(x["regd"] for x in ds), "pred": max((x.get("pred", "") for x in ds), default=""),
               "stocks": st}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"[USMAP] {len(st)}종목 · 본장 {max(x['regd'] for x in ds)}")

if __name__ == "__main__":
    run()
