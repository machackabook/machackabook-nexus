# GAIA / NEXUS — Network Genesis
**Private infrastructure-as-code controller · TDOC-GOD-NETWORK-20261022-0001-v1.0**

One GitHub repository controls *desired state*, dynamic routine ordering, verified source manifests, execution receipts, and phased hardware provisioning for new or rebuilt physical networks.

This is a **working, fail-closed Phase 0/1 implementation**, not a claim that your AT&T gateway or Netgear router has already been reset/configured.

## Run the wired host audit — one command
```bash
gh repo clone machackabook/machackabook-nexus && cd machackabook-nexus && gh pr checkout 1 && python3 -m unittest discover -s tests -v && python3 tools/gaia_net.py pipeline
```
When PR #1 is merged into main, omit `gh pr checkout 1`. Until then it is required because the source exists on the PR branch, not main.

## Source-of-truth files
- `network/site.json` — AT&T household edge, R6080 physical links, 11 target zones, planned device identities.
- `network/routines.json` — dependencies for R00–R90, always-on Ethernet, WAN status, physical failover constraints.
- `network/binaries.lock.json` — upstream OpenWrt 25.12.2 exact R6080 image URLs plus nmrpflash v0.9.27 platform ZIP packages, all SHA-256 pinned.
- `tools/gaia_net.py` — live observations, checks, schema proof, content-addressed receipts, source verification.
- `tools/fabricd.py` — actual loopback HTTP health and routine API available when WAN is down (`python3 tools/fabricd.py`).
- `network/templates/r6080_phase1.sh` — board-guarded local Phase 1 UCI change with rollback timer.
- `network/templates/gaia-network-sentinel.service` — Linux always-on observer (optional host installation).
- `tests/test_gaia_net.py`, `tests/test_fabricd.py` — executable validation and real HTTP loopback tests.
- `.github/workflows/gaia-network-genesis.yml` — PR proof gates; manually started local preparation.
- `tools/diagnose_actions.sh`, `docs/REMEDY_ACTIONS_STARTUP.md` — live GitHub Actions startup-failure evidence, no made-up test output.

See [network runbook](docs/NETWORK_RUNBOOK.md) for full wired/firmware/ATT boot sequence.

## Safety-critical cold-start ordering
Reset the AT&T edge and restore household devices first. Provision the R6080 by direct Ethernet while its WAN is **physically unplugged**; only connect Netgear WAN to AT&T after moving/acknowledging Netgear LAN onto 10.77.10.1. First verify the reset AT&T gateway still uses the declared 192.168.1.0/24 network; if not, block WAN attachment and update the firewall design. This prevents same-subnet WAN/LAN conflicts.

## Non-negotiable invariant
The local Ethernet service fabric survives WAN loss. WAN is for outbound connectivity and consented private remote access. A replacement machine is joined by inventory/attestation and appropriate driver profile rather than by pretending all devices have identical hardware.

**Promotion state: DRAFT / L1 observed, NOT L5 production.** All eleven VLANs remain planned until the physical managed-switch and router hardware are verified.
