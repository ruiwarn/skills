---
name: openwrt-network-ops
description: Diagnose, optimize, and migrate OpenWrt + AdGuardHome + Passwall/Xray/Sing-box transparent proxy and split-routing setups across macOS/LAN clients. Use when troubleshooting domestic/overseas traffic split-brain, multi-region account restrictions (Apple ID / App Store / Steam), DNS latency or leaks, rule generator scripts, or syncing network configs across OpenWrt routers.
---

# OpenWrt & LAN Split-Routing Maintenance

End-to-end runbook for diagnosing, tuning, and migrating transparent proxy + DNS pipelines (`Client -> AdGuardHome/dnsmasq -> nftables -> Xray/Sing-box/HAProxy -> WAN/VPS`).

## 1. Trace Full Data Flow Before Editing

Never guess where DNS or routing happens—verify every hop with live evidence:

1. **Client Baseline (macOS / Linux)**:
   - Check local proxy/TUN overrides first: `scutil --proxy`, `route -n get default`, `scutil --dns`, dual active NICs (`en0` + `en1`), `/etc/hosts`, and Tailscale/ZeroTier exit nodes.
   - Note macOS cache behavior: `dscacheutil -flushcache` alone may leave `mDNSResponder` TTL cache warm; test fresh resolution directly against the router (`dig @<router_ip>`) and bind test connections with `curl --resolve` when needed.
2. **Identify the Real `:53` Owner on OpenWrt**:
   - Check `ss -tulnp` / `netstat -tulnp` for port `53` before reading Passwall DNS settings.
   - When `AdGuardHome` (or `MosDNS`/`SmartDNS`) listens on `:53` and Passwall `dns_redirect='0'`, Passwall's internal `chinadns-ng`, `dnsmasq` (`5355`), `FakeDNS` (`198.18.0.0/15`), `@psw_gfw`, and `@psw_shunt` are bypassed. Confirm via `nft -t list table inet passwall` packet counters (`packets 0` = dead path).
3. **Kernel Bypass vs Proxy Engine Order**:
   - Inspect `PSW_NAT` / `PSW_MANGLE` / `PSW_OUTPUT_NAT` / `PSW_OUTPUT_MANGLE` in `nftables` first: any destination IP in `@psw_chn` or `@psw_white` `return`s in kernel space and never reaches Xray/Sing-box.
   - Only non-matching TCP/UDP packets enter Xray/Sing-box (`:1041`), where **UCI `config shunt_rules` order in `/etc/config/passwall` directly dictates routing priority top-to-bottom**.

## 2. Prevent Multi-Region Account Split-Brain (Apple / Store / Payment)

- **Eliminate Same-Session Split-Brain**: Never allow storefront/telemetry domains (`itunes.apple.com`, `apps.apple.com`, `bag.itunes.apple.com`, `xp.apple.com` -> CN CDN `@psw_chn`) to exit via domestic broadband while authentication (`appleid`, `gsa`, `idmsa`) and checkout (`buy.itunes.apple.com`, `p*-buy.itunes.apple.com` on `17.0.0.0/8`) fall through into an IDC VPS IP. Simultaneous residential + datacenter IPs in one transaction trigger App Store Media & Purchases risk locks.
- **Dual-Account (CN + Overseas) Strategy**: Network layers cannot distinguish which account is logged into shared endpoints (`gsa.apple.com`, `buy.itunes.apple.com`). Unless the user explicitly requires geo-locked services (Apple TV+, Apple News, Apple Intelligence), route the entire account/store/iCloud family (`geosite:apple-cn`, `geosite:apple@cn`, `geosite:icloud`, `domain:appleid.apple.com`, `domain:idmsa.apple.com`, `domain:gsa.apple.com`, `domain:itunes.apple.com`, plus IP `17.0.0.0/8`) **uniformly via `_direct` (clean domestic residential IP)**.
- **Maintainability Rule**: Place custom service groups in a **standalone Passwall `shunt_rules` section** (e.g., `HP_Apple` bound in `myshunt`) so they remain visible and switchable in LuCI UI—never hide CIDRs like `17.0.0.0/8` inside `/usr/share/passwall/rules/direct_ip` unless explicitly requested.
- **Avoid Akamai Overseas DNS Poisoning**: Do not feed all of `geosite:apple` into domestic DNS (`119.29.29.29`); overseas-only Akamai CNAMEs (e.g., `gspe1-ssl.ls.apple.com`) can resolve to unreachable European Akamai nodes (`2.19.x.x`). Keep domestic DNS rules scoped to `apple-cn` + `icloud` + core auth/store domains.

