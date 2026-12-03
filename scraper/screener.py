"""한국 종목 스크리너 → docs/screener.json
판정 (매 실행 일부 종목씩 채움, 가격은 하루 1회 + 장중 후보 1시간마다 갱신):
  1) 실적 관문: 최근 분기 영업이익이 3분기 연속 증가(4개 분기 비교) 또는 적자→흑자 전환
  2) 주봉 RSI(14)가 시그널선(RSI의 9주 단순이동평균)을 최근 2주 안에 상향 돌파
  가점: 돌파 시 RSI ≤ 50, 거래량 20주 평균의 1.2배 이상, 주봉 상승 다이버전스, 상승 캔들 패턴
  경고: 하락 캔들 패턴(주봉·일봉)
"""
import os, json, time, datetime as dt, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "screener.json")
CACHE = os.path.join(ROOT, "data", "scr")
KST = dt.timezone(dt.timedelta(hours=9))
MIN_MV = 1000          # 시총 1000억 이상
BUDGET = 260           # 실행당 종목 수 (종목당 2~3회 호출)
PX_FRESH_H = 18        # 가격 캐시 유효 시간
FIN_FRESH_D = 7        # 실적 캐시 유효 일수

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for i in range(2):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            time.sleep(0.5)
    return None

num = lambda v: None if v in (None, "", "-") else float(str(v).replace(",", ""))

def fetch_px(code, now):
    end = now.strftime("%Y%m%d") + "2359"
    w = get(f"https://api.stock.naver.com/chart/domestic/item/{code}/week?startDateTime={(now - dt.timedelta(days=1100)).strftime('%Y%m%d')}0000&endDateTime={end}")
    d = get(f"https://api.stock.naver.com/chart/domestic/item/{code}/day?startDateTime={(now - dt.timedelta(days=370)).strftime('%Y%m%d')}0000&endDateTime={end}")
    conv = lambda xs: [[x["localDate"], x["openPrice"], x["highPrice"], x["lowPrice"], x["closePrice"], x.get("accumulatedTradingVolume") or 0] for x in (xs or []) if x.get("closePrice")]
    if not w: return None
    return {"at": now.isoformat(), "w": conv(w), "d": conv(d)}

def fetch_fin(code, now):
    j = get(f"https://m.stock.naver.com/api/stock/{code}/finance/quarter")
    fi = (j or {}).get("financeInfo") or {}
    keys = [t["key"] for t in fi.get("trTitleList", []) if t.get("isConsensus") == "N"]
    rows = {r["title"]: r["columns"] for r in fi.get("rowList", [])}
    pick = lambda t: [num((rows.get(t, {}).get(k) or {}).get("value")) for k in keys]
    return {"at": now.isoformat(), "q": keys, "sales": pick("매출액"), "op": pick("영업이익"), "opm": pick("영업이익률")}

def rsi(cl, n=14):
    if len(cl) < n + 2: return []
    out = [None] * len(cl); g = l = 0.0
    for i in range(1, n + 1):
        ch = cl[i] - cl[i - 1]; g += max(ch, 0); l += max(-ch, 0)
    g /= n; l /= n; out[n] = 100 - 100 / (1 + g / l) if l else 100
    for i in range(n + 1, len(cl)):
        ch = cl[i] - cl[i - 1]; g = (g * (n - 1) + max(ch, 0)) / n; l = (l * (n - 1) + max(-ch, 0)) / n
        out[i] = 100 - 100 / (1 + g / l) if l else 100
    return out

def sma(xs, n):
    return [None if i < n - 1 or any(v is None for v in xs[i - n + 1:i + 1]) else sum(xs[i - n + 1:i + 1]) / n for i in range(len(xs))]

