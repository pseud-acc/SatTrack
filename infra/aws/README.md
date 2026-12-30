# SatTrack hosting: AWS + GitHub setup

Status (2026-12-05): every step below is applied, the scheduler stack (step 8) included: it has dispatched the
run once a day at 03:17 UTC since November. The template now asks for a run every 6 hours (D-078); that reaches
AWS only when the owner updates the stack (step 8, "Changing the schedule").

The pipeline runs every 6 hours in GitHub Actions (public repo) and keeps all data in one private S3 bucket in
**eu-west-1 (Ireland)**, next to the Heroku EU app. An AWS EventBridge schedule is the **only** trigger: it
calls GitHub's `workflow_dispatch` API at 03:17, 09:17, 15:17 and 21:17 UTC. GitHub reaches AWS only through OIDC; no AWS
keys exist in GitHub. **One public repo** holds the app, the pipeline and this infra: `pseud-acc/SatTrack`
(the existing Heroku app repo; app at the root, pipeline in `pipeline/`, infra in `infra/`; decided 2026-11-10).
The `production` environment has **no required reviewer** (decided 2026-11-08): the run is
unattended and the environment's "main only" deployment branch rule is the gate. Full design, threat model and
reasoning: the hosting security design page (kept outside the repo).

| File | What it creates |
|---|---|
| `sattrack-core.yaml` | GitHub OIDC provider, pipeline role + least-privilege policy, private bucket (Block Public Access, ACLs off, SSE-S3, versioning, lifecycle, deny-everyone-else policy), Heroku app reader IAM user (no key), monthly budget |
| `sattrack-scheduler.yaml` | EventBridge rule (every 6 hours) + API destination that calls GitHub `workflow_dispatch` (the only trigger), SNS topic and two CloudWatch alarms that email you if the dispatch fails or stops |
| `../state/sattrack_state.py` | Pull/commit of run state with a conditional-write manifest (used by the workflow; `seed` for the cutover) |
| `../../.github/workflows/pipeline.yml` | The pipeline job |

Apply order: core stack (step 3) -> seed and first manual run (steps 4-6) -> app key (step 7) -> scheduler stack
(step 8). The scheduler goes last so nothing triggers a run before the state is seeded.

Run every command below yourself, from the root of `pseud-acc/SatTrack`, signed in as your **admin** identity
(not the pipeline role): the IAM Identity Center profile, e.g. `aws sso login --profile admin` then
`export AWS_PROFILE=admin`. Replace the `<...>` placeholders. Nothing here prints secret values.

## 0. Before you start

1. **Rotate the Space-Track password** (it leaked into a log on 2026-10-11). Put the new value **only**
   into the Secrets Manager secret, never into the laptop's `.env.sh`.
2. Make the secret a JSON object with exactly these keys (what `credentials.py` reads):
   `{"username": "...", "password": "..."}`. Console: Secrets Manager → the secret → *Retrieve secret value* → *Edit*.
3. Note the secret's **full ARN** (ends in `-` plus 6 random characters) and its **region**.
4. AWS account hygiene: MFA on the root user and no root access keys; IAM Identity Center (eu-west-1) with
   group `Admins` and permission set `AdministratorAccess` for daily work, used through `aws configure sso`;
   confirm the account is on the **paid plan** (an account opened Dec 2025 has left the 6-month free plan;
   leftover credits still apply until they expire).
5. Region: everything new goes in **eu-west-1** (the Heroku app runs in Heroku's EU region, so S3 -> app
   traffic stays in-region). The Space-Track secret may stay in another region: the pipeline reads the region
   from the secret ARN. Use `--region eu-west-1` (or `AWS_REGION=eu-west-1`) in every command below.

## 1. Read the repo's ids (the repo already exists)

`pseud-acc/SatTrack` is the existing app repo; the pipeline was moved into it under `pipeline/` (do not create
a second repo). After the merged `main` is pushed (secret scan first, see step 5):

```bash
gh api repos/pseud-acc/SatTrack --jq '.id, .owner.id'              # repo id, owner id
gh api repos/pseud-acc/SatTrack/actions/oidc/customization/sub     # subject-claim settings
```

Repos created after 2026-07-15 send `sub = repo:OWNER@OWNER_ID/REPO@REPO_ID:environment:production`
(GitHub OIDC reference). This repo is older, so it likely still sends the legacy
`repo:OWNER/REPO:environment:production`: set `UseImmutableSubject` to match what the second command reports
(`false` for the legacy form). A history reset (orphan commit + force push) keeps the repo id; deleting and
re-creating the repo does not, so then update `GitHubRepoId`.

