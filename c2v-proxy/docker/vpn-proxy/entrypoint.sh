#!/bin/bash
set -e

OVPN_FILE="${OVPN_FILE:-/vpn/config.ovpn}"
AUTH_FILE="${AUTH_FILE:-/tmp/auth.txt}"
SOCKS_PORT="${SOCKS_PORT:-1080}"
HTTP_PORT="${HTTP_PORT:-3128}"
PROXY_USER="${PROXY_USER:-}"
PROXY_PASS="${PROXY_PASS:-}"
ALLOW_LAN="${ALLOW_LAN:-1}"
TINY_CFG="/tmp/tinyproxy.conf"

echo "[vpn-proxy] Starting OpenVPN with config: $OVPN_FILE"

if [ -n "$VPN_USERNAME" ] && [ -n "$VPN_PASSWORD" ]; then
    echo "$VPN_USERNAME" > "$AUTH_FILE"
    echo "$VPN_PASSWORD" >> "$AUTH_FILE"
    chmod 600 "$AUTH_FILE"
fi

WORK_OVPN="/tmp/config.ovpn"
cp "$OVPN_FILE" "$WORK_OVPN"

if grep -q "auth-user-pass" "$WORK_OVPN"; then
    sed -i 's|auth-user-pass.*|auth-user-pass '"$AUTH_FILE"'|g' "$WORK_OVPN"
fi

openvpn --config "$WORK_OVPN" --daemon --log /var/log/openvpn.log --writepid /var/run/openvpn.pid

echo "[vpn-proxy] Waiting for VPN tunnel..."
for i in $(seq 1 60); do
  if ip link show tun0 &>/dev/null || ip link show tap0 &>/dev/null; then
    echo "[vpn-proxy] VPN tunnel established"
    break
  fi
  if [ "$i" -eq 60 ]; then
    echo "[vpn-proxy] ERROR: VPN tunnel failed to establish"
    cat /var/log/openvpn.log 2>/dev/null || true
    exit 1
  fi
  sleep 2
done

TUN_IF=$(ip -o link show type tun 2>/dev/null | awk -F': ' '{print $2}' | head -1)
if [ -z "$TUN_IF" ]; then
    TUN_IF=$(ip -o link show type tap 2>/dev/null | awk -F': ' '{print $2}' | head -1)
fi

if [ -n "$TUN_IF" ]; then
    VPN_GW=$(ip route | grep "dev $TUN_IF" | grep -v default | head -1 | awk '{print $1}' | cut -d. -f1-3).1
    ip route del default 2>/dev/null || true
    ip route add default via "$VPN_GW" dev "$TUN_IF" 2>/dev/null || ip route add default dev "$TUN_IF"
    echo "[vpn-proxy] Default route via $TUN_IF"
fi

if [ "$ALLOW_LAN" = "1" ]; then
    BIND_ADDR="0.0.0.0"
else
    BIND_ADDR="127.0.0.1"
fi

# --- SOCKS5 (microsocks) ---
MICROSOCKS_ARGS="-i $BIND_ADDR -p $SOCKS_PORT"
if [ -n "$PROXY_USER" ] && [ -n "$PROXY_PASS" ]; then
    MICROSOCKS_ARGS="$MICROSOCKS_ARGS -u $PROXY_USER -P $PROXY_PASS"
fi
echo "[vpn-proxy] Starting microsocks SOCKS5 on ${BIND_ADDR}:${SOCKS_PORT}"
microsocks $MICROSOCKS_ARGS &
SOCKS_PID=$!

# --- HTTP (tinyproxy) ---
{
  echo "User nobody"
  echo "Group nogroup"
  echo "Port ${HTTP_PORT}"
  echo "Listen ${BIND_ADDR}"
  echo "Timeout 600"
  echo "MaxClients 100"
  if [ "$ALLOW_LAN" = "1" ]; then
    echo "Allow 0.0.0.0/0"
  else
    echo "Allow 127.0.0.1"
  fi
  if [ -n "$PROXY_USER" ] && [ -n "$PROXY_PASS" ]; then
    echo "BasicAuth ${PROXY_USER} ${PROXY_PASS}"
  fi
  echo "DisableViaHeader Yes"
} > "$TINY_CFG"

echo "[vpn-proxy] Starting tinyproxy HTTP on ${BIND_ADDR}:${HTTP_PORT}"
tinyproxy -d -c "$TINY_CFG" &
HTTP_PID=$!

cleanup() {
  kill "$SOCKS_PID" "$HTTP_PID" 2>/dev/null || true
}
trap cleanup EXIT

# Keep container alive while either proxy runs
while kill -0 "$SOCKS_PID" 2>/dev/null && kill -0 "$HTTP_PID" 2>/dev/null; do
  sleep 5
done

echo "[vpn-proxy] ERROR: proxy process exited"
wait "$SOCKS_PID" || true
wait "$HTTP_PID" || true
exit 1