def candles(b):
    """b: [date,o,h,l,c,v] 목록 → (상승 패턴, 하락 패턴) 이름 목록. 교과서 정의 기준."""
    up, dn = [], []
    if len(b) < 8: return up, dn
    o, h, l, c = [x[1] for x in b], [x[2] for x in b], [x[3] for x in b], [x[4] for x in b]
    body = lambda i: abs(c[i] - o[i]); rng = lambda i: (h[i] - l[i]) or 1e-9
    upper = lambda i: h[i] - max(o[i], c[i]); lower = lambda i: min(o[i], c[i]) - l[i]
    bull = lambda i: c[i] > o[i]; bear = lambda i: c[i] < o[i]
    def trend(i):   # i 직전 5개 봉 추세: 종가가 5봉 평균보다 낮으면 하락
        p = c[i - 5:i]; return -1 if c[i - 1] < sum(p) / 5 and c[i - 1] < c[i - 5] else 1 if c[i - 1] > sum(p) / 5 and c[i - 1] > c[i - 5] else 0
    i = len(b) - 1; t = trend(i)
    small = body(i) <= rng(i) * 0.35
    if small and lower(i) >= 2 * max(body(i), rng(i) * 0.05) and upper(i) <= rng(i) * 0.15:
        (up if t < 0 else dn if t > 0 else []).append("망치형" if t < 0 else "교수형")
    if small and upper(i) >= 2 * max(body(i), rng(i) * 0.05) and lower(i) <= rng(i) * 0.15:
        (up if t < 0 else dn if t > 0 else []).append("역망치형" if t < 0 else "유성형")
    if bear(i - 1) and bull(i) and o[i] <= c[i - 1] and c[i] >= o[i - 1] and body(i) > body(i - 1) and t <= 0: up.append("상승장악형")
    if bull(i - 1) and bear(i) and o[i] >= c[i - 1] and c[i] <= o[i - 1] and body(i) > body(i - 1) and t >= 0: dn.append("하락장악형")
    tol = lambda a, x: abs(a - x) <= max(a, x) * 0.003
    if t < 0 and bear(i - 1) and bull(i) and tol(l[i], l[i - 1]): up.append("상승집게형")
    if t > 0 and bull(i - 1) and bear(i) and tol(h[i], h[i - 1]): dn.append("하락집게형")
    if bear(i - 1) and bull(i) and o[i] < l[i - 1] and c[i] > (o[i - 1] + c[i - 1]) / 2 and c[i] < o[i - 1] and t <= 0: up.append("관통형")
    if bull(i - 1) and bear(i) and o[i] > h[i - 1] and c[i] < (o[i - 1] + c[i - 1]) / 2 and c[i] > o[i - 1] and t >= 0: dn.append("먹구름형")
    j = i - 1; tt = trend(i - 1)
    if tt < 0 and bear(i - 2) and body(i - 2) > rng(i - 2) * 0.5 and body(j) <= rng(j) * 0.3 and max(o[j], c[j]) < c[i - 2] and bull(i) and c[i] > (o[i - 2] + c[i - 2]) / 2: up.append("샛별형")
    if tt > 0 and bull(i - 2) and body(i - 2) > rng(i - 2) * 0.5 and body(j) <= rng(j) * 0.3 and min(o[j], c[j]) > c[i - 2] and bear(i) and c[i] < (o[i - 2] + c[i - 2]) / 2: dn.append("석별형")
    return up, dn

def divergence(w, r):
    """최근 26주 안의 두 저점: 주가는 더 낮은데 RSI는 더 높으면 상승 다이버전스"""
    lows = [i for i in range(max(2, len(w) - 26), len(w) - 1) if w[i][3] <= w[i - 1][3] and w[i][3] <= w[i + 1][3] and w[i][3] <= w[i - 2][3] and r[i] is not None]
    if len(lows) < 2: return False
    a, b = lows[-2], lows[-1]
    return b - a >= 3 and w[b][3] < w[a][3] and r[b] > r[a] and r[b] < 45

