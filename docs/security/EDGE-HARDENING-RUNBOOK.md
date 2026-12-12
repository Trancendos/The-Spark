# Edge hardening runbook: Traefik, CrowdSec AppSec, Cloudflare free WAF (SEC-EDGE-001, v0.1.0, DRAFT)

Scope: advice only. This repository contains no Traefik, CrowdSec or Cloudflare configuration, and I have not seen the
owner's Compose files, versions or hostnames. Nothing here has been run against a real deployment.
Placement: this is Cryptex / The Guardian territory (edge defence), not The Spark. It sits in `docs/security/` until
the owner names the home. Research date 2026-12-06, public documentation only (links at the end).

## 1. Checking the two pasted versions of the advice

| Claim | Verdict | Evidence |
|---|---|---|
| Use `ip.src.country` and `ip.src.asnum`, not `ip.geoip.*` | **Right.** `ip.geoip.asnum` still works for existing rules but is deprecated in favour of `ip.src.asnum` (all plans). | Cloudflare fields reference |
| Second version's rules 2 and 4 use `ip.geoip.country` / `ip.geoip.asnum` | **Out of date.** Replace with `ip.src.country` / `ip.src.asnum`. | same |
| "Free plan = 5 custom rules" | **Plausible, not confirmed from Cloudflare's own page.** Only a third-party article and the legacy Firewall Rules table say 5. Check the dashboard limit before relying on it. | search result |
| `appSecUrl`, `appSecKey`, `appSecFailureBlock`, `appSecBodyLimit`, `appSecTimeout` | **Not the names in the documentation I found.** The CrowdSec quickstart and plugin use camelCase `crowdsecAppsecEnabled` and `crowdsecAppsecHost` (value `host:port`, e.g. `crowdsec:7422`). `crowdsecAppsecFailureBlock` and `crowdsecAppsecUnreachableBlock` also exist. I could **not** confirm `BodyLimit`, `Path` or a timeout option. Treat all of the second version's AppSec keys as wrong until checked against the plugin README for your version. | CrowdSec Traefik quickstart; plugin repo |
| "`appSecFailureBlock: true` means any hiccup 403s everything" | **Imprecise.** `FailureBlock` governs what happens when AppSec returns HTTP 500. **Unreachable** AppSec is a separate option, reported to default to blocking (forum post, unconfirmed). Fail-closed on outage is the default risk, so set both deliberately. | plugin docs; community post; GitHub issue 136 |
| `cscli appsec-rules install crowdsecurity/base-config` | **Likely stale.** Current docs install collections `crowdsecurity/appsec-virtual-patching` and `crowdsecurity/appsec-generic-rules`; older (1.6) docs reference `appsec-default`. Match the doc version to your installed CrowdSec. | CrowdSec general setup |
| AppSec listener goes in `config.yaml` | **Probably wrong place.** Docs put it in an acquisition file, `/etc/crowdsec/acquis.d/appsec.yaml` (`source: appsec`, `listen_addr`, `appsec_configs`). Key spelling differs by version (`appsec_config` vs `appsec_configs`). | CrowdSec general setup |
| "Same bouncer key for LAPI and AppSec" | **Unconfirmed.** Don't assume; check your plugin version's docs. | none found |
| "vpatch rules need Console enrolment / paid tier" | **Not confirmed either way.** Docs install virtual patching as an ordinary collection; a vendor blog calls the WAF free and open source; I found no licensing statement. Verify on the Hub listing before telling anyone it is paid or free. | CrowdSec docs; vendor blog |
| "Docker `max-size` doesn't cover `accessLog.filePath`" | **Right.** It covers stdout/stderr only. | Docker behaviour; Traefik docs |
| "Traefik has no built-in access-log rotation" | **Right for access logs** per forum posts; v3 has `log.maxSize`/`maxAge` for the *main* log only (unconfirmed against current docs). | Traefik docs; community |
| `copytruncate` vs SIGUSR1 | **Both valid.** Traefik reopens its log files on `USR1`, the documented route; `copytruncate` avoids the signal at the price of a few lost lines. A forum report says `USR1` reopened the access log but not the process log. | Traefik docs; community |
| Logrotate state file in `/tmp` | **Real flaw** in the first sidecar (state lost on restart). Use a mounted volume path. | reasoning |
| Country-block as the admin control | **Weak.** It does not authenticate anyone and can lock you out. Prefer Cloudflare Access with MFA; keep the country rule as an extra. | first version, agreed |
| Challenge on empty User-Agent and broad ASN lists | **False-positive risk.** Cloud ASNs (AWS 16509/14618, DigitalOcean 14061, etc.) also host your own integrations, monitors and legitimate API clients. Use Managed Challenge, scope to login paths, start in log/challenge mode. | reasoning |

