# Where the sign-in token lives, and whether to move it

Decision record, 18 December 2026. It closes the item deferred at the end of `docs/ROADMAP_DESIGN.md` 6.6. No
code was changed for it. Section 7 lists hardening proposals; H1 to H3 were built afterwards.

**Decision in short:** keep the token in `localStorage` behind the strict CSP for the pilot, and first fix the
server-side gaps that make a stolen token worse than it needs to be (H1 to H3 in section 7). Move to an httpOnly
cookie through a Vercel proxy (option b) before Smarty opens beyond the pilot, or sooner if a trigger in section 5
fires. Option (c) is not worth its complexity at this size.

This goes against the OWASP advice not to keep tokens in web storage. Section 4 says why that risk is accepted for
now, and for how long.

**Status, 18 December 2026: H1, H2 and H3 are built.** H1: deleting the account, setting a first password on a
Google-only account and "sign out everywhere" need a sign-in from the last 10 minutes (403 `reauth_required`; the
app asks the person to sign in again and returns them to Me); changing an existing password still needs the
current one. H2: tokens carry a session id (`sid`) and a sign-in time (`auth_time`); `POST /api/auth/logout` ends
the session on the server (`revoked_tokens`), and tokens from before this change are refused, so everyone signed in
once more. H3: tokens last 3 days and the app renews them while in use, never past 7 days after sign-in. Section 1's
lifetime, refresh, revocation and sign-out rows and the three findings in section 2 describe the design before
this.

**Status, 19 December 2026: H4, H5 and H6 are built.** H4: Trusted Types ran in report-only mode first
(`require-trusted-types-for 'script'; trusted-types smarty-sw`). The one sink found was the service-worker
registration; it now goes through a policy named `smarty-sw` that allows only `/sw.js`. After that the live landing
page reported nothing, and neither did any signed-in page in a local check (the production build with the same
headers against a local API, demo account: every tab, the week plan, live workout, goal, label, privacy, the four
Sakhi pages, and sign-out back to the 3D landing page; two deliberate `innerHTML` writes were reported, so the check
could see reports). The same tour on the live site in headless Chromium, once Render was back, also reported only a
deliberate control. Both directives then moved into the enforced `Content-Security-Policy` the same day. Google
sign-in is off on the live site (no client id), so its script has not run under the rule; the runbook says what to
check when it is turned on. H5: a
"Dependency audit" workflow runs `npm audit --omit=dev --audit-level=high` and `pip-audit` on every push, on pull
requests and weekly; react-router went from 7.13.1 to 7.18.8 to clear three high advisories. Dependabot alerts are
a repository setting for the owner to turn on. H6: Sign out on Me and the demo banner's "Create a real account"
first ask about meals, workout sets and activity entries still waiting for this account (Send now, Discard and sign
out, or Cancel). An expired session and "Sign in again" sign out without asking and keep the saves for the next
sign-in; deleting the account clears them.

---

## 1. The current design, from the code