## 3. Passwall, Xray & SSH Operational Rules

- **Fix Shunt Priority Inversion**: `geosite:geolocation-!cn` (used in `Proxy` / `HP_GlobalProxy`) includes `apple.com`, `microsoft.com`, etc. Always order explicit direct rules (`HP_Apple`, `HP_DirectServices`, `Direct`, `HP_China`) **above** `Proxy` and `HP_GlobalProxy`. Inspect tags with `/usr/bin/geoview -type geosite -action lookup -input /usr/share/v2ray/geosite.dat -value <domain>`.
- **HAProxy Primary/Backup Check**: Verify `/tmp/etc/passwall/haproxy/config.cfg` (and `haproxy_config` `lbss` options) points primary and `backup` servers to **different** node IDs rather than duplicating the same VPS.
- **Safe OpenWrt SSH Execution**:
  - Dropbear closes connections (`exit 255`) on oversized inline command arguments; stream Python/shell payloads via `stdin` (`ssh openwrt 'python3 -' << 'PY'`).
  - Restart Passwall asynchronously (`nohup /etc/init.d/passwall restart >/tmp/psw.log 2>&1 </dev/null &`) when nftables/conntrack flushes would sever the active SSH session.
  - Always create timestamped backups (`cp -a <file> <file>.bak.$(date +%Y%m%d-%H%M%S)`) before modifying `/etc/config/*`, `/etc/AdGuardHome.yaml`, or generator scripts.

## 4. AdGuardHome Latency & Leak Optimization

1. **Benchmark Domestic Upstreams Before Choosing**:
   - Measure UDP 53 RTT directly from OpenWrt to local ISP DNS (`/tmp/resolv.conf.d/resolv.conf.auto`) vs `223.5.5.5` / `223.6.6.6` vs `119.29.29.29`, and verify ISP DNS returns clean `NXDOMAIN` on random non-existent domains.
   - Pair verified local provincial ISP DNS (~1–2ms, optimal provincial CDN locality) with `223.5.5.5` and `223.6.6.6` under `upstream_mode: parallel`; drop slow/misrouting resolvers.