## 2. Order of work (agreed with both versions)

1. **Log growth first** (no outage risk, and disk-full kills everything else).
2. **Edge rules in Cloudflare** (instant, reversible, no origin dependency).
3. **Fix the client IP** before enforcing anything: send one test request and read the IP Traefik and CrowdSec
   actually logged. It must be your real client address, not the cloudflared container or a Cloudflare edge address.
   Restrict Traefik's forwarded-header trust to the tunnel/proxy network and make sure the origin ports are not also
   exposed directly, otherwise CrowdSec will ban the wrong addresses or be bypassed.
4. **AppSec last, detection-first**, because a misconfigured fail-closed middleware turns an AppSec fault into a site outage.

## 3. Log rotation (corrected)

- Mount the **directory**, not the file (a file mount pins the inode and rotation never frees disk).
- Keep access logs JSON; keep only the headers you need (`CF-Connecting-IP`).
- Either `copytruncate` (simple) or `postrotate` with `USR1` to Traefik (no lost lines, needs a way to signal the
  container). Put the logrotate state file on a mounted volume, not `/tmp`.
- Add Docker `max-size`/`max-file` separately for Traefik and cloudflared stdout.
- Test: force a rotation and confirm the active file actually shrinks and CrowdSec still reads new lines.

## 4. Cloudflare free WAF rules (corrected starting set)

Use the dashboard expression editor to validate. Replace deprecated fields. The **Log** action is reported as
Enterprise-only (confirm in your dashboard), so on the free plan there is no passive "log first" mode. Review by
watching Security Events, which on free plans are sampled and may not show every match. Managed Challenge is an
*enforcing* action: non-browser clients (APIs, monitors, webhooks) can be challenged or blocked during review, so
scope each rule to hosts and paths that browsers use, and deploy it out of hours first.

1. Probed paths: block `/.env`, `/.git`, `/wp-login.php`, `/xmlrpc.php`, `/phpmyadmin`, `/vendor/phpunit`,
   `/actuator`, `/cgi-bin/`, `/solr/` on hosts that do not serve them (this one is low-risk to block).
2. Admin hostnames: **Cloudflare Access** application with an identity policy and MFA. Optional extra:
   `(http.host in {...}) and (ip.src.country ne "GB")`. Confirm the Access free allowance in your account (I did not verify it).
3. Login routes: `ip.src.asnum in {...}` plus path match, action **Managed Challenge** only. Do not block. A
   Managed Challenge cannot render inside an AJAX/fetch login request, so scope it to the browser page navigation
   (for example the login page `GET`) rather than the JSON login endpoint, or use a pre-clearance flow.
   **A rule on the page alone does not protect the endpoint:** an attacker can `POST` straight to the JSON login
   endpoint and never load the page. Give that endpoint its own control that works for API calls (a rate-limit rule
   keyed on the path, plus CrowdSec/AppSec on the router, plus pre-clearance if you use a challenge), and test it with
   a direct `POST` from outside.
4. Method allowlist only on hosts whose API does not need PUT/PATCH/DELETE.
5. Spare slot for whatever Security Events shows in the first week. Skip the empty-User-Agent rule by default.

## 5. AppSec, staged