| Part | What the code does | Where |
|---|---|---|
| Token | A JWT signed with HS256 using `JWT_SECRET`. Claims: `sub` (user id), `iat`, `exp`, all required on decode. A deployed server refuses to start with the development secret or a secret shorter than 32 characters. | `backend/app/auth.py`, `backend/app/config.py` |
| Lifetime | `access_token_minutes` defaults to 10,080 minutes (7 days). The runbook lists no override, so production most likely uses the default; the owner should confirm in Render. | `config.py` |
| Refresh | None. No refresh token and no sliding renewal. When the token expires, the next request gets a 401 and the app signs out. | `auth.py`, `frontend/src/lib/api.ts` |
| Where it is issued | Register, login, Google sign-in, demo, password reset. Password change and "Sign out everywhere" return a fresh token for the device that asked. | `backend/app/routers/auth.py`, `routers/me.py` |
| Storage | `localStorage`, key `smarty.token` (`tokenStore`). | `frontend/src/lib/api.ts` |
| How it is sent | `request()` reads the token at send time and adds `Authorization: Bearer <token>`. It never goes in a URL. Crash reports never include it. | `api.ts`, `routers/client_errors.py` |
| 401 handling | If a request that carried a token gets a 401, `onUnauthorized` runs `signOut`: it clears the token, the offline read cache and recent foods. Queued meals stay on the device (`needsSignIn`) until the same person signs in again. | `api.ts`, `frontend/src/lib/auth.tsx`, `lib/outbox.ts` |
| Revocation | `users.sessions_valid_from`. A token issued before it is refused. `revoke_sessions` sets it on password change, password reset, "Sign out everywhere" and when a verified Google sign-in takes over an unverified account. A token older than the account itself is also refused, so a deleted account's token cannot open a new account with the same id. | `auth.py` |
| Sign-out | Client only. It deletes the local copy. The token stays valid on the server until it expires, up to 7 days, unless someone uses "Sign out everywhere". | `auth.tsx` |
| Rate limits | Per client IP, in a database table: register 5/min, login 10/min, Google 10/min, demo 3/min, forgot-password 3 per 5 min, reset 10 per 5 min, password change 5 per 5 min. On Render the IP comes from Cloudflare's `CF-Connecting-IP`. | `routers/auth.py`, `routers/me.py`, `backend/app/ratelimit.py` |
| CORS | Allowed origins come from `CORS_ORIGINS` (`https://smartyfit.vercel.app` in production). `allow_credentials=False`. Allowed headers include `Authorization`. | `backend/app/main.py`, `docs/RUNBOOK.md` |
| Two sites | The page is on `smartyfit.vercel.app` and the API on `smarty-api.onrender.com`. Both `vercel.app` and `onrender.com` are on the Public Suffix List, so these are two different *sites*, not just two origins. A cookie set by the API would be a third-party cookie from the page's point of view. | Public Suffix List |
| CSP | `default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client; style-src 'self' https://accounts.google.com/gsi/style; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' https://smarty-api.onrender.com https://accounts.google.com/gsi/; frame-src https://accounts.google.com/gsi/; manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`. No `'unsafe-inline'` and no `'unsafe-eval'`. The live site served exactly this on 18 December 2026. | `frontend/vercel.json` |
| Other site headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin-allow-popups`. The live site also sent `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`, which comes from Vercel, not from `vercel.json`. | `vercel.json`, live response |
| API headers | `Cache-Control: no-store` on every `/api` response; when deployed, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` and HSTS. | `main.py` |
| Third-party script | Google Identity Services is the only outside script. It is loaded only on the sign-in page, but once loaded it stays for the life of the page and can read `localStorage` like any script. | `frontend/src/components/GoogleButton.tsx` |
| HTML sinks | No `dangerouslySetInnerHTML`, `innerHTML`, `eval` or `new Function` in `frontend/src` (searched 18 December 2026). React escapes everything else it renders. | `frontend/src` |
| Offline | Meals go to an IndexedDB outbox, workout sets to an IndexedDB queue and activity to a `localStorage` queue. Each item stores the user id, never the token. The service worker ignores API calls because they go to another origin. | `lib/outbox.ts`, `lib/setsQueue.ts`, `lib/activityOutbox.ts`, `frontend/public/sw.js` |
| Sakhi vault | The unlocked vault key lives in memory only and is tied to the current token string, so a new sign-in locks it. | `frontend/src/her/cycle/vault.ts` |

---

## 2. Threat model

**What the token is worth.** It gives full access to one account: meals, weights, profile, goal and roadmap, life
stage, plans and settings. It can export all of it (`GET /api/me/export`) and delete the account. It cannot read
Sakhi cycle data, which is encrypted on the device with a passphrase the server never sees.

Three things make a stolen token worse than it needs to be today:

* **It can extend itself.** `POST /api/me/sessions/revoke` needs only the token. It signs out every other device,
  the owner included, and hands the caller a fresh 7-day token. The owner can take the account back by signing in
  and doing the same, if they have a password or Google.
