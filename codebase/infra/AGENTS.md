# codebase/infra/AGENTS.md

Rules for any AI coding agent (Claude Code, Codex, Gemini CLI, Antigravity, Copilot, Cursor and others) that changes
Terraform in `codebase/infra/`. This file is the single source of truth: `CLAUDE.md` and `GEMINI.md` here import it,
and the Copilot, Cursor and `terraform-gcp` skill files repeat its rule IDs in short form.
`python3 codebase/infra/tools/policy_check.py --check-docs` fails if they drift apart.

The root [AGENTS.md](../../AGENTS.md) still applies (be candid, ask before cost/security/hard-to-undo changes, capture
in the build log). For step-by-step work use the `terraform-gcp` skill (`.agents/skills/terraform-gcp/`): it has
copy-ready recipes taken from the files in this folder, and an error → cause → fix table.

## How a change reaches Google Cloud

1. Change `.tf` files on a branch. Nobody runs `terraform apply` from a laptop, and you must not either.
2. Self-check (below), push, open a merge request. The pipeline runs `preflight` → `infra:validate` (init, validate,
   `fmt -check`) and `infra:policy` (this file's rules) → `infra:plan`. The plan is in the `infra:plan` job log (and
   an MR comment if `GITLAB_BOT_TOKEN` is set).
3. Merge to `main`. The same jobs run again, then a person starts `infra:apply` by hand. It applies the saved plan.
4. If apply fails part-way, re-run the pipeline for a fresh plan; never retry the old apply job (its plan is stale).

