for u in \
 "https://m.stock.naver.com/api/index/FUT/basic" \
 "https://m.stock.naver.com/api/index/FUT/price?pageSize=3&page=1" \
 "https://polling.finance.naver.com/api/realtime/domestic/index/FUT" \
 "https://polling.finance.naver.com/api/realtime/domestic/futures/FUT" \
 "https://m.stock.naver.com/front-api/futures/night?category=KOSPI200" \
 "https://query1.finance.yahoo.com/v7/finance/spark?symbols=SKHY,SMSN.IL,005930.KS&range=1d&interval=5m&includePrePost=true" ; do
 echo "=== $u"; curl -s -m 15 -A "Mozilla/5.0" "$u" | head -c 700; echo; done
echo "=== naver fut page"; curl -s -m 15 -A "Mozilla/5.0" "https://m.stock.naver.com/domestic/index/FUT/total" | grep -oE '"[a-zA-Z/._-]*api[^"]{0,80}"' | sort -u | head -20