2. **Use IP-Literal Overseas DoH (Zero Bootstrap Penalty)**:
   - OpenWrt `PSW_OUTPUT_NAT` typically redirects TCP only, leaving localhost UDP 53 (`bootstrap_dns: 8.8.8.8`) unproxied to time out against GFW and stall hostname DoH (`dns.google`, `dns9.quad9.net`) by 150ms–10s.
   - Prefer IP-literal DoH (`https://1.1.1.1/dns-query`, `https://8.8.8.8/dns-query`, `https://9.9.9.9/dns-query` — verified via IP SAN TLS certificates, requiring `localhost_proxy='1'` and those IPs in Passwall's `Proxy` rule) and set `bootstrap_dns` to clean domestic DNS (`<ISP_DNS>`, `223.5.5.5`).
3. **Remove Dead QUIC Upstreams**:
   - When Passwall drops outbound `UDP 443` (`udp_proxy_drop_ports='443'`), remove all `quic://...:443` entries from `upstream_dns` and `fallback_dns` in `/etc/AdGuardHome.yaml` to prevent guaranteed blackhole timeouts.
4. **Keep LAN & Reverse PTR Local**:
   - Add `[/lan/]127.0.0.1:<dnsmasq_port>` and `[//]127.0.0.1:<dnsmasq_port>` to `DEFAULT_UPSTREAMS`, and set `use_private_ptr_resolvers: true` + `local_ptr_upstreams: ["127.0.0.1:<dnsmasq_port>"]` in `AdGuardHome.yaml` so `.lan`, plain Docker hostnames, and `192.168.x.x` PTR queries resolve in ~1–2ms locally without leaking over overseas DoH.
5. **Cache & IPv6 Alignment**:
   - Keep `cache_optimistic: true`, `upstream_mode: parallel`, and `upstream_timeout: 5s`.
   - Set `aaaa_disabled: true` **only** on IPv4-only networks; set `false` when dual-stack IPv6 is enabled.

## 5. Upstream Rule Generator Script Invariants

When maintaining scripts that build `adguard_upstream_dns_file.txt`:
- Separate **mirror fallback** (`break` on first valid download) from multi-source rule lists, and drop dead proxy mirrors returning HTML.
- Register temp files in `trap 'rm -f "$TMP_OUT" $TMP_SOURCES' EXIT` **before** invoking `curl`.
- Ignore `invert: true` entries in sing-box JSON rulesets, deduplicate child subdomains covered by parent suffixes, and sort output deterministically.
- Enforce a `MIN_RULES` sanity floor (e.g., `>= 50000`) before overwriting `$DNS_FILE` so partial network outages never wipe domestic routing.
- Run `/usr/bin/AdGuardHome/AdGuardHome -c /etc/AdGuardHome.yaml --check-config` after swap and automatically roll back from `$BAK_FILE` before restarting if validation fails. Check `crontab -l` for any coexisting YAML mutation scripts (e.g., scheduled blocklists) and preserve their markers.

## 6. Cross-OpenWrt Migration Checklist

Never blind-copy `/etc/AdGuardHome.yaml` or `/etc/config/passwall` to another router without checking 5 environment bindings first:
1. **ISP DNS**: Check `/tmp/resolv.conf.d/resolv.conf.auto` on the target router; replace provincial ISP DNS IPs (e.g., Shaanxi Telecom `61.134.1.4`) with the target's local ISP DNS or `223.5.5.5` / `223.6.6.6`.
2. **`dnsmasq` Port**: Verify `uci get dhcp.@dnsmasq[0].port` matches `127.0.0.1:<port>` in `[/lan/]`, `[//]`, and `local_ptr_upstreams`.
3. **Router Self-Proxy**: Confirm `uci get passwall.@global[0].localhost_proxy` is `'1'` and DoH IPs (`1.1.1.1`, `8.8.8.8`, `9.9.9.9`) are routed to proxy.
4. **IPv6 Stack**: Match `aaaa_disabled` in `AdGuardHome.yaml` to the target router's WAN/LAN IPv6 state.
5. **Node Hash IDs**: If `config nodes` UCI IDs differ on the target router, merge only `config shunt_rules` blocks and `myshunt` bindings rather than overwriting node definitions.

## 7. Mandatory Post-Change Verification

1. **DNS Latency & Routing**: Benchmark uncached -> cached latency (`dig @<router_ip>`) across domestic (~2–5ms -> 1ms), overseas DoH (~1-RTT -> 1ms), `.lan`, plain hostname, and `-x` reverse PTR (~1–2ms).
2. **Real Egress & TLS Handshake**: Test HTTPS status and `remote_ip` via `curl -4 -w "%{http_code} %{remote_ip} %{time_total}s"`; for binary/protobuf endpoints that do not answer `GET /` (e.g., `gspe1-ssl.ls.apple.com`), verify TLS 1.3 handshake via `curl -v` instead of mistaking HTTP read timeout for routing failure. Confirm both domestic (`myip.ipip.net`) and overseas (`ipinfo.io/ip`) egress IPs.
3. **Log Cleanliness**: Verify zero new `[error]` / `i/o timeout` / `context deadline exceeded` entries in `/tmp/AdGuardHome.log` and clean startup in `/tmp/log/passwall.log`.