CI signs in through Workload Identity Federation as the repo's CI service account (`PLATFORM_CI_SA`). That account
can manage resources and grant additive project IAM (`google_project_iam_member`, G1) in the team project, but it
**cannot** enable APIs, set up the shared VPC, or create keys. Anything that needs those goes on the CloudOps
out-of-band list in [README.md](README.md#cloudops-out-of-band-checklist).

Apps are **not** deployed by Terraform. Terraform creates each Cloud Run service and job with a placeholder image; CI
builds images with Cloud Build and rolls them out with `gcloud run services|jobs update --image` on every merge to
`main` that touches the app.

## Guardrails

| ID | Rule | Why | Fix when broken |
|----|------|-----|-----------------|
| G1 | Grant roles on the resource (service, job, secret, topic, subscription, bucket, repository, service account) wherever it supports IAM. A role that exists only at project level (e.g. `roles/aiplatform.user`) uses `google_project_iam_member`, never `google_project_iam_policy` / `_binding` / `_audit_config` or any `google_organization_iam_*`. Get the project number from `data "google_project" "this"` (`local.project_number`). | The authoritative forms replace the whole project policy, deleting CloudOps' grants and the CI service account's own access. Resource-level grants keep each permission next to what it protects. | Use the resource's `*_iam_member`; for a project-only role add an entry to `local.project_roles` in `service_accounts.tf`. |
| G2 | No `google_project_service`. | The CI service account cannot enable APIs. | Add the API to the out-of-band list and ask the organizers to have CloudOps enable it. |
| G3 | No `google_service_account_key`, no keys anywhere (code, CI, variables). | Key creation is disabled by org policy; CI uses WIF. | Use the workload's service account (ADC) and the `.gcp-auth` CI job. |
| G4 | Cloud Run services and jobs use a placeholder image and `lifecycle { ignore_changes = [client, client_version, template[0].containers[0].image] }` (jobs: `template[0].template[0].containers[0].image`). | CI owns images. Without it every infra apply rolls the app back to the placeholder. | Copy the lifecycle block from `cloud_run_backend.tf` / `cloud_run_jobs.tf`. |
| G5 | The CI service account gets `roles/iam.serviceAccountUser` on every runtime service account (`google_service_account_iam_member.ci_act_as`), and every service, job, scheduler job and push subscription that runs as one `depends_on` that grant. | Otherwise apply fails with `iam.serviceaccounts.actAs` denied. | Add the key to `local.service_accounts` (the grant follows) and add `depends_on = [google_service_account_iam_member.ci_act_as]`. |
| G6 | Service account `account_id`: 6–30 characters, `[a-z][a-z0-9-]*`. Keep `var.prefix` short (2–8). | Hard API limit; apply fails with `account_id must be 6-30 characters`. | Shorten the key in `local.service_accounts`. |
| G7 | Secrets live only in Secret Manager and reach Cloud Run through `value_source.secret_key_ref`. Never a plaintext env value, a `TF_VAR`, a variable, or an output. Cloud SQL has no public IP. | A plaintext DB URL in env leaks through the console, logs and state. | Generate with `random_password`, store in `google_secret_manager_secret_version`, grant `secretAccessor` to the one service account that reads it. |
| G8 | Never set the `GOOGLE_CLOUD_QUOTA_PROJECT` env var in CI. Keep `billing_project` + `user_project_override = true` in the provider; gcloud uses `gcloud config set billing/quota_project`. | The env var breaks impersonation with `USER_PROJECT_DENIED`. | Remove the env var; use the provider settings and gcloud config. |
| G9 | Never `-lock=false`, `-refresh=false`, `terraform state rm/mv`, or `import … \|\| true` in CI. Apply only the reviewed plan file. | They hide real errors and corrupt shared state. | Fix the cause; use an `import` or `removed` block in code if state really must change, and ask the team first. |
| G10 | Every labelable resource has `labels = local.labels` (Cloud SQL: `settings.user_labels`). Add keys with `merge()`. | Cost reporting and cleanup across 30+ team projects; CI finds buckets by label. | Add the labels line. |
| G11 | Cloud Run services and jobs: `deletion_protection = false`. Cloud SQL: `deletion_protection = true`. | The v2 default (true) blocks the replacements Terraform needs; the database is the one thing you cannot recreate. | Set it explicitly. To delete the database, the team flips `sql_deletion_protection` in a reviewed MR first. |
| G12 | Globally unique names (buckets) end with `random_id.suffix.hex`. Other names are `"${local.prefix}-<what>"`. | Bucket names are global across all Google Cloud. | Use the suffix. Fixed names that CI depends on are in `local.names`; don't rename them. |
| G13 | No `count` / `for_each` keyed on values unknown at plan time (IDs, IPs, URIs, random results). | `Invalid for_each argument` appears only in CI's plan. | Key on a static local map or a literal set. |
| G14 | Before handing back: `terraform fmt -recursive`, `terraform validate`, `python3 codebase/infra/tools/policy_check.py --check-docs`. | CI runs the same and the validate job fails on unformatted files. | Run them; fix every ERROR. |
| G15 | Checkov findings: fix them, or skip inline with a reason: `# checkov:skip=CKV_GCP_xx: <reason>` as the first lines inside the resource. | Reviewers and the IaC scan need to see that a deviation is intentional. | Add the reason, or fix the finding. |
| G16 | Commit `.terraform.lock.hcl`, generated with `terraform providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64 -platform=windows_amd64`. | Reproducible provider versions on every OS and in CI. | Generate it in `codebase/infra` and commit it with the change that adds a provider. |
| G17 | No `allUsers` / `allAuthenticatedUsers` anywhere. The frontend bucket is private (`public_access_prevention = "enforced"`); the load balancer reads it as its service agent `service-<number>@https-lb.iam.gserviceaccount.com` with `objectViewer` on that bucket only. Cloud Run behind the LB uses `ingress = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"` + `invoker_iam_disabled = true`; services Google calls (Pub/Sub push) keep IAM on and grant `run.invoker` to one service account. | Org policy enforces public access prevention, so public grants fail at apply. | Route through the LB; for a bucket, grant the LB service agent; for a service Google calls, grant `roles/run.invoker` to the calling service account. |

`policy_check.py` checks G1–G15 and G17 statically and warns for G16. It prints `file:line [Gx] message → fix` and
exits 1 on any ERROR.

## Out-of-band (CloudOps) needs

Anything Terraform cannot do here goes on the checklist in [README.md](README.md#cloudops-out-of-band-checklist):
APIs, shared VPC access, the PSA range, CI service account roles and CI variables. When your change needs one more item, add it to that list and say so in your hand-back.

## Before you hand back

1. `terraform fmt -recursive` and `terraform validate` in `codebase/infra` (if Terraform is not installed, say so:
   CI will run them).
2. `python3 codebase/infra/tools/policy_check.py --check-docs` (Windows: `py …`) shows 0 errors.
3. Explain the plan impact in plain words: what is created, changed, **replaced** or destroyed, and anything slow
   (Cloud SQL ~10–15 min, certificate up to ~60–90 min).
4. List new out-of-band needs (APIs, VPC, CI service account roles) and add them to README.md.
5. Update the resource map in [README.md](README.md#resource-map) when you add or remove a resource or file.
6. If an app needs a new env var or secret, update the service's `env` here and the app's README together.
7. Record the change in `specs/build-log.md` as the root AGENTS.md describes.
