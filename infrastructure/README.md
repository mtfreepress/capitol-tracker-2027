# AWS deployment configuration

The pipeline reuses S3 bucket `projects.montanafreepress.org` and CloudFront
`E1G7ISX2SZFY34` in AWS account `842675975767`; region is `us-west-2`.
No request-time compute or database is required.

GitHub Actions is configured with repository secrets
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. If the organization prefers OIDC,
supply the approved role ARN/trust policy and switch the credential step accordingly.
Do not put credentials in source files or chat. This work did not create a principal
or copy the developer's local credentials into GitHub.

[staging-policy.json](staging-policy.json) is the reviewable staging policy template:

- Bucket listing/object-existence checks.
- Get/put/delete objects only under `capitol-tracker-2027-next/*` and
  `_pipeline/capitol-tracker-2027/session-3/*`.
- CloudFront invalidation on the specified distribution.

Production uses website prefix `capitol-tracker-2027` and state prefix
`_pipeline/capitol-tracker-2027/production/session-3`. Its prepared scoped template is
[production-policy.json](production-policy.json). These templates exclude shared-root
`robots.txt` writes; the staging template also excludes production object writes.
The one-time staging crawler setup is already complete.

A read-only policy review found that the existing `github-actions` user inherits
`AdministratorAccess` through `MTFP-Admin`, without a user permissions boundary.
No IAM changes were made. Adding these scoped templates does not reduce an existing
administrator grant. Review any reduction/separate deployment identity with the owner,
considering older repositories that share the user.

Strict staging dispatch succeeded from GitHub Actions. Deployment workflows in this
branch are manual-only; schedules remain deferred. Production preview requires no AWS
credentials. See [production readiness](../docs/production-readiness.md) for launch
choices, the root-robots plan and policy-review scope; [deployment.md](../deployment.md)
contains locking, reports and rollback instructions.