## 2. Account-level S3 Block Public Access

```bash
aws s3control put-public-access-block --account-id <account-id> \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws accessanalyzer create-analyzer --analyzer-name account-external-access --type ACCOUNT   # free; flags any public/cross-account grant
```

## 3. Deploy the core stack

```bash
aws cloudformation validate-template --template-body file://infra/aws/sattrack-core.yaml
pip install cfn-lint && cfn-lint infra/aws/sattrack-core.yaml          # optional but recommended
aws cloudformation deploy --region <region> --stack-name sattrack-core \
  --template-file infra/aws/sattrack-core.yaml --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides \
    BucketName=<private-bucket-name> \
    GitHubOwner=pseud-acc GitHubOwnerId=<owner-id> GitHubRepo=SatTrack GitHubRepoId=<repo-id> \
    SpaceTrackSecretArn=<full-secret-arn> \
    AdminPrincipalArn='arn:aws:iam::<account-id>:role/aws-reserved/sso.amazonaws.com/*/AWSReservedSSO_AdministratorAccess_*' \
    BudgetEmail=<you@example.com>        # RollbackDays defaults to 30
aws cloudformation describe-stacks --stack-name sattrack-core --query 'Stacks[0].Outputs'
```

If the account already has a `token.actions.githubusercontent.com` provider, add
`CreateOidcProvider=false ExistingOidcProviderArn=<arn>`.

## 4. Seed the state from the laptop (one-time cutover)

Stop the laptop's scheduled runs **first** (Task Scheduler → disable the SatTrack task), let any run in
progress finish, then upload its last good DuckDB files as the starting state. This carries over the
Space-Track login-backoff counter and the freshness timestamps.

```bash
aws sso login --profile admin
export AWS_PROFILE=admin SATTRACK_S3_BUCKET=<private-bucket-name> SATTRACK_DATA_DIR=<laptop data dir> AWS_REGION=eu-west-1
python infra/state/sattrack_state.py seed     # uses your SSO admin session; refuses if state already exists
```

## 5. GitHub repository settings (before the first push of the workflow)

Pre-publish checks:
- Run a secret scanner over the full history and the working tree of the merged repo (`gitleaks git .`,
  `gitleaks dir .`). The repo root is `Space_Junk/SatTrack/`, so the key files under `SatTrack_dev/` are outside it.
- `.gitignore` excludes `pipeline/data/*`, `*.duckdb`, `.env.sh`.
- `.slugignore` keeps `pipeline/`, `infra/` and `tests/` out of the Heroku build.

Settings:
- **Security**: secret scanning + push protection on (free for public repos); Dependabot alerts on.
- **Actions → General**: *Allow \<owner\>, and select non-\<owner\>, actions* with the allow-list
  `actions/checkout@*, actions/setup-python@*, astral-sh/setup-uv@*, aws-actions/configure-aws-credentials@*,
  actions/upload-pages-artifact@*, actions/upload-artifact@*, actions/deploy-pages@*` (the last three for
  `docs.yml`; `upload-pages-artifact` calls `upload-artifact` itself, pinned to a SHA); tick
  *Require actions to be pinned to a full-length commit SHA*; *Workflow permissions* = read repository
  contents; untick *Allow GitHub Actions to create and approve pull requests*; *Fork pull request workflows*
  = require approval for all external contributors.
- **Environments → New `production`**: *Deployment branches and tags* = *Selected branches*, rule `main`.
  **No required reviewer** (the run is unattended; the main-only branch rule is the gate). Environment secrets:
  `AWS_PIPELINE_ROLE_ARN` (stack output), `SATTRACK_S3_BUCKET`, `SATTRACK_SPACETRACK_SECRET_ID` (secret ARN).
  These are identifiers, not credentials; they are secrets only so they are masked in public logs.
- **Variables**: repository variable `AWS_REGION` = `eu-west-1`.
- **Environments → `heroku`**: *Selected branches*, rule `main`; secret `HEROKU_API_KEY` (a deploy-only Heroku
  account that is a collaborator on `sattrackapp` alone), used by `heroku-deploy.yml`.
- **Rules → Rulesets** `protect-main` on `main`: block force pushes and deletion; require a pull request and the
  status checks `app / Heroku build` and `pipeline / tests + dbt checks` (branch up to date), no bypass actors.
  Add code-owner review once anyone else has write access. The planned history reset needs one force push:
  disable the ruleset for it, then re-enable.
