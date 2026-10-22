# GAIA Network Genesis | TDOC-GOD-NETWORK-20261022-0001-v1.0
State: DRAFT, not production-verified. Security: INTERNAL. Origin: NEXUS://0.0.0

## Deployment truth
- GitHub PR = code review + data validation, not a physical cable, router, or live WAN.
- Only a **wired, locally authorized operator host** can touch a private router.
- The AT&T gateway is the protected household edge. Household endpoints at .20/.21/.22 are never reconfigured by GAIA.
- Router reset invalidates previous OpenWrt identity. Stock Netgear firmware DOES NOT offer OpenWrt UCI or SSH.
- Exact Netgear R6080 is 10/100 Fast Ethernet with 8 MB flash and 64 MB RAM. Do not put gigabit fiber behind it when expecting gigabit throughput.
- All eleven zone/VLAN entries are desired state; **none is asserted activated**. A managed VLAN switch and validated router port assignment are needed before full segmentation.
- Ethernet keeps local core, ledger, DNS, and admin paths available when the internet fails. An ordinary cable to the same AT&T gateway is not independent WAN redundancy.
- R6080 has one built-in WAN port. Other computers need separate, provisioned WAN/LTE interfaces to be multihomed; no blanket route injection.

## Canonical wiring contract (first phase only)
1. Complete AT&T gateway reset first; verify native household Wi-Fi and the three protected devices independently.
2. Leave the Netgear blue WAN **UNPLUGGED** while its LAN still uses factory 192.168.1.1/24.
3. Netgear LAN 1 → dedicated, authorized Linux controller Ethernet NIC.
4. Confirm exact R6080 board; install OpenWrt via direct Ethernet only if needed; configure and ACK Netgear LAN 10.77.10.1.
5. **Only now**, after verifying the AT&T LAN is actually 192.168.1.0/24 with gateway 192.168.1.254, connect AT&T Fiber LAN port 1 → Netgear blue WAN; verify its distinct project-side route. If the reset AT&T subnet differs, STOP and update the reviewed source and firewall rule before cabling WAN.
6. Netgear LAN 2 → managed VLAN switch *only after* capability discovery.
7. Netgear LAN 3 → local maintenance console, if available.
8. Netgear LAN 4 → isolated staging host, if available.
9. Protected household phones/TV remain on AT&T native LAN, not on project Netgear.
10. The management controller must remain accessible by direct Ethernet independent of an internet login.

## Execution order: always start from physical proof
| Stage | File | Evidence | Recovery |
| --- | --- | --- | --- |
| G00 | network/site.json | Schema + valid non-overlap | Block |
| G01 | network/routines.json | Valid DAG and dependencies | Block |
| G02 | network/binaries.lock.json | Pinned URLs + SHA-256 | Block |
| G03 | tools/gaia_net.py validate | Exit code 0 | No mutation |
| G04 | tools/gaia_net.py discover | Actual local host interfaces | Ledger |
| G05 | tools/gaia_net.py pipeline | Actual routes and uplink observation | Offline mode |
| G06 | tools/gaia_net.py download --kind factory | Verified binary bytes | Reject mismatch |
| G07 | Firmware operator install | Exact board/revision, direct wired install | Vendor recovery |
| G08 | tools/gaia_net.py stage-router | Syntax-valid script, SHA receipt | No mutation |
| G09 | network/templates/r6080_phase1.sh | Authorized board + config backup | 180s rollback |
| G10 | Firewall traversal checks | Protected household denied | Restore backup |
| G11 | Netgear management reachability | 10.77.10.1 SSH pinned host key | Restore old IP |
| G12 | WAN upstream validation | AT&T DHCP/gateway actual values | Local-only fallback |
| G13 | VLAN 10/20/.../99 | VLAN-aware switch/port proof + traversal tests | Keep not activated |
| G14 | Ledger + Tailscale + PXE + media services | Host-specific evidence | Stop failed component |
| G15 | ADAM L5 promotion | Independent EVE verification and cold restore | R4 hold |

## Initial no-mutation command (Linux/ChromeOS with Python 3)
```sh
python3 tools/gaia_net.py pipeline
python3 tools/gaia_net.py stage-router
```
Optional live local API: `python3 tools/fabricd.py --port 8877` then GET `http://127.0.0.1:8877/health` and `/routines`. It deliberately binds loopback only until a LAN TLS access gateway is verified. All receipts are written locally to network/build/ledger.jsonl and are gitignored.
This is real host observation; no interface state is invented.

