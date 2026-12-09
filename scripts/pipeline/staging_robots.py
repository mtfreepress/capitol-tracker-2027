"""Install a staging-only rule at the shared hostname root, preserving other rules."""
import argparse
import json


def merge(existing, prefix):
    rule = f"Disallow: /{prefix.strip('/')}/"
    if rule in existing.splitlines():
        return existing
    lines = existing.splitlines()
    result = []
    found_agent = False
    pending = False
    for line in lines:
        if line.lower().startswith("user-agent:"):
            found_agent = True
            pending = True
        elif pending and line.strip() and not line.lstrip().startswith("#"):
            result.append(rule)
            pending = False
        result.append(line)
    if pending:
        result.append(rule)
    if not found_agent:
        result += ["User-agent: *", rule]
    return "\n".join(result).rstrip() + "\n"


def install(client, bucket, prefix, *, apply=False):
    from botocore.exceptions import ClientError
    if prefix != "capitol-tracker-2027-next":
        raise ValueError("Only the reviewed staging prefix is supported")
    try:
        current = client.get_object(Bucket=bucket, Key="robots.txt")
        existing, etag = current["Body"].read().decode(), current["ETag"]
    except ClientError as error:
        if error.response["Error"]["Code"] not in {"NoSuchKey", "404", "NotFound"}:
            raise
        existing, etag = "", None
    result = merge(existing, prefix)
    changed = result != existing
    if apply and changed:
        conditional = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        client.put_object(Bucket=bucket, Key="robots.txt", Body=result.encode(), ContentType="text/plain",
                          CacheControl="public,max-age=0,must-revalidate", **conditional)
    return {"changed": changed, "applied": apply, "robots": result}


if __name__ == "__main__":
    import boto3
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", default="projects.montanafreepress.org")
    parser.add_argument("--prefix", default="capitol-tracker-2027-next")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(install(boto3.client("s3", region_name="us-west-2"), args.bucket, args.prefix, apply=args.apply), indent=2))