* **It can take over a Google-only account for good.** `PUT /api/me/password` does not ask for a current password
  when the account has none. A thief can set one, then sign in with it after the owner signs them out. The owner
  cannot change that password without knowing it, and password reset by email is off until SMTP is set.
* **It can delete everything.** `DELETE /api/me?confirm=DELETE` needs only the token. Neon keeps about 6 hours of
  restore history (`Privacy.tsx`), so recovery would be a manual restore at best.

| Threat | Today (option a) | What would change it |
|---|---|---|
| **XSS**, including a compromised npm package or a future HTML sink | Script can read the token and send it away. The thief can then use it from anywhere for up to 7 days, or longer through the revoke endpoint. CSP is the main barrier: `script-src` blocks injected inline script and outside scripts, and `connect-src` limits where `fetch`, XHR, WebSocket and `sendBeacon` can send data (MDN). It does not cover every way out; for example, the `connect-src` list does not include top-level navigation. | An httpOnly cookie stops the token itself from being read, so stolen access ends when the page closes. It does **not** stop malicious script from calling the API as the user while the page is open, including reading the full export. RFC 10017 says this cannot be stopped by application-level measures, only by keeping malicious code out. |
| **CSRF** | Not possible in practice. The API trusts only the `Authorization` header, which a cross-site form, link or image cannot set, and it uses no cookies. | Any cookie-based option brings CSRF back and needs real defences (section 3, option b). OWASP: XSS defeats every CSRF defence. |
| **Malicious browser extension** | An extension with access to the site can read page storage. | No option helps much. The Chrome `cookies` API describes cookies with an `httpOnly` field and can set httpOnly cookies, so httpOnly is unlikely to stop an extension that has that permission (an inference from the API reference, which does not say it outright). Out of scope beyond telling users to keep extensions few. |
| **Shared device** (hostel PC, borrowed phone) | The token survives browser restarts until someone signs out. If a person forgets, the next person has full access for up to 7 days. Sign-out clears the token and the read cache, but leaves that person's unsent queued items in IndexedDB. | Cookies behave the same unless they are session-only. Server-side sign-out (H2) helps every option. |
| **Leak through logs, URLs or Referer** | Low. The token is only in a header. The request logger records method and path, not headers. | No change. |
| **Network** | HTTPS on both hosts; HSTS on both. | No change. |

---

## 3. The options

### (a) Keep `localStorage` with the strict CSP (today)

* **Security gain:** none beyond today. It relies on the CSP, React's escaping and dependency hygiene.
* **CSRF:** not applicable.
* **Latency and timeouts:** unchanged. The browser talks to Render directly.
* **Offline queues and service worker:** unchanged. A token on the device also tells the app, when offline, that
  someone is signed in, so it can open from cached reads.
* **Effort:** none, plus whichever hardening in section 7 is chosen.
* **Failure modes:** any successful XSS leaks a long-lived token. A forgotten sign-out on a shared device leaves
  the account open.

### (b) httpOnly SameSite cookie through a Vercel rewrite of `/api/*`

**What changes.** `vercel.json` rewrites `/api/:path*` to `https://smarty-api.onrender.com/api/:path*`. Vercel
applies the first rewrite that matches and checks static files before rewrites, so this rule must sit above the SPA
catch-all. The browser then calls `smartyfit.vercel.app/api/...`, same origin, and the API can set a first-party
cookie: `__Host-` prefix, `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`, no `Domain`. RFC 10017 6.1.3.2
requires `Secure` and `HttpOnly`, and recommends `SameSite=Strict` and a name prefix (its example is `__Host-Http-`);
MDN explains what the `__Host-` prefix guarantees. The cookie can carry the same JWT, so revocation through
`sessions_valid_from` keeps working. A `POST /api/auth/logout` must clear it, because script cannot.

* **Security gain:** the token can no longer be read by page script or by a compromised package. Theft of a
  reusable credential through XSS ends. Acting as the user while the page is open stays possible (section 2).
  `connect-src` could drop `onrender.com`, which narrows where script can send data.
