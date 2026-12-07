# AWS deployment configuration

The pipeline reuses S3 bucket `projects.montanafreepress.org` and CloudFront
`E1G7ISX2SZFY34` in AWS account `842675975767`; region is `us-west-2`.
No request-time compute or database is required.

For GitHub Actions, supply a dedicated deployment principal using repository secrets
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
`_pipeline/capitol-tracker-2027/production/session-3`; it needs a separately reviewed
policy. Routine staging permissions exclude production and root `/robots.txt` writes.
The one-time staging crawler setup is already complete.

After credentials and default-branch workflow are ready, perform both manual dispatches
before setting `CAPITOL_STAGING_ENABLED=true`. See [deployment.md](../deployment.md)
for schedule, lock recovery, reports and rollback instructions.