def judge(code, px, fin):
    w = px["w"]
    if len(w) < 40: return None
    cl = [x[4] for x in w]; r = rsi(cl); sig = sma(r, 9)
    if r[-1] is None or sig[-1] is None: return None
    cross = None
    for k in (1, 2):
        if r[-k] is not None and sig[-k] is not None and r[-k - 1] is not None and sig[-k - 1] is not None and r[-k] > sig[-k] and r[-k - 1] <= sig[-k - 1]:
            cross = k; break
    near = cross is None and r[-1] <= sig[-1] and sig[-1] - r[-1] <= 2 and r[-1] > r[-2]
    op = [x for x in (fin or {}).get("op", [])]
    ops = [x for x in op if x is not None][-4:]
    improve = len(ops) == 4 and ops[1] < ops[2] < ops[3] and ops[0] < ops[1]
    turn = len(ops) >= 2 and ops[-1] > 0 and any(x <= 0 for x in ops[-3:-1])
    fund = improve or turn
    vol20 = sum(x[5] for x in w[-21:-1]) / 20 if len(w) > 21 else 0
    volx = (w[-1][5] / vol20) if vol20 else 0
    cu, cdn = candles(w)
    du, ddn = candles(px.get("d") or [])
    div = divergence(w, r)
    # 일봉 확인: 일봉 RSI(14)가 시그널(9일 평균) 위 + 종가가 20일선 위. 주봉 신호는 일주일 내내 유지되므로 매일 달라지는 확인 지표를 따로 셈
    dd = px.get("d") or []; dconf = 0
    if len(dd) > 40:
        dc = [x[4] for x in dd]; dr = rsi(dc); ds = sma(dr, 9); m20 = sma(dc, 20)
        for i in range(len(dc) - 1, 0, -1):
            if dr[i] is not None and ds[i] is not None and m20[i] is not None and dr[i] > ds[i] and dc[i] > m20[i]: dconf += 1
            else: break
    # 가중치 (2024.6~2026.9 백테스트 16,856건 기준, 2026.12.3 개정)
    #  하락 캔들만 8주 초과수익 -3.7%p로 통계적으로 유의 → -2점. RSI≤50·거래량·다이버전스·상승캔들은 효과 없음 → 0점(태그만)
    #  추세 지표(RSI>50 돌파, 52주 고가 근처, 정배열)는 + 방향이나 유의하지 않아 0점 태그로 추적
    pts, why = 0, []
    m10, m30 = sma(cl, 10), sma(cl, 30); hi52 = max(x[2] for x in w[-52:])
    if cross:
        why.append(f"주봉 RSI 시그널 상향 돌파({'이번 주·잠정' if cross == 1 else '지난주·확정'})")
        rc = r[-cross]
        why.append(f"돌파 시 RSI {rc:.0f}" + (" ≤ 50" if rc <= 50 else " > 50"))
    if volx >= 1.2: why.append(f"거래량 20주 평균의 {volx:.1f}배")
    if div: why.append("주봉 상승 다이버전스")
    if cl[-1] >= hi52 * 0.85: why.append("52주 고가 15% 이내")
    if m10[-1] and m30[-1] and cl[-1] > m10[-1] > m30[-1]: why.append("주봉 정배열")
    if cdn or ddn: pts -= 2
    return {"c": code, "dconf": dconf, "rsi": round(r[-1], 1), "sig": round(sig[-1], 1), "cross": cross, "near": near,
            "fund": fund, "fund_t": "3분기 연속 영업이익 증가" if improve else "영업이익 흑자 전환" if turn else "",
            "op": ops, "q": (fin or {}).get("q", [])[-4:], "volx": round(volx, 2), "div": div,
            "cu": cu, "cd": cdn, "du": du, "dd": ddn, "pts": pts, "why": why,
            "close": cl[-1], "wk": w[-1][0], "rs": [round(x, 1) if x is not None else None for x in r[-26:]], "sg": [round(x, 1) if x is not None else None for x in sig[-26:]]}