1. Confirm CrowdSec and Traefik-plugin versions (AppSec needs plugin 1.2.0+ and CrowdSec 1.6.0+ per the quickstart).
2. Install the collections for **your** version, create the acquisition file and restart.
3. Set the plugin options by their documented names on one low-risk test router, with AppSec failure and unreachable
   behaviour set explicitly to **fail open** during burn-in. Note that fail-open only covers AppSec *failing* or being
   *unreachable*: a healthy AppSec can still block a request that matches an in-band rule, so a false positive can
   block a legitimate request during burn-in. Look for a version-specific detection-only (non-blocking) rule or
   config in the docs for your version before relying on "detection-only".
   Then send the documented test request **through that router** (a Cloudflare rule that blocks `/.env` can
   intercept it before it reaches AppSec, so test from inside the network or exempt the test host) and confirm the AppSec metrics change.
4. Watch `cscli metrics show appsec` and AppSec logs for 48 hours, whitelist legitimate false positives, then decide
   fail-closed per router. Keep it off internal and large-upload routes until tested.

## 6. Extra protection worth adding (all free)

- Origin reachable **only** through the tunnel: do not publish Traefik's ports at all (remove `ports:` for 80/443 in
  Compose). **First check how `cloudflared` reaches Traefik** (its configured origin address). If it connects through
  a host-published port, removing the mapping breaks the tunnel (requests return 502): either keep a mapping bound to
  127.0.0.1, or put `cloudflared` and Traefik on a shared Docker network and point the tunnel at the service name,
  and only then remove the public mapping. Docker's own packet rules can bypass host firewalls such as UFW, so denying 80/443 in UFW alone may not
  close a Docker-published port. If a port must stay published, bind it to 127.0.0.1 or use Docker-aware filtering
  (the `DOCKER-USER` chain), and **verify from outside the host** that the origin does not answer. Docker's port
  publishing documentation (cited by the reviewer; confirm against your version) says releases before 28.0.0 can leave
  loopback-published ports reachable from hosts on the same layer-2 segment, so on an older Docker either upgrade or
  filter in `DOCKER-USER`, and **also test from another machine on the same local network**, not only from the internet.
- Never mount the Docker socket into Traefik directly; use a read-only socket proxy.
- Traefik `rateLimit` and security-headers middlewares as an origin-side fallback if the Cloudflare rate-limit slot is unavailable.
- CrowdSec's Cloudflare remediation component to push bans to the edge (check its current requirements and API-token scope first).
- Alert on disk usage and on CrowdSec/AppSec health, so a fail-closed event is noticed in minutes.
- Record each component in `config/zero-cost-inventory.json` and `config/dependency-tracker.json` before adoption (not done here).

## 7. "Reverse engineering the others": what is in scope

Compare **public** material only: CrowdSec AppSec and the Traefik plugin source and tests, the OWASP Core Rule Set and
Coraza, ModSecurity-style rules, and Cloudflare's documented Rules Language. Reproduce behaviour in staging with
harmless test requests against systems you own. Do not extract proprietary internals or test bypasses against
anyone else's systems. That comparison is a later research task for Cryptex, not done in this pass.

## Sources

- [CrowdSec WAF quickstart for Traefik](https://docs.crowdsec.net/docs/appsec/quickstart/traefik)
- [CrowdSec AppSec general setup](https://docs.crowdsec.net/docs/appsec/quickstart/general_setup)
- [CrowdSec vpatch and CRS](https://docs.crowdsec.net/docs/appsec/vpatch_and_crs)
- [Traefik bouncer plugin repository](https://github.com/maxlerebourg/crowdsec-bouncer-traefik-plugin) and [issue 136](https://github.com/maxlerebourg/crowdsec-bouncer-traefik-plugin/issues/136)
- [Cloudflare `ip.src.asnum` field](https://developers.cloudflare.com/ruleset-engine/rules-language/fields/reference/ip.src.asnum)
- [Cloudflare WAF custom rules](https://developers.cloudflare.com/waf/custom-rules)
- [Traefik access logs](https://doc.traefik.io/traefik/v3.3/observability/access-logs/) and [community thread on rotation](https://community.traefik.io/t/how-does-log-rotation-work-especially-when-running-traefik-in-container/21349)