* **CSRF:** needed, in layers, as OWASP and RFC 10017 6.1.3.3 describe:
  1. `SameSite=Strict`. Because `vercel.app` is a public suffix, other `*.vercel.app` projects count as other
     sites, so they cannot ride the cookie.
  2. A custom request header on every state-changing call, for example `X-Smarty: 1`. A cross-site form cannot
     add it, and a cross-site `fetch` with it needs a CORS preflight the API refuses. RFC 10017 says a BFF SHOULD
     require one.
  3. Refuse requests whose `Sec-Fetch-Site` is not `same-origin`, falling back to an exact `Origin` check, since
     OWASP calls the fallback mandatory.
* **Latency and timeouts:** every API call gains a hop: browser to Vercel's edge, then to Render in Singapore. The
  extra time is **not measured**. Vercel allows a proxied request 120 seconds on every plan, Hobby included, then
  returns `ROUTER_EXTERNAL_TARGET_ERROR`. Render's free service takes about a minute to wake. The app already gives
  up at 75 seconds (`REQUEST_TIMEOUT_MS`), so the client times out before Vercel does.
* **Rate limits break unless fixed.** Through the proxy, the Cloudflare in front of Render would most likely
  report Vercel's address in `CF-Connecting-IP` (not verified). Every user would then share one bucket: 10 logins
  a minute for everyone. Vercel sets `X-Forwarded-For` and `X-Real-IP` to the visitor's IP and overwrites values
  the client sends. But anyone can call `onrender.com` directly with forged headers. The fix Vercel documents is a
  secret header added by a `routes` transform, checked at the origin with a timing-safe comparison. The API would
  trust `X-Real-IP` only when the secret matches. That is one more secret, set in Vercel and Render.
* **Usage and coupling:** Hobby includes 1,000,000 CDN requests and 100 GB of Fast Data Transfer a month. Every API
  call becomes a Vercel request. Whether proxied calls also count against Hobby's 10 GB of Fast Origin Transfer is
  not stated on the page that defines it (not verified). A 20-person pilot is far below all of these. But Vercel
  can pause a Hobby project that goes over, and then the API is unreachable too. Today the API does not depend on
  Vercel.
* **CDN caching:** Vercel honours upstream cache headers on external rewrites, by default for projects created on
  or after 6 April 2026. The API sends `no-store` on `/api`, so nothing should be cached. Setting
  `x-vercel-enable-rewrite-caching: 0` on `/api` would make that explicit.
* **Service worker: must change.** API reads become same-origin, so `sw.js` would send `GET /api/*` down its
  stale-while-revalidate branch. Personal data would land in Cache Storage, which sign-out does not clear, and
  stale copies would be served. The worker needs an `/api/` bypass and a new `VERSION`.
* **Offline queues:** they store the user id, not the token, so sending still works while the cookie is valid.
  Three things change:
  1. The app can no longer see whether someone is signed in. It needs a non-secret "signed in as user N" marker in
     `localStorage` to decide whether to call `/api/me` and whether cached reads may be served offline.
  2. Sign-out needs the server to clear the cookie. **Offline, it cannot.** On a shared device the next person
     would still be signed in once the network returns. The app must remember "signed out", send nothing until
     logout succeeds, and the server should revoke that session (H2).
  3. The cache-write guard (`tokenStore.get() === token`) and the vault's tie to the token string need another
     session marker, such as a counter that increases on each sign-in.
* **Effort:** moderate. Backend: set and clear the cookie, read it in `get_current_user` (keep Bearer for jobs,
  tests and a transition), CSRF checks, IP trust with the proxy secret, logout, tests. Frontend: `api.ts`,
  `auth.tsx`, `SessionsCard.tsx`, `vault.ts`, `sw.js`, `vercel.json`, e2e. About 2 to 4 days with tests (an
  estimate, not a measurement).
