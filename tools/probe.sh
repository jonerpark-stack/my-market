echo "=== robots"; curl -s -m 15 -A "Mozilla/5.0" https://kospilab.com/robots.txt | head -c 800; echo
curl -s -m 15 -A "Mozilla/5.0" https://kospilab.com/ > k.html; echo "=== size $(wc -c < k.html)"
echo "=== urls"; grep -oE '(https?:)?//[a-zA-Z0-9./_-]+\.(js|json)[^"'"'"' ]*|"/api/[^"]+"|fetch\([^)]{0,120}\)' k.html | sort -u | head -30
for j in $(grep -oE 'src="[^"]+\.js[^"]*"' k.html | sed 's/src="//;s/"$//' | head -8); do case $j in http*) u=$j;; //*) u=https:$j;; *) u=https://kospilab.com$j;; esac; echo "=== js $u"; curl -s -m 15 -A "Mozilla/5.0" "$u" | grep -oE '(fetch|axios[.a-z]*)\([^)]{0,160}\)|"https?://[^"]{0,120}(api|json|quote|price)[^"]{0,80}"|/api/[a-zA-Z0-9/_-]+' | sort -u | head -15; done
