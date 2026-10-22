#!/bin/sh
# GAIA Network Genesis — R6080 phase-one management bootstrap.
# Only run LOCALLY or over authorized direct Ethernet on a verified OpenWrt R6080.
# IMPORTANT: LAN IP changes to 10.77.10.1; renew operator's wired NIC, then ACK.
# If no ACK is created in 180 seconds, the original config is restored.
set -eu
[ "${GAIA_CONFIRM:-}" = "NETGEAR_R6080_PHASE1" ] || {
  echo "BLOCKED: set GAIA_CONFIRM=NETGEAR_R6080_PHASE1 after physical verification" >&2
  exit 2
}
for util in uci ubus jsonfilter sha256sum nohup; do
  command -v "$util" >/dev/null 2>&1 || { echo "Missing $util" >&2; exit 3; }
done
BOARD="$(ubus -S call system board | jsonfilter -e '@.board_name')"
[ "$BOARD" = "netgear,r6080" ] || {
  echo "BLOCKED: unexpected board $BOARD" >&2
  exit 4
}
# Avoid same-subnet dual-homing while LAN still has the factory address.
WAN_UP="$(ubus -S call network.interface.wan status 2>/dev/null | jsonfilter -e '@.up' || true)"
[ "$WAN_UP" != "true" ] || {
  echo "BLOCKED: unplug AT&T cable from Netgear WAN before LAN bootstrap" >&2
  exit 7
}
[ -r /etc/config/network ] && [ -r /etc/config/firewall ] && [ -r /etc/config/dhcp ] || exit 5
uci -q get network.lan >/dev/null || { echo "Missing lan section" >&2; exit 6; }
uci -q get network.wan >/dev/null || { echo "Missing wan section" >&2; exit 6; }
B="/root/gaia-backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$B"
cp -p /etc/config/network "$B/network"
cp -p /etc/config/firewall "$B/firewall"
cp -p /etc/config/dhcp "$B/dhcp"
sha256sum "$B/network" "$B/firewall" "$B/dhcp" > "$B/before.sha256"
printf "%s\n" "$B" > /root/gaia-last-backup-path
cat > "$B/rollback.sh" <<EOF
#!/bin/sh
set -eu
cp -p "$B/network" /etc/config/network
cp -p "$B/firewall" /etc/config/firewall
cp -p "$B/dhcp" /etc/config/dhcp
/etc/init.d/network restart || true
/etc/init.d/firewall restart || true
/etc/init.d/dnsmasq restart || true
echo ROLLED_BACK > "$B/ROLLED_BACK"
EOF
chmod 700 "$B/rollback.sh"
# Stage the only network mutation permitted at Phase 1: wired management subnet.
uci set network.lan.ipaddr='10.77.10.1'
uci set network.lan.netmask='255.255.255.0'
uci set network.wan.proto='dhcp'
uci set dhcp.lan.start='100'
uci set dhcp.lan.limit='100'
uci set dhcp.lan.leasetime='12h'
# Keep the protected AT&T native LAN invisible to project-LAN clients.
uci -q delete firewall.gaia_household_deny || true
uci set firewall.gaia_household_deny='rule'
uci set firewall.gaia_household_deny.name='GAIA-block-household'
uci set firewall.gaia_household_deny.src='lan'
uci set firewall.gaia_household_deny.dest='wan'
uci set firewall.gaia_household_deny.dest_ip='192.168.1.0/24'
uci set firewall.gaia_household_deny.proto='all'
uci set firewall.gaia_household_deny.target='REJECT'
uci set firewall.gaia_household_deny.enabled='1'
uci commit network
uci commit dhcp
uci commit firewall
# Detached rollback timer survives SSH disconnect on management-address change.
nohup sh -c "sleep 180; [ -f '$B/ACK' ] || sh '$B/rollback.sh'" </dev/null >/dev/null 2>&1 &
echo "Backup: $B"
echo "NEXT: reconnect over Ethernet at 10.77.10.1 and ACK:"
echo "  touch \"$(cat /root/gaia-last-backup-path)/ACK\""
echo "Failure to ACK restores original configuration after 180 seconds."
/etc/init.d/firewall restart
/etc/init.d/dnsmasq restart
/etc/init.d/network restart