- `.github/CODEOWNERS` and the `if:` guards in both workflows are set to `pseud-acc/SatTrack` with
  `pipeline/` paths.

## 6. First run

Actions → *sattrack-pipeline* → *Run workflow* on `main` with `force` ticked. Expect: pull downloads two
verified files, the pipeline step prints only its exit code, push commits the manifest and writes
`app/satcat_tle.csv`, `app/last_data_update.csv`, `app/manifest.json` and, last, `app/current.json`.

## 7. Heroku app reader key (phase 1)

The app reads S3 when `SATTRACK_S3_BUCKET` is set (`app/core/state.py`, since 2.1.0); without it, it reads
a local folder named by `SATTRACK_APP_DATA_DIR` (the raw-GitHub fallback was removed in 2.2.0).

Create the key in the console (IAM → Users → sattrack-app-reader → *Create access key* →
*Application running outside AWS*), not with the CLI, so it is never echoed into a terminal or shell
history file, and paste the pair straight into Heroku → app → Settings → *Config Vars*. The equivalent variables
(set `SATTRACK_S3_BUCKET` last: it is the switch from GitHub URLs to S3; the same name the pipeline uses):

```bash
heroku config:set -a sattrackapp AWS_ACCESS_KEY_ID=<id> AWS_SECRET_ACCESS_KEY=<secret> AWS_REGION=eu-west-1
heroku config:set -a sattrackapp SATTRACK_S3_BUCKET=<bucket>          # the app reads app/current.json
```
Rotate every 90 days: create the second key, update Heroku, confirm the app loads, deactivate then delete the old key.

## 8. Scheduler (EventBridge → workflow_dispatch, the only trigger)

1. GitHub → Settings → Developer settings → **Fine-grained token**: repository access = only this repo;
   permission **Actions: Read and write** (nothing else); expiry 1 year; calendar reminder to renew it.
2. AWS console (eu-west-1) → EventBridge → API destinations → **Connections → Create**: authorization type *API key*,
   key name `Authorization`, value `Bearer <token>`. (The token is stored in an EventBridge-managed secret;
   its storage cost is included in API destination pricing.)
3. Deploy, then confirm the SNS subscription email:
```bash
aws cloudformation deploy --region eu-west-1 --stack-name sattrack-scheduler   --template-file infra/aws/sattrack-scheduler.yaml --capabilities CAPABILITY_NAMED_IAM   --parameter-overrides ConnectionArn=<connection-arn> GitHubOwner=pseud-acc GitHubRepo=SatTrack AlarmEmail=<you@example.com>
```
Expect one "no successful dispatch" alarm email right after a first deploy, until the first dispatch succeeds.
Renewing the token yearly: edit the connection's API key value in the console; no redeploy.
The workflow's run gate stays (3 hours since D-078; 12 while the run was daily): the concurrency group queues a
second dispatch (manual, or a retry after a lost response) rather than dropping it, and that second run would hit
Space-Track GP again within the hour.

### Changing the schedule (D-078: every 6 hours)

The rule dispatches at 03:17, 09:17, 15:17 and 21:17 UTC: `cron(17 3,9,15,21 * * ? *)`. The stack that is
already deployed keeps the value of `ScheduleExpression` it was created with: changing the template's default does
nothing to it, because `aws cloudformation deploy` reuses the stack's parameter values unless they are passed
again. So pass it. The other parameters (`ConnectionArn`, `GitHubOwner`, `GitHubRepo`, `AlarmEmail`) keep their
values without being repeated.

Merge the pull request that changes the schedule **first** (the 3-hour gate has to be on `main`, or three runs in
four are skipped by the old 12-hour gate), then, from an up-to-date `main`:

```bash
# 1. Preview. Nothing changes yet; the command prints a `describe-change-set` line to run.
aws cloudformation deploy --region eu-west-1 --stack-name sattrack-scheduler --template-file infra/aws/sattrack-scheduler.yaml --capabilities CAPABILITY_NAMED_IAM --parameter-overrides 'ScheduleExpression=cron(17 3,9,15,21 * * ? *)' --no-execute-changeset
# Expect: DailyDispatchRule "Modify", Replacement "False" (the schedule and the description);
#         DispatchMissingAlarm "Modify", Replacement "True" (its name: ...-26h becomes ...-8h). Nothing else replaced.
# 2. Apply: the same command without --no-execute-changeset.
aws cloudformation deploy --region eu-west-1 --stack-name sattrack-scheduler --template-file infra/aws/sattrack-scheduler.yaml --capabilities CAPABILITY_NAMED_IAM --parameter-overrides 'ScheduleExpression=cron(17 3,9,15,21 * * ? *)'
# 3. Check.
aws events describe-rule --region eu-west-1 --name sattrack-daily-dispatch --query ScheduleExpression
aws cloudwatch describe-alarms --region eu-west-1 --alarm-names sattrack-no-successful-dispatch-8h --query 'MetricAlarms[0].[EvaluationPeriods,StateValue]'
```

