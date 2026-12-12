# R04.2 VPS Audit — vps01.zinverno.dev (read-only)

**Date:** 2026-12-12  
**Target:** `vps01.zinverno.dev` · Ubuntu 24.04.5 · 4 vCPU / 7.8 GiB / ~59 GB  
**Scope:** read-only capacity and network audit — **no VPS changes performed**

## Access status

| Attempt | Result |
| --- | --- |
| `ssh root@vps01.zinverno.dev` | **DNS**: name not resolved from this host |
| `ssh root@vps01` / `zinverno@vps01` | Host reachable via `/etc/hosts` / tailscale-style name; **Permission denied (publickey)** |
| `ssh codex-vps` (alias 151.243.145.20) | **REMOTE HOST IDENTIFICATION HAS CHANGED** — not used |
| Authorized operator connection | **NOT AVAILABLE** to this agent |

**VPS measurement: BLOCKED** (no authorized SSH). Below is a **safe read-only command pack** for the operator.

> Do not paste secrets, env values, keys, or DSNs into chat. Filter output.

---

## Operator command pack (run on VPS via authorized SSH)

### Resources
```bash
# CPU / load / uptime
lscpu | sed -n '1,20p'
nproc
uptime
cat /proc/loadavg

# Memory / swap / pressure
free -h
cat /proc/pressure/memory 2>/dev/null || true
swapon --show

# Disk / inodes
df -h /
df -i /

# Docker inventory (names/status only)
docker system df
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}'
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.PIDs}}'
docker volume ls
docker network ls
```

### Networking (no secret values)
```bash
ss -lntup | awk 'NR==1 || $4 ~ /:(80|443|2375|2376|5432|8000|8080|3000)$/'
sudo ufw status verbose 2>/dev/null || sudo iptables -S | head -40
docker ps --format '{{.Names}} {{.Ports}}' | grep -E '5432|postgres' || echo 'no public pg port listed'
```

### Existing services health (no restarts)
```bash
docker ps --filter name=coolify --format '{{.Names}} {{.Status}}'
docker ps --filter name=n8n --format '{{.Names}} {{.Status}}'
docker ps --filter name=habr --format '{{.Names}} {{.Status}}'
systemctl is-active coolify 2>/dev/null || true
```

---

## Capacity estimate (from R04.1 local measurements + VPS specs)

| Component | CPU | Memory | Disk (working set) |
| --- | --- | --- | --- |
| Radar Web | 0.5–1.5 vCPU limit | 256–512 MiB (local 77 MiB idle) | 250 MB image + logs 1–2 GB/yr |
| PostgreSQL 16 | 1–2 vCPU | 512 MiB–1 GiB (shared_buffers 128–256 MB) | 1–10 GB year-1 snapshots + WAL |
| Collector (disabled default) | 0.5 vCPU | 256 MiB | receipts < 500 MB |
| Backups | burst 0.5 CPU | 128 MiB | **2–3× DB size** off-box |
| Coolify + n8n + Habr | existing measured — must not starve | reserve ≥ 3 GiB | reserve ≥ 15 GB |

**Proposal (conservative):** Web 1 vCPU / 512 MiB · PG 2 vCPU / 1 GiB · collector 0.5 / 256 MiB · total ~2.5 vCPU / ~1.8 GiB for Radar stack — fits 4 vCPU / 7.8 GiB **if** existing services stay under ~5 GiB.

**Disk:** 59 GB total — leave ≥ 20 GB free for existing apps + docker images; PG volume + nightly dumps should stay < 15 GB in year 1 for beta dataset scale.

**Public PostgreSQL:** never publish 5432 — private Docker network only (as in local Compose).

---

## Deployment design (validated against local Compose)

1. Immutable GHCR image **by digest** (not `latest`).  
2. Credential-free build; runtime secrets only in Coolify env.  
3. Private DB network; TLS verify-full + SCRAM channel binding; roles owner/reader/collector.  
4. Manual migration job; collector profile **disabled**.  
5. Persistent volume + independent backup custody.  
6. Rollback: previous image digest + volume restore.

Private rehearsal: SSH tunnel to Coolify preview port only — **not created in R04.2**.

## VPS readiness decision

**CONDITIONAL GO** — capacity plan fits specs, but **measured** free CPU/RAM/disk and port conflicts were **not collected** (SSH unavailable).

**Required before R04.3:** operator runs the command pack and confirms ≥ 1.5 vCPU / 1.5 GiB / 15 GB free after existing services, no port 18080/10000/5432 conflicts, Coolify healthy.

**S1 Security:** **PASS** (see `R04_2_SECURITY_REPORT.md`).

**R04.3 private deployment:** requires **both** S1 PASS and this CONDITIONAL GO upgraded to **GO** by measured inventory + separate operator authorization.
