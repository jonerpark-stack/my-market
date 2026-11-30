"""야간 지표: 한국 장 마감 뒤 해외에서 거래되는 가격으로 다음 날 시초가 방향 가늠 → docs/night.json
  삼성전자  런던 GDR (SMSN.IL, 한국시간 약 17:00~01:30)
  SK하이닉스 미국 ADR (SKHY, 정규장 23:30~06:00 + 프리·애프터)
  KOSPI 대용  iShares MSCI Korea ETF (EWY, 미국 상장)
원화 환산 비율은 최근 20거래일 (해외 종가 × 환율) / 한국 종가 의 중앙값으로 맞춘다 (추정치).
KOSPI200 야간선물은 무료 공개 시세 출처를 찾지 못해 미포함.
"""
import os, json, statistics, datetime as dt, urllib.request, urllib.parse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "night.json")
KST = dt.timezone(dt.timedelta(hours=9))
ITEMS = [("005930", "삼성전자", "SMSN.IL", "런던 GDR"), ("000660", "SK하이닉스", "SKHY", "미국 ADR")]

def yahoo(sym, rng="1mo", iv="1d", prepost=False):
    q = urllib.parse.urlencode({"range": rng, "interval": iv, "includePrePost": "true" if prepost else "false"})
    req = urllib.request.Request(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?{q}", headers={"User-Agent": "Mozilla/5.0"})
    r = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))["chart"]["result"][0]
    pts = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]
    return r["meta"], pts

def kday(t): return dt.datetime.fromtimestamp(t, KST).strftime("%Y%m%d")

def run():
    out = {"generated": dt.datetime.now(KST).isoformat(timespec="minutes"), "items": []}
    try:
        _, fxd = yahoo("KRW=X", "2mo"); fxm, fxi = yahoo("KRW=X", "1d", "5m")
        fx_now = fxi[-1][1] if fxi else fxm["regularMarketPrice"]; fxmap = {kday(t): c for t, c in fxd}
    except Exception as e:
        print("[NIGHT] 환율 실패", e); return
    for code, name, sym, kind in ITEMS:
        try:
            px = json.load(open(os.path.join(ROOT, "docs", "px", code + ".json")))
            kr = {b[0]: b[4] for b in px["d"]}; kr_last_d = px["d"][-1][0]; kr_last = px["d"][-1][4]
            try:
                kj = json.load(open(os.path.join(ROOT, "docs", "krmkt.json"), encoding="utf-8"))
                y = next((s for s in kj.get("stocks", []) if s[0] == code), None)
                if y and len(y) > 6 and y[6]: kr_last = y[6]
            except Exception: pass
            _, dd = yahoo(sym, "2mo")
            ratios = []
            for t, c in dd:
                d = kday(t)
                if d in kr and d in fxmap: ratios.append(c * fxmap[d] / kr[d])
            if len(ratios) < 5: print("[NIGHT] 비율 계산 불가", name); continue
            ratio = statistics.median(ratios[-20:])
            m, intra = yahoo(sym, "2d", "5m", prepost=True)
            last_t, last = intra[-1] if intra else (m.get("regularMarketTime"), m["regularMarketPrice"])
            est = last * fx_now / ratio
            out["items"].append({"code": code, "name": name, "sym": sym, "kind": kind, "ovs": round(last, 2), "cur": m.get("currency", ""),
                                 "at": dt.datetime.fromtimestamp(last_t, KST).strftime("%m/%d %H:%M"), "est": round(est), "kr": kr_last,
                                 "chg": round((est / kr_last - 1) * 100, 2), "ratio": round(ratio, 4), "fx": round(fx_now, 2)})
        except Exception as e:
            print("[NIGHT] 실패", name, type(e).__name__, e)
    try:
        m, intra = yahoo("EWY", "5d", "5m", prepost=True)
        # 한국 장 마감(15:30 KST) 직전 가격 대비
        kclose = dt.datetime.now(KST).replace(hour=15, minute=30, second=0, microsecond=0)
        if dt.datetime.now(KST) < kclose: kclose -= dt.timedelta(days=1)
        base = [c for t, c in intra if t <= kclose.timestamp()]
        if base and intra:
            out["ewy"] = {"last": round(intra[-1][1], 2), "base": round(base[-1], 2), "chg": round((intra[-1][1] / base[-1] - 1) * 100, 2),
                          "at": dt.datetime.fromtimestamp(intra[-1][0], KST).strftime("%m/%d %H:%M")}
    except Exception as e:
        print("[NIGHT] EWY 실패", e)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"[NIGHT] {[(x['name'], x['chg']) for x in out['items']]} EWY {out.get('ewy', {}).get('chg')}")

if __name__ == "__main__":
    run()
