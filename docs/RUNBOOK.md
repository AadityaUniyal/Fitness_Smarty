# Smarty runbook

How to run, fix and recover the live app. Written 17 December 2026. Values of secrets never go in this file,
in the repository, or in chat: only their names.

## What runs where

| Part | Host | Deploys from | Health check |
|---|---|---|---|
| Frontend (React) | Vercel (the project serving smartyfit.vercel.app) | `main`, automatically | https://smartyfit.vercel.app |
| Backend (FastAPI) | Render, service `smarty-api` | `main`, automatically | https://smarty-api.onrender.com/health shows the deployed commit |
| Database (Postgres 17) | Neon, project `smarty`, Singapore | migrations run when the backend starts | the backend's `/health` answers only if it can start |

All three are on free plans. Render's free server sleeps after about 15 minutes without traffic; the app shows
"Waking up the server" while it starts.

### Backend environment variables (Render)

| Name | What it is | Required |
|---|---|---|
| `DATABASE_URL` | Neon connection string | yes |
| `JWT_SECRET` | random string, 32+ characters, signs sign-in tokens | yes |
| `ACCESS_TOKEN_MINUTES` | how long one sign-in token works, default 4320 (3 days); the app renews it while in use | no; leave unset (a value here overrides the default) |
| `SESSION_MAX_MINUTES` | the longest a session can be renewed after signing in, default 10080 (7 days) | no; leave unset |
| `ENVIRONMENT` | `production` | yes |
| `CORS_ORIGINS` | `https://smartyfit.vercel.app` (comma-separated if more) | yes |
| `GROQ` (or `GROQ_API_KEY`) | Groq key for "Ask AI" | no; the button hides without it |
| `GEMINI` (or `GEMINI_API_KEY`) | Gemini key for meal photos, and for "Ask AI" when Groq fails | no; "Snap your plate" hides without it |
| `GEMINI_MODEL` | Gemini model id, default `gemini-3.1-flash-lite` | no; change it if Google retires that model |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | email for password reset | no; "Forgot your password?" hides without them |
| `APP_URL` | the site, for links in emails | no; defaults to the first non-local `CORS_ORIGINS` entry |
| `GOOGLE_CLIENT_ID` | OAuth client id for "Sign in with Google" (public, not a secret) | no; the Google button hides without it |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | key pair for push reminders; the private key is a secret | no; the Reminders card hides without them |
| `VAPID_SUBJECT` | contact for push services, `mailto:you@example.com` or the site URL | no; defaults to the site URL |
| `JOB_TOKEN` | random string, 32+ characters; the same value as the GitHub secret `JOB_TOKEN` | no; `/api/jobs/*` answers 404 without it, and targets are still worked out on each user's first visit of the week |

## Rotate a secret

Do this now for any secret that was ever pasted into a chat, a screenshot, an issue or a commit, and from
then on whenever someone who had it shouldn't any more.

1. **`JWT_SECRET`.** Generate one on your own machine:

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   Paste it into Render > `smarty-api` > Environment > `JWT_SECRET`, and save. Render redeploys. Everyone is
   signed out once, which is expected.
2. **Neon database password.** Neon console > project `smarty` > Roles > reset the password of the app's role.
   Copy the new connection string into Render's `DATABASE_URL` (and `BACKUP_DATABASE_URL` in GitHub, if set).
   The backend is down from the reset until Render finishes redeploying, about two minutes.
3. **Groq and Gemini keys.** In each provider's console, create a new key, put it in Render (`GROQ`,
   `GEMINI`), save, then delete the old key in the provider's console.
4. **SMTP password.** Create a new one at the email provider, update `SMTP_PASSWORD`, then revoke the old one.
5. Check https://smarty-api.onrender.com/health shows the new commit or restart time, and sign in on the site.

## Turn on password reset

1. Choose an email provider with a free tier that allows SMTP, and check its current limits and terms yourself.
   A Gmail account with an "app password" also works for small numbers of emails, but sends from that address.
2. Verify the sender address the provider asks you to verify.
3. In Render, set `SMTP_HOST`, `SMTP_PORT` (usually 587), `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM` (for
   example `Smarty <you@example.com>`). Save; Render redeploys.
4. Open https://smartyfit.vercel.app/login. "Forgot your password?" now appears. Try it on your own account.
5. If no email arrives, search Render's logs for `Sending email failed`.

