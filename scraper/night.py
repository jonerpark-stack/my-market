"""야간 지표: 한국 장 마감 뒤 해외에서 거래되는 가격으로 다음 날 시초가 방향 가늠 → docs/night.json
  삼성전자  런던 GDR (SMSN.IL, 한국시간 약 17:00~01:30)
  SK하이닉스 미국 ADR (SKHY, 정규장 23:30~06:00 + 프리·애프터)
  KOSPI 대용  iShares MSCI Korea ETF (EWY, 미국 상장)
해외 가격 수준은 할증이 있어 쓰지 않고, 변화율로 '다음 날 한국 기준 함의 등락률'을 추정한다.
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
            kr = {b[0]: b[4] for b in px["d"]}; kr_last = px["d"][-1][4]; kr_chg_today = 0.0
            try:
                kj = json.load(open(os.path.join(ROOT, "docs", "krmkt.json"), encoding="utf-8"))
                y = next((s for s in kj.get("stocks", []) if s[0] == code), None)
                if y and len(y) > 6 and y[6]: kr_last = y[6]; kr_chg_today = (y[2] or 0) / 100
            except Exception: pass
            # 해외 가격은 할증(ADR은 상장 이후 국내 대비 크게 할증)이 있어 수준을 그대로 원화로 바꾸면 틀린다.
            # 대신 '변화율'로 계산: 오늘 한국 장 마감 뒤 해외 세션의 상승률(환율 반영) − 한국이 오늘 이미 움직인 만큼
            #   해외 직전 세션 종가는 한국 오늘 장 전에 끝났으므로, 한국 종가에는 그 이후 한국 움직임이 이미 반영돼 있음
            m, intra = yahoo(sym, "5d", "5m", prepost=True)
            _, dd = yahoo(sym, "1mo")
            kclose = dt.datetime.now(KST).replace(hour=15, minute=30, second=0, microsecond=0)
            if dt.datetime.now(KST) < kclose: kclose -= dt.timedelta(days=1)
            base_pts = [(t, c) for t, c in intra if t <= kclose.timestamp() - 6.5 * 3600]   # 한국 장 시작(09:00) 이전의 마지막 해외 가격
            if not base_pts or not intra: print("[NIGHT] 해외 가격 부족", name); continue
            bt, base = base_pts[-1]; last_t, last = intra[-1]
            if last_t <= kclose.timestamp(): print("[NIGHT] 한국 마감 뒤 해외 거래 아직 없음", name)
            fx_base = next((c for t, c in reversed(fxd) if t <= bt), fx_now)
            kr_chg = kr_chg_today   # 한국 오늘(가장 최근 장) 등락률: 직전 해외 가격 이후 한국에서 이미 움직인 몫
            ovs_chg = (last / base) * (fx_now / fx_base) - 1
            implied = (1 + ovs_chg) / (1 + kr_chg) - 1
            out["items"].append({"code": code, "name": name, "sym": sym, "kind": kind, "ovs": round(last, 2), "base": round(base, 2), "cur": m.get("currency", ""),
                                 "at": dt.datetime.fromtimestamp(last_t, KST).strftime("%m/%d %H:%M"), "bat": dt.datetime.fromtimestamp(bt, KST).strftime("%m/%d %H:%M"),
                                 "ovs_chg": round(ovs_chg * 100, 2), "kr_chg": round(kr_chg * 100, 2), "chg": round(implied * 100, 2),
                                 "kr": kr_last, "est": round(kr_last * (1 + implied)), "fx": round(fx_now, 2)})
        except Exception as e:
            print("[NIGHT] 실패", name, type(e).__name__, e)
    try:
        m, intra = yahoo("EWY", "5d", "5m", prepost=True)
        # 한국 장 마감(15:30 KST) 직전 가격 대비
        kclose = dt.datetime.now(KST).replace(hour=15, minute=30, second=0, microsecond=0)
        if dt.datetime.now(KST) < kclose: kclose -= dt.timedelta(days=1)
        base = [c for t, c in intra if t <= kclose.timestamp() - 6.5 * 3600]   # 한국 장 시작 전 마지막 EWY 가격
        try: kchg = float(json.load(open(os.path.join(ROOT, "docs", "krmkt.json"), encoding="utf-8"))["idx"]["KOSPI"]["chg"]) / 100
        except Exception: kchg = 0.0
        if base and intra:
            e = intra[-1][1] / base[-1] - 1
            out["ewy"] = {"last": round(intra[-1][1], 2), "base": round(base[-1], 2), "ovs_chg": round(e * 100, 2), "kr_chg": round(kchg * 100, 2),
                          "chg": round(((1 + e) / (1 + kchg) - 1) * 100, 2), "at": dt.datetime.fromtimestamp(intra[-1][0], KST).strftime("%m/%d %H:%M")}
    except Exception as e:
        print("[NIGHT] EWY 실패", e)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"[NIGHT] {[(x['name'], x['chg']) for x in out['items']]} EWY {out.get('ewy', {}).get('chg')}")

if __name__ == "__main__":
    run()
