# Copilot instructions

Follow [AGENTS.md](../AGENTS.md) at the repo root: act as a senior engineer, critique before building, ask the team
before decisions about cost, security, data or anything hard to undo, and record work in `specs/build-log.md`.

- Code lives in `codebase/`: `frontend/` (React), `backend/api/` and `agents/` (Python, FastAPI), `jobs/`,
  `packages/common/`, `infra/` (Terraform). Contracts between them: `codebase/docs/api-contracts.md`.
- Everything must run on Windows, macOS and Linux: helper scripts in Python, paths via the language's path functions.
- Never commit secrets. Never push, deploy or apply unless asked.
- Access control is required: every `/api` and `/agents` route sits behind the shared-password gate
  (`app/core/auth.py`, `APP_PASSWORD`). Keep it on; new routes and services go behind it. See codebase/README.md.

## Skills

The repo's skills are in `.agents/skills/<name>/SKILL.md`; run them with the prompt files in `.github/prompts/`
(`/ideate`, `/plan-grill-teach`, `/code-teach`, `/terraform-gcp`). When the team names a skill, read
its SKILL.md and follow it.

## Infrastructure (codebase/infra)

Before changing Terraform, read [codebase/infra/AGENTS.md](../codebase/infra/AGENTS.md) and use the recipes in
`.agents/skills/terraform-gcp/`. Changes reach Google Cloud only through CI (plan on the MR, manual apply on main).
Run `terraform fmt -recursive`, `terraform validate` and `python3 codebase/infra/tools/policy_check.py --check-docs`
before handing back.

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
