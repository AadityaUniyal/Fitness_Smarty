# Moving the API from Render to AWS Lambda

Status: **plan**. Nothing runs on AWS yet. Written 16 December 2026.

The website stays on Vercel and the database stays on Neon. Only the FastAPI server moves.

## Why move

Render's free instance goes to sleep when nobody uses it, so the first visitor after a quiet spell waits for
it to start. A Lambda function also starts cold after idle time, but it only has to load Python and the app:
on the development laptop that took about 3.5 s, almost all of it importing FastAPI, SQLAlchemy and Alembic,
plus about 0.1 s for the migration check and the food catalog. The Lambda figure has to be measured, not
assumed (see "Decide with numbers").

Measured today from the development laptop in India, a warm Render `/health` request takes a median of
485 ms including a new TLS connection (12 requests, 325 ms after connecting).

## Target setup

| Part | Choice | Why |
|---|---|---|
| Compute | One Lambda function, container image, x86_64 | The image builds on this laptop and in CI without emulation |
| HTTP | Function URL, auth `NONE` | No API Gateway to pay for or configure; FastAPI already handles CORS |
| Adapter | AWS Lambda Web Adapter 1.1.0 | Runs the same uvicorn app as Render, no handler rewrite |
| Region | ap-southeast-1 (Singapore) | Same region as Neon, as Render is today |
| Memory, timeout | 1024 MB, 30 s | CPU scales with memory; planning a day takes up to about 0.5 s of CPU |
| Logs | CloudWatch Logs, 14-day retention | The default keeps logs forever |
| Secrets | `DATABASE_URL`, `JWT_SECRET` typed in by the account owner | Never pasted into a chat or committed |

The adapter goes into the image with the line its documentation gives:

```dockerfile
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0 /lambda-adapter /opt/extensions/lambda-adapter
```

It sends a readiness check to `/` by default. This app sets `AWS_LWA_READINESS_CHECK_PATH=/health`.

Lambda Web Functions, the newer HTTP-native form of Lambda, does not fit yet: at launch it runs Node.js only and
is not offered in Singapore.

### What changes in the app

1. **Client IP for rate limits.** On Render this is done (67ee30f): the app reads `CF-Connecting-IP`, which
   Cloudflare refuses to accept from clients. Before that fix the leftmost `X-Forwarded-For` entry was used,
   which the client writes, so changing it on every request skipped the sign-in limit. That was reproduced
   against production and the fix was checked there (15 parallel sign-ins with 15 different forged headers:
   10 allowed, 5 refused). On Lambda the app currently reads the **last** `X-Forwarded-For` entry. That is
   unverified: the AWS page that describes Lambda appending the caller's address is about Web Functions, and
   the function URL page only documents `requestContext.http.sourceIp` (the TCP peer). Before cutover, a
   temporary endpoint that echoes the caller's own headers, the same check used on Render, settles which
   value a client can't forge. If it's neither, the app reads `sourceIp` from the request context that the
   adapter forwards.
2. **Rate limits shared between instances.** Each Lambda instance has its own memory, so in-memory buckets
   would let N instances allow N times the attempts, and a recycled instance forgets its buckets. The buckets
   move to a small Postgres table (one extra query on sign-in, sign-up, demo and password change only).
3. **Migrations that can't race.** Several cold starts at once would all run Alembic. Migrations take a
   Postgres advisory lock, so one runs and the others wait and then find nothing to do.
4. **Fewer database connections.** One Lambda instance serves one request at a time, so its pool shrinks to
   one or two connections. Neon's limit then caps concurrency only if hundreds of instances run at once.
5. **Telemetry is per instance.** `/metrics` shows the instance that answered. That is acceptable for now
   and is noted in the README.

## Credentials and cost controls (account owner)

The AWS CLI on the development laptop uses the **root** account's access keys. Nothing here will use them.
Before anything is created:

1. Turn on MFA for the root user and delete the root access keys (IAM console, "Security credentials").
2. Make an everyday admin identity for yourself (IAM Identity Center or an IAM user with MFA) and sign in
   with `aws login` or `aws configure sso`.
3. Create an **AWS Budget** with a small monthly amount and e-mail alerts on actual and forecast spend.
4. Check the Lambda concurrency quota: `aws lambda get-account-settings --region ap-southeast-1`. New accounts
   get a reduced quota (AWS doesn't publish the number), and Lambda always keeps 100 units unreserved. A
   reserved-concurrency cap on this function (for example 5) is possible only if the quota is at least 105.
   Without it, the budget alarm is the cost control.

Deploys from GitHub use **OIDC**, not stored keys: a role that GitHub Actions on `main` of this repository can
assume, allowed only to push to the one ECR repository and to update the one function.

### What it may cost

AWS's Lambda pricing page states a free tier of 1 million requests and 400,000 GB-seconds per month. It does
not say whether accounts opened after 15 July 2025 (the new credit-based free plan) still get it, so assume
paying. At the page's US East example rates ($0.20 per million requests, $0.0000166667 per GB-second;
Singapore rates were not on the page), 50,000 requests a month at 200 ms and 1 GB would be about
50,000 × 0.2 s × 1 GB = 10,000 GB-s, about $0.17, plus $0.01 for requests. Also: ECR image storage (an image of
a few hundred MB) and CloudWatch Logs. These are estimates to check against the budget alarm, not quotes.

## Steps

Each step can be undone, and Render keeps serving until the last one.

| # | Step | Who | Done when |
|---|---|---|---|
| 0 | Dockerfile, advisory-locked migrations, small pool, shared rate limits, all tested locally | Claude | The image runs locally with `docker run` and the test suite passes |
| 1 | Credentials and cost controls above | Account owner | Root keys deleted, budget alert on, quota known |
| 2 | One CloudFormation stack in the repo (`infra/aws/`): ECR repository, execution role, function, function URL, log group, GitHub OIDC deploy role | Claude writes it, account owner deploys it or approves a scoped deploy | Stack created, image pushed, `/health` answers on the function URL |
| 3 | Account owner enters `DATABASE_URL` (Neon) and `JWT_SECRET` in the Lambda console | Account owner | Sign-in works on the function URL |
| 4 | Test on the function URL: API smoke tests, the forged-header rate-limit test, and cold and warm timing | Claude | Numbers recorded below |
| 5 | Cutover: add the function URL to the CSP `connect-src` in `frontend/vercel.json`, point `VITE_API_URL` at it, keep `CORS_ORIGINS` | Claude, with go-ahead | The live site works on Lambda |
| 6 | CI: GitHub Actions builds and pushes the image on changes to `backend/` and updates the function; then Render auto-deploy is turned off | Claude | A push to `main` deploys to Lambda and `/health` reports the commit |
| 7 | After a week without problems: suspend, then delete the Render service | Account owner decides | Render removed |

**Rollback** until step 7: point `VITE_API_URL` back to `https://smarty-api.onrender.com` and redeploy Vercel.
Both servers use the same Neon database, so no data moves.

## Decide with numbers

Measured from the development laptop, against the function URL, before step 5:

- Cold start (first request after 20 minutes idle), five times: cut over only if the median is under 5 s.
- Warm `/health`, 12 requests: the median should be no more than 50 ms above Render's 485 ms.
- `POST /api/plan` for a demo account: within the API's 30 s timeout, and its time is reported.

If Lambda fails these, the API stays on Render and the result is written here.

## Later, not part of this move

- A Bedrock model for an "Ask Smarty" coach or a fallback meal parser. It needs its own evaluation, a daily cap,
  a cost alarm, and an update to the privacy page, which today says nothing logged goes to an AI service.
- A custom API domain through CloudFront.