## Factory reset vs firmware selection
On an R6080 running stock Netgear firmware, first verify the case label and bootloader/recovery path. The manifest additionally pins nmrpflash v0.9.27 platform ZIP files with their published SHA-256 digests. On x86_64 Linux the verified, non-executing download is `python3 tools/gaia_net.py download --kind nmrpflash-linux`. Match the operator OS/architecture; never execute a ZIP as if it were a binary. The documented OpenWrt installation uses **nmrpflash on a directly attached Ethernet host**. Use only the exact pinned factory image and verify SHA-256. Never send the sysupgrade image as a factory install, and never blindly use `sysupgrade` on an unknown device.

OpenWrt R6080 page: https://openwrt.org/toh/netgear/r6080
Pinned source file list: network/binaries.lock.json

## Router Phase 1: human-gated, exactly one management address change
Requires a real OpenWrt installation, direct wired controller, established SSH key trust, and an in-person operator. **This is not executed in CI.**
```sh
# Inspect the router from the DIRECT Ethernet controller first:
ssh -o StrictHostKeyChecking=yes root@192.168.1.1 'ubus -S call system board'
# Stage only after confirming the board string equals "netgear,r6080":
ssh -o StrictHostKeyChecking=yes root@192.168.1.1 'cat >/tmp/gaia-phase1.sh && sh -n /tmp/gaia-phase1.sh' < network/build/r6080_phase1.sh
# Read the change in network/templates/r6080_phase1.sh before approval.
# This will change the router LAN IP and may temporarily break SSH:
ssh -o StrictHostKeyChecking=yes root@192.168.1.1 'GAIA_CONFIRM=NETGEAR_R6080_PHASE1 sh /tmp/gaia-phase1.sh'
# Renew the wired controller DHCP address, re-establish a trusted SSH identity,
# then verify router board, firewall deny rule and 10.77.10.1 before ACK:
ssh -o StrictHostKeyChecking=yes -o HostKeyAlias=192.168.1.1 root@10.77.10.1 \
  '[ "$(ubus -S call system board | jsonfilter -e @.board_name)" = "netgear,r6080" ] && [ "$(uci -q get network.lan.ipaddr)" = "10.77.10.1" ] && [ "$(uci -q get firewall.gaia_household_deny.target)" = "REJECT" ] && touch "$(cat /root/gaia-last-backup-path)/ACK"'
```
The ACK command checks the board, LAN IP and upstream-deny rule before acknowledging. It remains operator-reviewed; do not execute without verifying the physical cable and routing. The rollback timer restores old network/firewall/DHCP after 180 seconds if ACK is not created. **Keep a local console available.**

## Multi-uplink rules
- Multiple network cards do **not** mean independent WAN access.
- Keep local services on the wired management fabric, bound only to approved LAN addresses.
- WAN failover is a separate router/host-specific adapter, never uncontrolled dynamic routes.
- For OpenWrt use an explicitly configured multi-WAN policy (e.g. supported mwan3 variant), test both paths before activation and retain a verified revert.
- Tailscale private overlay advertises only approved project subnets; never advertise AT&T native 192.168.1.0/24.
- Separate firewall rules must restrict route propagation and public access to any GAIA local API.

## Hardware that cannot be silently inferred
AT&T gateway model/credentials and IP passthrough settings; its factory state; MAC addresses for protected devices; actual R6080 software; port-to-switch trunk mappings; connected VLAN-capable switch; secondary physical ISP; NIC/OS on a replacement controller; PXE boot permission. The engine blocks high-risk stages without proof of these facts.

## Security and remedy policy
R0 observe automatically, R1 restart approved local services, R2 scoped reversible network repair, R3 privileged LAN/VLAN/WAN/firewall changes require the human operator and rollback, R4 firmware/imaging/public exposure require explicit second verification. Never bind dashboards to 0.0.0.0 by default. No CORS wildcard local command proxy; no VPN admin exposed on the public WAN. Never store router login, SSH keys, IP passthrough credentials, or private device serials in Git.