## Turn on Google sign-in

Free; Google asks for no billing for this.

1. Google Cloud Console > create a project (or use one) > APIs & Services > OAuth consent screen: choose
   External, fill in the app name and your email, and add only the `email`, `profile` and `openid` scopes.
2. Credentials > Create credentials > OAuth client ID > Web application. Authorized JavaScript origins:
   `https://smartyfit.vercel.app` and `http://localhost:5173`. No redirect URI is needed (popup flow).
3. Copy the client id (it ends in `.apps.googleusercontent.com`). It is public, but still type it into Render
   yourself: Render > `smarty-api` > Environment > `GOOGLE_CLIENT_ID`. Save; Render redeploys. Vercel needs
   nothing: the site reads the id from `/api/auth/features`.
4. Open https://smartyfit.vercel.app/login. "Sign in with Google" appears above the email form.
5. Trusted Types is enforced and Google's script has not been checked under it. Open the login page in Chrome with
   DevTools > Console open and sign in with Google. If the console shows "Refused to create a TrustedTypePolicy
   named '…'", add that name after `smarty-sw` in the CSP in `frontend/vercel.json` and push; for any other Trusted
   Types error, go back to reporting only (see "Trusted Types and dependency audit") and fix it from there.

If an account already exists for that email and its address was never proven (no Google sign-in, no reset
link used), the first Google sign-in removes its password and signs out every device. This stops someone who
registered another person's address first. The owner can set a password again under Me.

## Scheduled jobs

`.github/workflows/jobs.yml` calls the API on a timer: `weekly-replan` at 00:30 IST every Monday, `reminders` at
08:00, 13:00 and 19:30 IST, and `cleanup` (expired demo accounts, idle rate-limit rows, expired revoked sessions) every night. Each run is recorded once per period in
`job_runs`, so a retry or a second run does nothing.

1. Generate a token on your own machine:

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

2. Put the same value in Render (`JOB_TOKEN`) and in GitHub > repository > Settings > Secrets and variables >
   Actions > `JOB_TOKEN`.
3. GitHub > Actions > Scheduled jobs > Run workflow, to try it now. Without the secret the workflow skips.

GitHub turns off scheduled workflows after 60 days without commits. The app stays correct without them,
since each user's target is worked out on their first visit of the week; only the Monday run goes missing.

### Read the sign-up funnel

`GET /api/jobs/funnel` needs the same `JOB_TOKEN` (`backend/app/events.py`). Type the token without echoing it:

```powershell
$token = Read-Host 'JOB_TOKEN' -MaskInput; curl.exe -s -H "X-Job-Token: $token" "https://smarty-api.onrender.com/api/jobs/funnel?weeks=8"
```

Rows are signup weeks (Monday, IST; demo accounts left out) with `signed_up`, `setup_finished` (first complete
profile) and `first_log`. `week1_return` and `week4_return` are use on days 7–13 and 28–34 after signup:
`not_yet_due` (count null) until someone in that week reaches the window, `open` while it can still grow (divide
by `reached`), `final` after. `?today=YYYY-MM-DD` shows the funnel as it stood that day. Events start with
migration 0025 (18 December 2026); earlier signups have none.

## Turn on push reminders

Free: browsers' push services charge nothing.

1. On your own machine, generate a key pair (Node.js needed; nothing is uploaded):

   ```powershell
   npx web-push generate-vapid-keys
   ```

2. In Render, set `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` to the two values. Never paste the private key into
   a chat, an issue or a commit. Save; Render redeploys.
3. Reminders are sent by the scheduled jobs (`reminders` at 08:00, 13:00 and 19:30 IST), so `JOB_TOKEN` must be
   set too (see Scheduled jobs).
4. On the site, Me > Reminders > Turn on reminders, then Send a test. On iPhone this works only after adding
   Smarty to the home screen.

Changing the key pair invalidates every existing subscription: people turn reminders on again.

## Sessions

- Signing out ends the session on the server (its id goes into `revoked_tokens`). Offline, the device forgets the
  token at once and the server stops accepting it when it expires, within 3 days.
- Deleting the account, setting a first password on a Google-only account and "Sign out everywhere else" need a
  sign-in from the last 10 minutes; the app asks the person to sign in again and brings them back to Me.