Then watch Actions for a run titled "sattrack-pipeline (eventbridge)" at the next of the four times.

- The rule keeps its name, `sattrack-daily-dispatch`, although it is no longer daily: renaming it would make
  CloudFormation replace it and start its CloudWatch metrics again under a new name (D-078).
- The new alarm looks at the last 8 hours as soon as it exists. Applied between 03:30 and 09:00 UTC it stays
  quiet; at another time of day it may send one email, which stops being true at the next dispatch.
- Going back to one run a day: revert the pull request, then deploy with `ScheduleExpression=cron(17 3 * * ? *)`.
  Changing only the parameter would leave the 8-hour alarm on a daily schedule, where it would alarm every day.

## 9. Retire the laptop as a runner

Delete the Task Scheduler entry; remove `SPACETRACK_USER`/`SPACETRACK_PASS` from the laptop's `.env.sh`
(the rotated password never lived there). Stop the old laptop job (`run_pipeline.sh`, which committed `dat/*.csv`).
The old pipeline (`src/`, `dat/`, the root `run_pipeline.py`) was deleted from the repo in 2.2.0, once the app read
S3. After that the history can be reset (orphan commit, force push to `origin` and `heroku`). Local development uses a downloaded copy of the state and no
Space-Track login.

## Verification checklist

- [ ] `aws s3api get-public-access-block --bucket <bucket>` → all four `true`; same at account level (`aws s3control get-public-access-block`).
- [ ] `aws s3api get-bucket-policy-status --bucket <bucket>` → `IsPublic: false`.
- [ ] `aws s3api get-bucket-ownership-controls --bucket <bucket>` → `BucketOwnerEnforced`.
- [ ] `aws s3api get-bucket-versioning --bucket <bucket>` → `Enabled`; `get-bucket-lifecycle-configuration` shows the 10 rules (rollback window 30 days; `orbit-history-kept-for-ever` expires nothing current, D-087).
- [ ] IAM Access Analyzer: no active findings for the bucket or the role.
- [ ] `curl -sI http://<bucket>.s3.<region>.amazonaws.com/state/manifest.json` → 403 (no anonymous or non-TLS access).
- [ ] A manifest PUT without `If-Match`/`If-None-Match` from the admin → `AccessDenied` (enforced CAS).
- [ ] With the app reader key: `aws s3api get-object --bucket <bucket> --key app/current.json /tmp/x.json` works, and so does fetching a CSV with the `--version-id` named in it;
      `--key warehouse/sattrack.duckdb` → `AccessDenied`; `aws s3 ls s3://<bucket>` → `AccessDenied`.
- [ ] Dispatch the workflow on a non-`main` branch → the job is refused by the environment's branch rule (it never reaches AWS).
- [ ] CloudTrail → Event history: `AssumeRoleWithWebIdentity` events show the expected `sub` (stack output `ExpectedOidcSubject`) and no others; `GetSecretValue` only from `sattrack-run-*` sessions.
- [ ] The public Actions log of a run contains no object names, error text from the pipeline, or data: only exit codes, `[state]` lines and the run report (overall result, stage names and statuses, names of dbt checks not passing with their failing-row counts, and the dates of the data the app serves).
- [ ] Repo has no workflow artifacts; Actions caches list is empty.
- [ ] Budget email received as "subscription confirmed" (if set).
- [ ] Within 6 hours: one run started by the EventBridge dispatch (`trigger = eventbridge` in the manifest's `last_run`), and four a day after that, at 03:17, 09:17, 15:17 and 21:17 UTC.
- [ ] CloudWatch → Metrics → Events → By rule name: `FailedInvocations` and `SuccessfulInvocationAttempts` exist for `sattrack-daily-dispatch` (the rule's name, kept from the daily schedule; the alarms rely on these metrics). Test the alarm path once by temporarily breaking the connection token.
