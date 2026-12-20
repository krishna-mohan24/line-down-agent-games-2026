---
applyTo: "codebase/infra/**"
---

# Terraform in codebase/infra

The full rules are in [codebase/infra/AGENTS.md](../../codebase/infra/AGENTS.md); copy-ready blocks are in
`.agents/skills/terraform-gcp/recipes/` and CI errors with fixes in `.agents/skills/terraform-gcp/errors.md`.
Provider `hashicorp/google ~> 7.0`. Never run `terraform apply`; CI applies the reviewed plan on main.
Before handing back: `terraform fmt -recursive`, `terraform validate`,
`python3 codebase/infra/tools/policy_check.py --check-docs`, then explain the plan impact and any CloudOps
out-of-band needs (APIs, VPC, CI service account roles) and update the resource map in `codebase/infra/README.md`.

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