STREAK = os.path.join(CACHE, "pass_days.json")
def streaks(passed, now):
    """종목별 통과한 날짜를 모아 '연속 통과 영업일 수'를 passed 항목에 붙인다 (영업일 달력은 KOSPI 일별 이력)"""
    try: pdays = json.load(open(STREAK, encoding="utf-8"))
    except Exception: pdays = {}
    today = now.strftime("%Y%m%d")
    for x in passed:
        ds = pdays.setdefault(x["c"], [])
        if today not in ds: ds.append(today)
        pdays[x["c"]] = ds[-30:]
    try: cal = [d for d, _ in json.load(open(os.path.join(ROOT, "docs", "krmkt.json"), encoding="utf-8"))["ihist"]["KOSPI"]]
    except Exception: cal = []
    if not cal or cal[-1] < today: cal = cal + [today]
    for x in passed:
        ds, n = set(pdays.get(x["c"], [])), 0
        for d in reversed(cal):
            if d > today: continue
            if d in ds: n += 1
            else: break
        x["streak"] = n
    json.dump(pdays, open(STREAK, "w", encoding="utf-8"))

SWING = os.path.join(ROOT, "docs", "swing.json")
SWING_LOG = os.path.join(ROOT, "docs", "swing_log.json")
def swing(code, px):
    """스윙(1~2주) 신호: 일봉 RSI(14)가 Signal(6)을 RSI 50 아래에서 상향 돌파(최근 2거래일 안) + RSI 저점 상승(최근 10일 저점 > 그 전 20일 저점)
    백테스트(최근 1년, 1,652종목): RSI<50 돌파 전체 10일 승률 38%·시장 대비 -0.31% → 저점 상승 조건 추가 시 47%·+0.60%, 거래량 1.5배까지 겹치면 49%·+1.29%"""
    d = px.get("d") or []
    if len(d) < 40: return None
    cl = [x[4] for x in d]; r = rsi(cl); sg = sma(r, 6); m5 = sma(cl, 5)
    if r[-1] is None or sg[-1] is None or r[-1] <= sg[-1]: return None
    k = next((k for k in (1, 2) if None not in (r[-k], sg[-k], r[-k-1], sg[-k-1]) and r[-k] > sg[-k] and r[-k-1] <= sg[-k-1]), None)
    if not k or r[-k] >= 50: return None
    lo1 = min(x for x in r[-10:] if x is not None); lo0 = min(x for x in r[-30:-10] if x is not None)
    if lo1 <= lo0: return None
    v20 = sum(x[5] for x in d[-21:-1]) / 20; volx = d[-1][5] / v20 if v20 else 0
    tags = ["RSI 저점 상승"]
    if volx >= 1.5: tags.append(f"거래량 {volx:.1f}배")
    if r[-k] - r[-k - 1] >= 5: tags.append("돌파일 RSI 급등")
    if m5[-1] and cl[-1] > m5[-1]: tags.append("5일선 위")
    cu, cd = candles(d)
    if cu: tags.append("상승캔들 " + "·".join(cu))
    if cd: tags.append("⚠ " + "·".join(cd))
    return {"c": code, "k": k, "rsi": round(r[-1], 1), "sig": round(sg[-1], 1), "rx": round(r[-k], 1), "lo": [round(lo0, 1), round(lo1, 1)],
            "volx": round(volx, 2), "tags": tags, "day": d[-1][0], "p": d[-1][4], "strong": volx >= 1.5 or r[-k] - r[-k - 1] >= 5}

