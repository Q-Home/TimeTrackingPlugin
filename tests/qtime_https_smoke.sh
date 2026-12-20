#!/usr/bin/env bash
# Disposable CI runner only. Real Caddy, TLS verification and source-IP filtering.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
temp=$(mktemp -d)
export QT_TMP="$temp"
net="qt-https-test-$RANDOM"
export QT_NET="$net"
trap 'docker compose -p qtci -f "$temp/compose.json" down || true; docker rm -f qtci-web || true; docker network rm "$net" || true' EXIT
docker network create --subnet=172.29.244.0/24 "$net"
docker run -d --name qtci-web --network "$net" --network-alias webapp nginx:alpine
python - <<'PY'
import os,sys,pathlib
sys.path.insert(0,'bin/host')
import qtime_https
root=pathlib.Path(os.environ['QT_TMP'])
cfg, spec=qtime_https.files('172.29.244.1','172.29.244.9',os.environ['QT_NET'])
(root/'Caddyfile').write_text(cfg)
(root/'compose.json').write_text(spec)
PY
dc=(docker compose -p qtci -f "$temp/compose.json")
"${dc[@]}" up -d
ca="$temp/data/caddy/pki/authorities/local/root.crt"
for i in $(seq 1 30); do sudo test -s "$ca" && break; sleep 1; done
"${dc[@]}" logs --tail=20
sudo cp "$ca" "$temp/public.crt"
sudo chmod 644 "$temp/public.crt"
probe() {
    docker run --rm --network "$net" --ip "$1" -v "$temp/public.crt:/ca.crt:ro" \
        curlimages/curl:8.12.1 --silent --show-error --cacert /ca.crt \
        --connect-to 172.29.244.1:8443:gateway:8443 \
        -o /dev/null -w '%{http_code}' https://172.29.244.1:8443/
}
test "$(probe 172.29.244.9)" = 200
test "$(probe 172.29.244.10)" = 403
"${dc[@]}" up -d --force-recreate
sleep 3
sudo cmp "$ca" "$temp/public.crt"
test "$(probe 172.29.244.9)" = 200
