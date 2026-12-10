"""Plan a production sitemap declaration at the shared hostname root.

The default is read-only. Applying is a separate, explicit launch operation and
requires root-object permissions excluded from routine deployment policies.
"""
import argparse
import json
from pathlib import Path
from urllib.robotparser import RobotFileParser

SITEMAP = 'https://projects.montanafreepress.org/capitol-tracker-2027/sitemap.xml'


def merge(existing):
    rules = RobotFileParser()
    rules.parse(existing.splitlines())
    for agent in ['*', 'Googlebot', 'bingbot']:
        if not rules.can_fetch(agent, SITEMAP.removesuffix('sitemap.xml')):
            raise ValueError(f'Existing root robots rules block production for {agent}; review them before cutover')
    line = 'Sitemap: ' + SITEMAP
    if any(value.partition(':')[0].strip().lower() == 'sitemap' and value.partition(':')[2].strip() == SITEMAP
           for value in existing.splitlines()): return existing
    return existing.rstrip() + ('\n' if existing.strip() else '') + line + '\n'


def install(client, bucket='projects.montanafreepress.org', *, apply=False):
    from botocore.exceptions import ClientError
    if bucket != 'projects.montanafreepress.org': raise ValueError('Only the prepared shared hostname is supported')
    try:
        response = client.get_object(Bucket=bucket, Key='robots.txt')
        existing, etag = response['Body'].read().decode(), response['ETag']
    except ClientError as error:
        if error.response['Error']['Code'] not in {'NoSuchKey', '404', 'NotFound'}: raise
        existing, etag = '', None
    result = merge(existing)
    changed = result != existing
    if apply and changed:
        conditional = {'IfMatch': etag} if etag else {'IfNoneMatch': '*'}
        client.put_object(Bucket=bucket, Key='robots.txt', Body=result.encode(), ContentType='text/plain',
                          CacheControl='public,max-age=0,must-revalidate', **conditional)
    return {'changed': changed, 'applied': apply and changed, 'sitemap': SITEMAP,
            'existingRobots': existing, 'proposedRobots': result}


if __name__ == '__main__':
    import boto3
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Explicit launch operation: publish the reviewed root robots change')
    parser.add_argument('--report', type=Path, default=Path('.artifacts/production-robots-plan.json'))
    args = parser.parse_args()
    report = install(boto3.client('s3', region_name='us-west-2'), apply=args.apply)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
