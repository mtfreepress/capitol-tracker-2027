"""Complete, validated bulk reads; API `offset` is a page number, not a row offset."""
from __future__ import annotations

import hashlib
import json
from urllib.parse import urlencode


def paged_search(cache, key, url, payload, *, limit=150, record_key=None):
    identity = hashlib.sha256(json.dumps({"payload": payload, "limit": limit, "url": url}, sort_keys=True).encode()).hexdigest()[:16]
    records, seen, expected_total, expected_size = [], set(), None, None
    for page in range(10000):
        cache_key = f"{key}/{identity}/pages/{page}"
        if record_key: record_key(cache_key)
        response, _ = cache.fetch_json(cache_key, url + '?' + urlencode({'limit': limit, 'offset': page}), method='POST', payload=payload)
        if not isinstance(response, dict) or not isinstance(response.get('content'), list):
            raise ValueError(f"{key}: expected a paginated content response")
        total, size, pages = (response.get(name) for name in ('totalElements', 'size', 'totalPages'))
        if any(type(value) is not int or value < 0 for value in (total, size, pages)) or size < 1 or size > limit:
            raise ValueError(f"{key}: invalid pagination metadata")
        if response.get('number') != page or pages != (total + size - 1) // size:
            raise ValueError(f"{key}: unexpected page number or total pages")
        if expected_total is not None and (total != expected_total or size != expected_size):
            raise ValueError(f"{key}: source changed during pagination; retry acquisition")
        expected_total, expected_size = total, size
        items = response['content']
        if len(items) != min(size, total - len(records)) or response.get('last') is not (page + 1 >= pages):
            raise ValueError(f"{key}: incomplete page")
        if response.get('numberOfElements', len(items)) != len(items):
            raise ValueError(f"{key}: invalid page count")
        for item in items:
            if not isinstance(item, dict) or type(item.get('id')) is not int or item['id'] in seen:
                raise ValueError(f"{key}: invalid or duplicate record ID")
            seen.add(item['id'])
            records.append(item)
        if response['last']:
            if len(records) != total:
                raise ValueError(f"{key}: incomplete result")
            return records
    raise ValueError(f"{key}: pagination exceeded the safety limit")


def group_records(records, bill_ids, session_id, kind, *, session_feed=False):
    grouped, seen = {identity: [] for identity in bill_ids}, set()
    for item in records:
        if not isinstance(item, dict) or type(item.get('id')) is not int or item['id'] in seen:
            raise ValueError(f"{kind}: invalid or duplicate record ID")
        seen.add(item['id'])
        if kind == 'votes':
            identity = (item.get('bill') or {}).get('id')
            source_session = item.get('sessionId')
        else:
            identity = item.get('billId')
            meeting = item.get('committeeMeeting' if kind == 'hearings' else 'standingCommitteeMeeting') or {}
            source_session = (meeting.get('standingCommittee') or {}).get('sessionId')
        if type(identity) is not int or source_session != session_id:
            raise ValueError(f"{kind}: invalid bill identity or wrong session")
        if identity not in grouped:
            if session_feed:
                continue  # Session feed can include drafts not yet numbered/selected.
            raise ValueError(f"{kind}: search returned an unrequested bill")
        if kind in {'votes', 'executive-actions'} and ('legislatorVotes' not in item or (item['legislatorVotes'] is not None and not isinstance(item['legislatorVotes'], list))):
            raise ValueError(f"{kind}: missing roll-call details")
        grouped[identity].append(item)
    for rows in grouped.values():
        rows.sort(key=lambda item: item['id'])
    return grouped
