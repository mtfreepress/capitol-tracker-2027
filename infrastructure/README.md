# AWS deployment

The new pipeline intentionally reuses the existing
`projects.montanafreepress.org` S3 bucket and CloudFront distribution.

Required GitHub secrets:

- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`

The IAM principal needs only:

- `s3:GetObject`, `s3:PutObject`, and `s3:DeleteObject` beneath the selected
  Capitol Tracker prefix.
- `cloudfront:CreateInvalidation` on distribution `E1G7ISX2SZFY34`.

Staging uses `capitol-tracker-2027-next`; production uses
`capitol-tracker-2027`. No request-time compute or database is required.