def swing_log(rows, now):
    try: lg = json.load(open(SWING_LOG, encoding="utf-8"))
    except Exception: lg = {"rows": []}
    have = {(x["c"], x["day"]) for x in lg["rows"]}
    for x in rows:
        if x["k"] == 1 and (x["c"], x["day"]) not in have:
            lg["rows"].append({"c": x["c"], "n": x["n"], "day": x["day"], "p": x["p"], "tags": x["tags"]})
    for r_ in lg["rows"]:
        try: d = json.load(open(os.path.join(CACHE, "px", r_["c"] + ".json")))["d"]
        except Exception: continue
        i = next((k for k, b in enumerate(d) if b[0] == r_["day"]), None)
        if i is None: continue
        for h in (5, 10):
            if i + h < len(d): r_[f"r{h}"] = round((d[i + h][4] / r_["p"] - 1) * 100, 2)
        r_["rn"] = round((d[-1][4] / r_["p"] - 1) * 100, 2)
    lg["generated"] = now.isoformat(timespec="minutes")
    json.dump(lg, open(SWING_LOG, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

LOG = os.path.join(ROOT, "docs", "scr_log.json")
COOLDOWN_D = 20   # 같은 종목이 다시 통과해도 20일 안이면 새 신호로 치지 않음
def signal_log(passed, old, names, now):
    """스크리너에 새로 들어온 종목을 기록하고 5·10·20거래일 수익률을 추적 (기준 강화용)"""
    try: lg = json.load(open(LOG, encoding="utf-8"))
    except Exception: lg = {"rows": []}
    rows = lg["rows"]; today = now.strftime("%Y%m%d")
    try: sec_chg = {x["name"]: x.get("chg") or 0 for x in json.load(open(os.path.join(ROOT, "docs", "krmkt.json"), encoding="utf-8")).get("sectors", [])}
    except Exception: sec_chg = {}
    prev = {x["c"] for x in old.get("passed", [])} if rows else set()   # 첫 기록 때는 현재 통과 종목 전부 오늘 신호로
    last = {}
    for r in rows: last[r["c"]] = max(last.get(r["c"], ""), r["d"])
    for x in passed:
        if x["c"] in prev: continue
        if x["c"] in last and (now - dt.datetime.strptime(last[x["c"]], "%Y%m%d").replace(tzinfo=KST)).days < COOLDOWN_D: continue
        try: d = json.load(open(os.path.join(CACHE, "px", x["c"] + ".json")))["d"]
        except Exception: continue
        if not d: continue
        tags = []
        if any("RSI" in w and "≤" in w for w in x["why"]): tags.append("RSI≤50")
        if any("RSI" in w and "> 50" in w for w in x["why"]): tags.append("RSI>50 돌파")
        if "52주 고가 15% 이내" in x["why"]: tags.append("52주 고가 근처")
        if "주봉 정배열" in x["why"]: tags.append("정배열")
        if x["volx"] >= 1.2: tags.append("거래량")
        if x["div"]: tags.append("다이버전스")
        if x["cu"] or x["du"]: tags.append("상승캔들")
        if x["cd"] or x["dd"]: tags.append("하락캔들")
        if x.get("dconf", 0) >= 3: tags.append("일봉 확인 3일+")
        tags.append("주봉 확정" if x["cross"] == 2 else "주봉 잠정")
        tags.append(x["fund_t"])
        # 이벤트성 움직임 구분: 신호 당일 급등·갭상승, 업종 동반 강세 (증안펀드 같은 정책 이슈로 업종이 한꺼번에 뛰는 경우)
        if len(d) >= 2:
            ch = d[-1][4] / d[-2][4] - 1; gap = d[-1][1] / d[-2][4] - 1
            if ch >= 0.07: tags.append("당일 급등(+7%↑)")
            if gap >= 0.03: tags.append("갭상승(+3%↑)")
        sec = (names.get(x["c"]) or [None] * 6)[5]
        if sec and sec_chg.get(sec, 0) >= 3: tags.append("업종 동반 강세(+3%↑)")
        rows.append({"c": x["c"], "n": x["n"], "d": today, "bar": d[-1][0], "p": d[-1][4], "pts": x["pts"], "tags": tags, "mv": x["mv"]})
    for r in rows:
        try: d = json.load(open(os.path.join(CACHE, "px", r["c"] + ".json")))["d"]
        except Exception: continue
        i = next((k for k, b in enumerate(d) if b[0] == r["bar"]), None)
        if i is None: continue
        for h in (5, 10, 20):
            if i + h < len(d): r[f"r{h}"] = round((d[i + h][4] / r["p"] - 1) * 100, 2)
        r["rn"] = round((d[-1][4] / r["p"] - 1) * 100, 2); r["days"] = len(d) - 1 - i
        y = names.get(r["c"])
        if y and len(y) > 6 and y[6]: r["rn"] = round((y[6] / r["p"] - 1) * 100, 2)
    lg["rows"] = rows; lg["generated"] = now.isoformat(timespec="minutes")
    json.dump(lg, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"[SCR] 신호 기록 {len(rows)}건")

def run():
    now = dt.datetime.now(KST)
    try: kr = json.load(open(os.path.join(ROOT, "docs", "krmkt.json"), encoding="utf-8"))
    except Exception: print("[SCR] krmkt.json 없음"); return
    names = {y[0]: y for y in kr.get("stocks", [])}
    uni = [y[0] for y in kr.get("stocks", []) if (y[3] or 0) >= MIN_MV and not y[1].endswith(("우", "우B", "우C")) and "스팩" not in y[1]]
    os.makedirs(os.path.join(CACHE, "px"), exist_ok=True); os.makedirs(os.path.join(CACHE, "fin"), exist_ok=True)
    old = {}
    try: old = json.load(open(OUT, encoding="utf-8"))
    except Exception: pass
    prev = {x["c"]: x for x in old.get("all", [])}
    market_hours = now.weekday() < 5 and 9 <= now.hour < 16
    hot = {c for c, x in prev.items() if x.get("near") or x.get("cross")}
    def age_h(p):
        try: return (now - dt.datetime.fromisoformat(json.load(open(p, encoding="utf-8"))["at"])).total_seconds() / 3600
        except Exception: return 1e9
    todo = []
    for c in uni:
        pp = os.path.join(CACHE, "px", c + ".json")
        a = age_h(pp)
        if a > PX_FRESH_H or (market_hours and c in hot and a > 1): todo.append((0 if a > 1e8 else 1 if c in hot else 2, c))
    todo = [c for _, c in sorted(todo)][:BUDGET]
    t0 = time.time()
    for c in todo:
        if time.time() - t0 > 420: break
        px = fetch_px(c, now)
        if px: json.dump(px, open(os.path.join(CACHE, "px", c + ".json"), "w"))
        fp = os.path.join(CACHE, "fin", c + ".json")
        if age_h(fp) > FIN_FRESH_D * 24:
            fin = fetch_fin(c, now)
            if fin: json.dump(fin, open(fp, "w"))
        time.sleep(0.05)
    # 사이트 차트용 사본 (주봉 2년 · 일봉 1년)
    os.makedirs(os.path.join(ROOT, "docs", "px"), exist_ok=True)
    for c in uni:
        dst = os.path.join(ROOT, "docs", "px", c + ".json")
        if c not in todo and os.path.exists(dst): continue
        try:
            px = json.load(open(os.path.join(CACHE, "px", c + ".json")))
            json.dump({"w": px["w"][-104:], "d": px.get("d", [])[-250:]}, open(dst, "w"), separators=(",", ":"))
        except Exception: pass
    # 장 마감 후(15:40~) 하루 한 번: 전 종목 일봉만 빠르게 갱신 (스윙 신호는 당일 종가 기준이어야 함)
    flag = os.path.join(CACHE, "daily_done.txt")
    done = open(flag).read().strip() if os.path.exists(flag) else ""
    if now.weekday() < 5 and (now.hour, now.minute) >= (15, 40) and done != now.strftime("%Y%m%d"):
        t1 = time.time(); n = 0
        end = now.strftime("%Y%m%d") + "2359"
        for c in uni:
            if time.time() - t1 > 480: break
            pp = os.path.join(CACHE, "px", c + ".json")
            try: px = json.load(open(pp))
            except Exception: continue
            j = get(f"https://api.stock.naver.com/chart/domestic/item/{c}/day?startDateTime={(now - dt.timedelta(days=20)).strftime('%Y%m%d')}0000&endDateTime={end}")
            if not j: continue
            new = {x["localDate"]: [x["localDate"], x["openPrice"], x["highPrice"], x["lowPrice"], x["closePrice"], x.get("accumulatedTradingVolume") or 0] for x in j if x.get("closePrice")}
            dd = {b[0]: b for b in px.get("d", [])}; dd.update(new)
            px["d"] = [dd[k] for k in sorted(dd)][-260:]
            json.dump(px, open(pp, "w")); n += 1
            json.dump({"w": px["w"][-104:], "d": px["d"][-250:]}, open(os.path.join(ROOT, "docs", "px", c + ".json"), "w"), separators=(",", ":"))
        else:
            open(flag, "w").write(now.strftime("%Y%m%d"))
        print(f"[SCR] 장 마감 일봉 갱신 {n}종목 · {time.time() - t1:.0f}초")
    res = []
    for c in uni:
        try:
            px = json.load(open(os.path.join(CACHE, "px", c + ".json")))
        except Exception: continue
        try: fin = json.load(open(os.path.join(CACHE, "fin", c + ".json")))
        except Exception: fin = None
        try: j = judge(c, px, fin)
        except Exception: j = None
        if not j: continue
        y = names.get(c); j["n"] = y[1]; j["mv"] = y[3]; j["chg"] = y[2]; j["sec"] = y[5]; j["m"] = y[4]
        res.append(j)
    sw = []
    for c in uni:
        try: px = json.load(open(os.path.join(CACHE, "px", c + ".json")))
        except Exception: continue
        try: j = swing(c, px)
        except Exception: j = None
        if j:
            y = names.get(c); j["n"] = y[1]; j["mv"] = y[3]; j["chg"] = y[2]; j["sec"] = y[5]; sw.append(j)
    sw.sort(key=lambda x: (not x["strong"], x["k"], -x["mv"]))
    json.dump({"generated": now.isoformat(timespec="minutes"), "rows": sw}, open(SWING, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    swing_log(sw, now)
    print(f"[SCR] 스윙 신호 {len(sw)} (강한 신호 {sum(1 for x in sw if x['strong'])})")
    passed = sorted([x for x in res if x["fund"] and x["cross"]], key=lambda x: (-x["pts"], x["cross"], -x["mv"]))
    near = sorted([x for x in res if x["fund"] and x["near"]], key=lambda x: -x["mv"])[:30]
    streaks(passed, now)
    signal_log(passed, old, names, now)
    slim = lambda x: {k: x[k] for k in ("c", "near", "cross")}
    keep = ("c", "dconf", "rsi", "sig", "cross", "near", "fund", "fund_t", "op", "q", "volx", "div", "cu", "cd", "du", "dd", "pts", "why", "wk")
    for x in res: x.setdefault("streak", 0)
    json.dump({"generated": now.isoformat(timespec="minutes"), "rows": {x["c"]: {k: x[k] for k in keep} for x in res}},
              open(os.path.join(ROOT, "docs", "scr_all.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"generated": now.isoformat(timespec="minutes"), "universe": len(uni), "filled": len(res),
               "passed": passed, "near": near, "all": [slim(x) for x in res]}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"[SCR] 대상 {len(uni)} · 판정 {len(res)} · 갱신 {len(todo)} · 통과 {len(passed)} · 근접 {len(near)} · {time.time() - t0:.0f}초")

if __name__ == "__main__":
    run()