* **Failure modes:** a rewrite placed below the catch-all (the SPA's HTML comes back as JSON and parsing fails);
  shared rate-limit bucket; service worker caching personal data; offline sign-out leaving a live cookie; Vercel
  pause taking the API down; a missing CSRF check on one route; preview deployments on other `vercel.app` hosts
  needing their own allowed origin.

### (c) In-memory access token with an httpOnly refresh cookie

**What changes.** A short access token, for example 15 minutes, lives only in a JavaScript variable. A random
refresh token, stored hashed in a new table with a family id, sits in a `__Host-` httpOnly `SameSite=Strict`
cookie. It is rotated on each use, and reuse of an old one revokes the family. RFC 10017 6.3.2.3 asks for rotation
or sender-constrained refresh tokens, plus a maximum lifetime. Only `/api/auth/refresh` and `/api/auth/logout` need
the cookie, so only `/api/auth/*` must go through the proxy. Other calls could stay direct to Render with a Bearer
header, so they keep today's latency and need no CSRF defence.

* **Security gain:** the long-lived credential cannot be read. The access token can be read, but expires quickly.
  Malicious script can still call refresh while the page is open; RFC 10017 section 8 notes an attacker can always
  request tokens the way the legitimate code does. Against a live attacker this is about as strong as (b), and
  slightly weaker, because a 15-minute token can leave the page.
* **CSRF:** only on the refresh and logout endpoints. The same layers as (b) apply there.
* **Latency and timeouts:** each page load must refresh before its first API call. On a sleeping Render that is
  the same wait as today's `/api/me`. Normal calls avoid the proxy.
* **Offline queues and service worker:** after a reload offline there is no access token and refresh fails, so the
  app needs the same "signed in" marker as (b). Queued writes wait until a refresh succeeds. The service worker
  needs the `/api/` bypass only for `/api/auth/*`.
* **Effort:** the highest. A migration for refresh tokens, rotation and reuse detection, one refresh at a time
  across tabs (two tabs refreshing together would trip reuse detection and sign the user out), a retry after 401 in
  `request()`, the vault tie, the rate-limit fix for auth routes, and tests. About 1 to 2 weeks (an estimate).
* **Failure modes:** false sign-outs from tab races; a refresh table that grows without cleanup; clock and expiry
  edge cases; more code on the sign-in path, which is the path the pilot can least afford to break.

### Side by side

| | (a) localStorage + CSP | (b) cookie via proxy | (c) memory + refresh cookie |
|---|---|---|---|
| XSS can steal a reusable token | Yes, up to 7 days | No | Access token only (minutes) |
| XSS can act as the user while the page is open | Yes | Yes | Yes |
| CSRF defence needed | No | Yes, on every write | Only on refresh and logout |
| Extra hop on API calls | No | Every call (not measured) | Auth calls only |
| Rate-limit IP fix needed | No | Yes | Yes, for auth routes |
| Service worker change | No | Yes | Yes, small |
| Offline sign-out still safe | Yes | No, needs extra logic | No, needs extra logic |
| API depends on Vercel staying up | No | Yes | For sign-in only |
| Effort | None | About 2 to 4 days | About 1 to 2 weeks |

---

## 4. Recommendation

**Keep (a) through the pilot. Before enrolling anyone, do H1 to H3. Plan (b) as the target before Smarty opens to
more people than the pilot. Do not build (c).**

Reasons:

1. **The gain from moving is real but bounded.** An httpOnly cookie stops theft of a reusable token. It does not
   stop malicious script from reading the account through the open page. The control that stops both is keeping
   script out, and that part is already strong: a CSP with no inline or eval allowances, one outside script, React
   escaping and no HTML sinks in the code.
2. **The cheapest, largest risk reduction is on the server, not in storage.** Today a stolen token can renew
   itself, take over a Google-only account for good and delete the account. H1 to H3 close or shrink those,
   whatever storage is used, in a few hours of work.
3. **(b) adds new failure modes exactly where the pilot needs reliability:** shared rate limits, a service worker
   that could cache personal data, offline sign-out that leaves a live cookie, the API depending on a Hobby project
   that can be paused, and an extra hop in front of a free server that already takes a minute to wake. Each is
   fixable, but adding them in the weeks before real users arrive is the wrong order.
4. **(c) is the most work for the least extra protection at this size.** Its one advantage over (b), keeping normal
   calls off the proxy, only matters if the proxy turns out to be slow.

**Accepted risk, with an end date.** OWASP's Session Management cheat sheet says not to keep tokens in
`localStorage`. For 10 to 20 consenting adults over 3 to 4 weeks, with H1 to H3 done and the CSP unchanged, the
owner accepts this risk until the pilot ends. The study protocol's data-handling section should say where the token
is kept.

---

## 5. What would change the recommendation

Move to (b) at once if any of these happens:

* Any XSS bug is found, or the CSP has to be relaxed (`'unsafe-inline'`, `'unsafe-eval'`, or a new outside script
  such as analytics or a chat widget).
* Smarty opens to the public beyond the pilot, or starts storing more sensitive data on the server.
* A preview-deployment test shows the proxy adds little time (say under 100 ms at p95) and the rate-limit and
  service-worker fixes are ready. Then (b) is cheap and should simply be done.

Other changes:

* **A custom domain** with the site and API as subdomains of one registered domain would make an API cookie
  same-site without any proxy, which removes most of (b)'s costs. It needs a paid domain, so it is out under the
  current no-paid-services rule.
* **If the proxy proves slow but an httpOnly credential is still wanted,** (c) with only `/api/auth/*` proxied
  becomes the better choice.
* **If Vercel changes** the Hobby proxy timeout, usage allowances or rewrite caching, re-check section 3.

---

## 6. Checklist if (b) is built later

Test each on a preview deployment before merging:

1. The rewrite sits above the SPA catch-all, and `GET /api/me` returns JSON, not `index.html`.
2. `Set-Cookie` from Render reaches the browser through the rewrite, and the cookie comes back on the next call.
3. `Origin` and `Sec-Fetch-Site` reach the API unchanged.
4. A cold Render start through the proxy: what the browser receives while Render wakes, and how long it takes.
5. Rate limits key on the visitor, not on Vercel, and a direct call to `onrender.com` with a forged `X-Real-IP` is
   not trusted.
6. `sw.js` never stores `/api/` responses; the `VERSION` is bumped.
7. Sign-out offline, then online: the next request is refused.
8. Added latency, p50 and p95, measured with the Phase 5 load test, recorded in the runbook.
9. CSRF: a cross-site form post and a cross-site `fetch` are both refused on a write endpoint.

---

## 7. Hardening proposals

Small changes that help whichever option is used. H1 to H3 were built on 18 December 2026 and H4 to H6 on 19
December (see the status notes at the top). H4 is enforced.

| # | Proposal | Why | Cost |
|---|---|---|---|
| H1 | Ask for a recent sign-in before the first password is set on a Google-only account, and before account deletion. For example: a fresh Google credential, the current password, or a token issued in the last 10 minutes. | Closes permanent takeover of Google-only accounts and one-click deletion with a stolen token. | Small backend change, a re-auth prompt in Me, tests |
| H2 | Server-side sign-out: give each token a session id (`jti`) and keep revoked ids until they expire. "Sign out" then ends that token on the server. | Today sign-out only deletes the local copy. Matters most on shared devices. OWASP says logout must invalidate the session on the server; its JWT cheat sheet suggests a deny list. | One small table, a check in `get_current_user`, cleanup in the weekly job |
| H3 | Shorten the token lifetime from 7 days, for example to 3. | Shrinks the window for a stolen or forgotten token. Queued meals are kept when a token expires, so nothing is lost; people offline longer than that must sign in again. | One setting |
| H4 | Add `require-trusted-types-for 'script'` to the CSP, first in report-only mode, and enforce it if React, recharts, three and Google sign-in do not trip it. | Makes a future HTML sink fail loudly instead of becoming XSS (MDN). | Header change and a manual test |
| H5 | Run `npm audit --omit=dev` and `pip-audit` in CI, and turn on Dependabot alerts (free on GitHub). | With no HTML sinks in the code, a compromised package is the likeliest way script gets in. | CI change |
| H6 | At sign-out, if the device still holds unsent items, say so and offer to discard them. | Shared devices keep the last person's queued meals. | Small frontend change |

Not proposed: adding `aud` and `iss` claims. There is one issuer and one API, so they add little.

---

## 8. Sources (all opened on 18 December 2026)

* OWASP HTML5 Security Cheat Sheet, Local Storage:
  https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html
* OWASP Session Management Cheat Sheet (web storage, cookie attributes, server-side logout, timeouts):
  https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
* OWASP Cross-Site Request Forgery Prevention Cheat Sheet (custom headers, Fetch Metadata, Origin, SameSite, XSS
  defeats CSRF defences): https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
* OWASP Cross Site Scripting Prevention Cheat Sheet (framework escaping, CSP as a second layer):
  https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html
* OWASP JSON Web Token Cheat Sheet (session invalidation, deny lists):
  https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_Cheat_Sheet.html
* IETF, OAuth 2.0 for Browser-Based Applications. Datatracker lists it as RFC 10017, Best Current Practice, August
  2026: https://datatracker.ietf.org/doc/draft-ietf-oauth-browser-based-apps/ . Quotes and section numbers here
  come from draft -27 (https://datatracker.ietf.org/doc/html/draft-ietf-oauth-browser-based-apps); the RFC's
  numbering may differ slightly. Smarty is not an OAuth client, but its analysis of browser token storage applies.
* MDN, Using HTTP cookies (HttpOnly, SameSite, `__Host-`): https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Cookies
* MDN, Third-party cookies: https://developer.mozilla.org/en-US/docs/Web/Privacy/Guides/Third-party_cookies
* MDN, Content Security Policy guide: https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP
* MDN, CSP `connect-src`: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/connect-src
* Public Suffix List (contains `vercel.app` and `onrender.com`): https://publicsuffix.org/list/public_suffix_list.dat
* Vercel, Rewrites (external origins, first match wins, visitor headers, origin secret, rewrite caching):
  https://vercel.com/docs/rewrites
* Vercel, Limits (proxied request timeout 120 s on all plans): https://vercel.com/docs/limits
* Vercel, Fair use guidelines (Hobby allowances; Hobby projects can be paused): https://vercel.com/docs/limits/fair-use-guidelines
* Vercel, CDN pricing and usage (what Fast Origin Transfer and CDN Requests count):
  https://vercel.com/docs/manage-cdn-usage
* Vercel, Request headers (`X-Forwarded-For` overwritten, `X-Real-IP`): https://vercel.com/docs/headers/request-headers
* Vercel, vercel.json reference (filesystem before rewrites; `routes` with `transforms` alongside `rewrites`):
  https://vercel.com/docs/project-configuration/vercel-json
* Render, Free instances (15-minute spin-down, about one minute to wake): https://render.com/docs/free
* Chrome extensions, `chrome.cookies` API (`httpOnly` field): https://developer.chrome.com/docs/extensions/reference/api/cookies

## 9. Not verified

* Whether proxied calls count against Hobby's Fast Origin Transfer.
* Whether Vercel passes `Cookie` and `Set-Cookie` through an external rewrite unchanged. The rewrites page does not
  say. Expected, but test it (checklist item 2).
* Which address Render's Cloudflare reports in `CF-Connecting-IP` for proxied calls.
* What a proxied request receives while Render wakes up. Render's page only says browsers see a loading page.
* How much time the extra hop adds.
* The production value of `ACCESS_TOKEN_MINUTES`. Not read, but live tokens last 72 hours (checked 18 December),
  so it is unset or 4320.
* Whether Google's sign-in script works under the enforced Trusted Types rule (H4). It is off on the live site, so
  it never loaded during the checks; the runbook's Google sign-in steps say what to check when it is turned on.
* Whether a browser extension with the `cookies` permission can read httpOnly cookies (inferred, section 2).
