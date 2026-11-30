for s in SKHY SMSN.IL "KRW=X"; do echo "=== $s"; curl -s -m 15 -A "Mozilla/5.0" "https://query1.finance.yahoo.com/v8/finance/chart/$s?range=1mo&interval=1d" | python3 -c "
import json,sys,datetime as dt
r=json.load(sys.stdin)['chart']['result'][0];m=r['meta'];print(m.get('longName'),m.get('exchangeName'),m.get('currency'),m.get('regularMarketPrice'),m.get('regularMarketTime'))
print([(dt.datetime.utcfromtimestamp(t).strftime('%m%d'),round(c,2)) for t,c in zip(r['timestamp'],r['indicators']['quote'][0]['close']) if c][-6:])" 2>&1 | tail -3; done
