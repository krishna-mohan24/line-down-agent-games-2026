---
name: terraform-gcp
description: >-
  Change the team's Google Cloud infrastructure in codebase/infra (Terraform,
  google provider 7.x) safely for The Agent Games 2026: follow guardrails
  G1-G17 from codebase/infra/AGENTS.md, copy a proven recipe (Cloud Run service
  or job, scheduler, Pub/Sub push function, Cloud SQL private IP, secret, load
  balancer + static site, Artifact Registry, service account), self-check with
  fmt, validate and policy_check, explain the plan impact and the CloudOps
  out-of-band needs, and diagnose CI errors. Use whenever a task adds, changes
  or debugs Terraform, Cloud Run/IAM/networking resources, or an infra:validate,
  infra:policy, infra:plan or infra:apply failure, or invokes terraform-gcp.
argument-hint: "[what to add or change, or the CI error text]"
---

# Terraform on Google Cloud (codebase/infra)

Infrastructure changes reach Google Cloud only through CI: merge request → `infra:validate` + `infra:policy` →
`infra:plan` → merge to `main` → manual `infra:apply`. You write and check code; you never apply, and you never
push unless the user asks.

## Procedure

1. **Read the rules.** Read `codebase/infra/AGENTS.md` (G1–G17, out-of-band list) and the files you will touch.
   Critique the request against the rules and the cost before writing code. Ask the team before adding a paid
   resource, a public endpoint, a new IAM principal or anything hard to undo (root AGENTS.md "Ask, don't assume").
2. **Pick a recipe** from `recipes/` (below) and copy it. The recipes are cut from this repo's real `.tf` files, so
   they already follow the rules. Keep the existing names in `local.names`; CI depends on them.
3. **Write the change** in the file for its area (one file per area; see the resource map in
   `codebase/infra/README.md`). Format as `terraform fmt` would: 2-space indent, `=` aligned within a block of
   consecutive one-line attributes, no tabs, no trailing spaces.
4. **Self-check:**
   - `terraform fmt -recursive` and `terraform validate` in `codebase/infra` (if Terraform is missing, say so).
   - `python3 codebase/infra/tools/policy_check.py --check-docs` (Windows: `py …`): 0 errors.
5. **Hand back** with: what the plan will create / change / **replace** / destroy, anything slow (Cloud SQL
   10–15 min, certificate up to ~90 min), new out-of-band needs (APIs, VPC, CI service account roles; add them to the README
   checklist), and what you could not verify. Update the README resource map. Add a build-log entry.
6. **CI failed?** Match the message in `errors.md` and fix the cause, not the symptom.

## Recipes

| Recipe | Use for |
|--------|---------|
| [cloud-run-service.md](recipes/cloud-run-service.md) | an HTTP service behind the load balancer (env, secrets, Direct VPC egress) |
| [cloud-run-job-scheduler.md](recipes/cloud-run-job-scheduler.md) | a batch job, started nightly by Cloud Scheduler and on demand by a service |
| [pubsub-push-function.md](recipes/pubsub-push-function.md) | an event handler fed by a Pub/Sub push subscription with a dead-letter topic |
| [cloud-sql-private.md](recipes/cloud-sql-private.md) | another database or user on the private Cloud SQL instance |
| [secret.md](recipes/secret.md) | a generated secret and who may read it |
| [lb-static-site.md](recipes/lb-static-site.md) | a new path on the load balancer, or the static site |
| [artifact-registry.md](recipes/artifact-registry.md) | the image repository and the Cloud Build identity |
| [service-account.md](recipes/service-account.md) | a new workload identity, with the CI actAs grant |

## Guardrails in short (full text: codebase/infra/AGENTS.md)

- **G1** Grant on the resource where it supports IAM. Project-only roles: `google_project_iam_member` (additive, `local.project_roles`), never `_policy`/`_binding`. Project number: `local.project_number` from `data "google_project"`.
- **G2** No `google_project_service`; APIs → out-of-band list.
- **G3** No service account keys anywhere.
- **G4** Placeholder image + `ignore_changes` on `client`, `client_version` and the container image.
- **G5** CI service account `serviceAccountUser` on each runtime SA; `depends_on` that grant.
- **G6** SA ids 6–30 chars, `[a-z][a-z0-9-]*`.
- **G7** Secrets only in Secret Manager via `secret_key_ref`; never env text, TF_VAR or output.
- **G8** No `GOOGLE_CLOUD_QUOTA_PROJECT` env var; provider keeps `billing_project` + `user_project_override`.
- **G9** No `-lock=false`, `-refresh=false`, state surgery or `import … || true`.
- **G10** `labels = local.labels` on everything labelable.
- **G11** Cloud Run `deletion_protection = false`; Cloud SQL `true`.
- **G12** Buckets get `random_id.suffix.hex`; other names `"${local.prefix}-…"`.
- **G13** No `count`/`for_each` on plan-time-unknown values.
- **G14** fmt + validate + policy_check before every push.
- **G15** Checkov: fix or `# checkov:skip=ID: reason`.
- **G16** Commit `.terraform.lock.hcl` (all four platforms).
- **G17** No `allUsers` anywhere: the frontend bucket is private and read by the LB service agent; Cloud Run behind the LB with `invoker_iam_disabled`.