- Tokens last 3 days and are renewed while the app is used, up to 7 days after signing in.
- Signing out with saves still waiting for that account asks first: Send now (online), Discard and sign out (this
  account's saves only), or Cancel. An expired session or "Sign in again" keeps them for the next sign-in.
- To sign one person out everywhere, in Neon's SQL editor: `UPDATE users SET sessions_valid_from = now() WHERE
  email = '...';`. To sign everyone out, rotate `JWT_SECRET`.

## Offline saves and two devices

What happens when someone logs without a connection, or uses Smarty on two phones:

| Write | Kept on the device in | Rule when it reaches the server |
|---|---|---|
| Add a meal | IndexedDB `smarty` / `outbox` | Never conflicts. Each meal has a client id; the server stores a (user, client id) pair once, so a retry cannot log it twice. |
| Save an exercise's sets (live workout) | IndexedDB `smarty-sets` / `sets`, one per person, day and exercise | The save carries the workout's own day and when it was recorded. The newest recorded save wins, whatever order saves arrive in; an older one gets 409 with the stored sets and is dropped from the queue. Clearing an exercise counts as a save. |
| Log a day's activity (steps, sleep, water) or a cardio session | localStorage `smarty_activity_outbox_v1`, per person; only the newest unsent save of a day is kept | A day's save fills in the fields it carries and leaves blank ones as they were; the last to arrive wins, as no time is sent. A cardio session has a client id and is stored once. |
| Change an entry's amount | not queued (needs a connection) | Carries when it was made; an edit older than the entry's last change gets 409 with the stored entry. |
| Delete an entry | not queued | A delete wins: a later edit of a deleted entry gets 404. |

Times come from device clocks, which can be wrong. A time in the future counts as the server's now, so a phone
set ahead cannot lock out later edits; a phone set far behind can lose to an older edit from a phone with the right
time. Writes without a time count as made when they arrive. Code: `backend/app/versions.py`,
`frontend/src/lib/outbox.ts`, `frontend/src/lib/setsQueue.ts`, `frontend/src/lib/activityOutbox.ts`. Meals and
sets are sent when Smarty opens signed in, when the browser comes back online, and on a timer. Activity is sent only
when the browser comes back online with Today open, or by Send now at sign-out. Deleting the account clears all
three queues.

## Read the logs

Render > `smarty-api` > Logs. Each request that crashed, returned a 5xx or took over 3 seconds gets one key=value
line, for example `WARNING smarty event=slow rid=3f9a1c2b4d5e method=GET path=/api/coach status=200
duration_ms=3412` (`backend/app/logs.py`). The fields:

- `event`: `crash` (traceback on the next lines), `error` (a 5xx the app returned) or `slow`.
- `rid`: the "Reference: …" the user saw, also in the `X-Request-ID` header.
- `method` and `path` (never the query string), `status`, `duration_ms`, and `demo=1/0` when known.

Lines never hold emails, user ids, tokens, IP addresses or bodies. Useful searches:

- `rid=<reference>`: one user's report.
- `event=crash`: server crashes. `event=error`: 5xx without a crash. `event=slow path=/api/coach`: slow requests
  on one endpoint.
- `client error`: a crash in someone's browser (message, short stack, page path; never personal data).
- `Sending email failed`: password-reset email problems.

## Uptime check

`.github/workflows/uptime.yml` runs every 3 hours (minute 17) and from Actions > Uptime check > Run workflow. It
checks that `/health` says ok with foods loaded, waiting up to about 90 s for a sleeping server, and that
https://smartyfit.vercel.app/ returns 200.

- A red run means one of them was down: open it to see which, then follow "When something breaks". If only the API
  step failed and the site opens, the wake took over 90 s; check Render's events.
- Emails go to whoever last changed the schedule, and only if GitHub > Settings > Notifications > System > Actions
  is set to email ("Only notify for failed workflows" is enough). Check this once.
- Cost, worst case (every check finds Render asleep): about 65 Render instance hours a month (9% of 750) and about
  20 Neon compute hours (a cold start runs migrations and cleanup).
- To switch it off: Actions > Uptime check > … > Disable workflow. GitHub also turns it off after 60 days without
  commits.

## Load test

`backend/eval/load_test.py` signs in once as a demo account and sends a capped read-mostly mix (at most 10 at once,
about 2 minutes) to a target, writing `backend/eval/results/load_<label>.md`. Run it only on a quiet machine, and
wait a minute between runs (demo sign-in is limited to 3 a minute):

```powershell
cd backend; .venv\Scripts\python -m eval.load_test --target https://smarty-api.onrender.com --label live-<date> --client-note "<machine and connection>"
```

## Trusted Types and dependency audit

**Trusted Types, enforced since 19 December 2026.** The site's `Content-Security-Policy` in `frontend/vercel.json`
ends with `require-trusted-types-for 'script'; trusted-types smarty-sw`. In browsers that support Trusted Types
(Chrome, Edge), a plain string written into an HTML or script-URL sink is refused with an error, and so is a policy
with any other name. The app has one such sink, the service-worker registration, which goes through the `smarty-sw`
policy in `frontend/src/lib/trustedTypes.ts` and allows only `/sw.js`. Firefox and Safari ignore the directives.

- What breaks it: a new HTML sink (`dangerouslySetInnerHTML`, `innerHTML`), or a library that writes HTML or makes
  its own policy. It shows as a console error containing "This document requires 'Trusted…' assignment" or
  "Refused to create a TrustedTypePolicy", and that write does nothing. Check the console on the changed page before merging.
- Before turning on Google sign-in: its script was never loaded under this rule (it is off). See step 5 of "Turn on
  Google sign-in".
- To go back to reporting only (something broke and needs a quick fix): in `frontend/vercel.json`, remove the two
  directives from `Content-Security-Policy` and add a `Content-Security-Policy-Report-Only` header with the value
  `require-trusted-types-for 'script'; trusted-types smarty-sw`. Push; Vercel redeploys in about a minute.

**Dependency audit.** `.github/workflows/audit.yml` runs on every push to main, on pull requests, on Mondays at
08:53 IST and from Actions > Dependency audit > Run workflow. It fails on a high or critical advisory in the
frontend's production packages (`npm audit --omit=dev`) or on any advisory in `backend/requirements.txt`
(`pip-audit`).

- When it fails: run the same command locally, update the package (`npm audit fix`, or raise the lower bound in
  requirements.txt), run the tests and push.
- Test-only packages are not audited in CI. Today vitest 1.6 brings in an old esbuild and tinypool with advisories;
  clearing them needs a vitest major upgrade.
- Dependabot alerts: GitHub > Settings > Code security > Dependabot alerts > Enable, once, by the owner. Alerts
  only: Dependabot pull requests stay off so every commit keeps one author.

## Backups and restore

Neon's free plan keeps 6 hours of history (checked 17 December 2026: `history_retention_seconds` = 21600).

**A mistake noticed within 6 hours.** Neon console > Branches > create a branch from a point in time before
the mistake. Check it by pointing a local backend at its connection string (`DATABASE_URL` in `backend/.env`).
If it's right, use Neon's restore on the main branch to that time, then delete the extra branch. Restoring
the main branch undoes everything written after that time, so note what will be lost first.

**Anything older: the weekly encrypted dump** (`.github/workflows/backup.yml`).

1. Turn it on once: in GitHub > Settings > Secrets and variables > Actions, add `BACKUP_DATABASE_URL` (a
   Neon connection string, ideally for a read-only role) and `BACKUP_PASSPHRASE` (long and random; keep a copy
   in your password manager, since without it the backups can't be opened). Then run "Database backup" once
   from the Actions tab and check it uploaded a file.
2. To restore: download the artifact from the run, then on your machine:

   ```powershell
   gpg --decrypt smarty-2026-12-20.sql.gz.gpg > smarty.sql.gz
   ```

   Unzip it, create a new Neon branch (or database), and load it with
   `psql "<connection string of the new branch>" -f smarty.sql`. Check the data with a local backend first,
   then point Render's `DATABASE_URL` at it.
3. A dump holds every user's personal data. Delete local copies when you're done, and never commit one.

**Practice a restore** once a term: restore last week's dump to a new branch, sign in through a local backend,
check your own meals are there, then delete the branch. A backup that has never been restored isn't known to
work.

## When something breaks

1. Is it everyone? Open `/health`. If it doesn't answer within a minute, check Render's events and logs.
2. Is the deployed commit the one you expect? `/health` shows it; Vercel's dashboard shows the frontend's.
3. Did a deploy cause it? Roll back by reverting the commit on `main` and pushing; both hosts redeploy.
4. Was data damaged? Stop and restore (above) before more is written on top.
5. Afterwards, write down what happened, why, and what stops it happening again.
