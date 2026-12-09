from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from packages.interface.acquire import DEFAULT_STATE
from packages.interface.montana import MontanaLegislatureClient
from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_bill_list(state: Path, session_id: int) -> list[dict[str, Any]]:
    path = state / "sessions" / str(session_id) / "bills" / "list.json"
    if not path.exists():
        raise FileNotFoundError(f"missing acquired bill list: {path}")
    bills = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(bills, list):
        raise ValueError(f"{path} must contain an array")
    return bills


def parse_bill_filter(values: list[str]) -> set[str]:
    filters = set()
    for value in values:
        normalized = value.upper().replace(" ", "-")
        if "-" not in normalized:
            raise ValueError(f"invalid bill identifier: {value}")
        filters.add(normalized)
    return filters


def bill_file_key(bill: dict[str, Any]) -> str:
    return f"{bill['billType']}-{bill['billNumber']}"


async def acquire_votes(
    *,
    state: Path,
    session_id: int,
    bills: list[dict[str, Any]],
    concurrency: int,
    include_hearings: bool = False,
) -> dict[str, int]:
    client = MontanaLegislatureClient(state / "http")
    votes_output = state / "sessions" / str(session_id) / "votes"
    executive_actions_output = state / "sessions" / str(session_id) / "executive-actions"
    votes_output.mkdir(parents=True, exist_ok=True)
    executive_actions_output.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(concurrency)
    fetched = 0
    changed = 0
    votes = 0
    executive_actions = 0
    executive_actions_with_votes = 0
    failures: list[str] = []
    hearings_output = state / "sessions" / str(session_id) / "hearings"
    if include_hearings:
        hearings_output.mkdir(parents=True, exist_ok=True)
        atomic_write_json(hearings_output.parent / "source-features.json", {"hearings": True})

    async def fetch_one(bill: dict[str, Any]) -> None:
        nonlocal fetched, changed, votes, executive_actions, executive_actions_with_votes
        bill_key = bill_file_key(bill)
        hearing_did_change = False
        try:
            async with semaphore:
                vote_result, vote_did_change = await asyncio.to_thread(
                    client.fetch_votes,
                    session_id,
                    str(bill["id"]),
                )
                executive_action_result, executive_action_did_change = await asyncio.to_thread(
                    client.fetch_executive_actions,
                    session_id,
                    str(bill["id"]),
                )
                if include_hearings:
                    hearing_result, hearing_did_change = await asyncio.to_thread(client.fetch_hearings, session_id, str(bill["id"]))
                    if not isinstance(hearing_result, list):
                        raise ValueError("hearings response must be an array")
                    atomic_write_json(hearings_output / f"{bill_key}.json", hearing_result)
        except Exception as error:
            failures.append(f"{bill_key}: {error}")
            return
        if not isinstance(vote_result, list):
            failures.append(f"{bill_key}: votes response must be an array")
            return
        if not isinstance(executive_action_result, list):
            failures.append(f"{bill_key}: executive actions response must be an array")
            return
        atomic_write_json(votes_output / f"{bill_key}.json", vote_result)
        atomic_write_json(
            executive_actions_output / f"{bill_key}.json",
            executive_action_result,
        )
        fetched += 1
        changed += int(vote_did_change) + int(executive_action_did_change) + int(hearing_did_change)
        votes += len(vote_result)
        executive_actions += len(executive_action_result)
        executive_actions_with_votes += sum(
            1 for item in executive_action_result if item.get("legislatorVotes")
        )
        if fetched % 100 == 0 or fetched == len(bills):
            print(
                f"Votes: {fetched}/{len(bills)} bills; "
                f"{votes} floor vote records; "
                f"{executive_actions_with_votes} executive actions with votes",
                flush=True,
            )

    await asyncio.gather(*(fetch_one(bill) for bill in bills))
    if failures:
        preview = "\n".join(failures[:10])
        suffix = "" if len(failures) <= 10 else f"\n...and {len(failures) - 10} more"
        raise RuntimeError(
            f"vote acquisition failed for {len(failures)} of {len(bills)} bills:\n"
            f"{preview}{suffix}\n"
            "Successful bill files were still written; rerun the command to fill gaps."
        )
    return {
        "bills": fetched,
        "changed": changed,
        "votes": votes,
        "executiveActions": executive_actions,
        "executiveActionsWithVotes": executive_actions_with_votes,
    }


async def acquire_bulk_votes(*, state, session_id, bills, include_hearings=False, page_size=150, batch_size=100):
    from packages.interface.bulk import paged_search, group_records
    client = MontanaLegislatureClient(state / "http")
    identities = [bill["id"] for bill in bills]
    if any(type(identity) is not int for identity in identities) or len(set(identities)) != len(identities):
        raise ValueError("Bulk acquisition requires distinct integer bill IDs")
    groups = {kind: {identity: [] for identity in identities} for kind in ("votes", "executive-actions")}
    semaphore = asyncio.Semaphore(4)
    used_keys = set()
    def record_key(key):
        with client.cache._lock: used_keys.add(key)
    async def fetch(kind, batch):
        endpoint = "/bills/v1/votes/search" if kind == "votes" else "/committees/v1/executiveActions/search"
        payload = {"billIds": batch}
        if kind == "executive-actions": payload["sessionIds"] = [session_id]
        async with semaphore:
            records = await asyncio.to_thread(paged_search, client.cache, f"sessions/{session_id}/bulk/{kind}", client.API_ROOT + endpoint, payload, limit=page_size, record_key=record_key)
        return kind, group_records(records, batch, session_id, kind)
    tasks = [fetch(kind, sorted(identities)[start:start + batch_size])
             for start in range(0, len(identities), batch_size) for kind in groups]
    for kind, result in await asyncio.gather(*tasks): groups[kind].update(result)
    if include_hearings:
        records, _ = await asyncio.to_thread(client.cache.fetch_json, f"sessions/{session_id}/bulk/hearings",
            client.API_ROOT + f"/committees/v1/standingCommitteeMeetingBillHearings/findBySessionId?sessionId={session_id}")
        if not isinstance(records, list): raise ValueError("Session hearings must be an array")
        groups["hearings"] = group_records(records, identities, session_id, "hearings", session_feed=True)
    # Keep only the current complete query set; old immutable remote snapshots
    # retain their own cache objects independently.
    for kind in ("votes", "executive-actions"):
        client.cache.retain_keys(f"sessions/{session_id}/bulk/{kind}/", used_keys)
    # Validate every bulk response before replacing any per-bill stream files.
    changed = 0
    for bill in bills:
        for kind, records in groups.items():
            path = state / "sessions" / str(session_id) / kind / f"{bill_file_key(bill)}.json"
            value = records[bill["id"]]
            changed += int(not path.exists() or json.loads(path.read_text()) != value)
            atomic_write_json(path, value)
    if include_hearings:
        atomic_write_json(state / "sessions" / str(session_id) / "source-features.json", {"hearings": True})
    return {"bills": len(bills), "votes": sum(map(len, groups['votes'].values())),
            "executiveActions": sum(map(len, groups['executive-actions'].values())),
            "executiveActionsWithVotes": sum(bool(r.get('legislatorVotes')) for rows in groups['executive-actions'].values() for r in rows),
            "changed": changed, "mode": "bulk", "sourceRequests": client.cache.metrics['requests']}


async def main_async(arguments: argparse.Namespace) -> None:
    config = load_session_config(arguments.session_config)
    bills = load_bill_list(arguments.state, config.session_id)
    filters = parse_bill_filter(arguments.bill)
    if filters:
        bills = [bill for bill in bills if bill_file_key(bill) in filters]
    if arguments.limit:
        bills = bills[: arguments.limit]
    summary = await (acquire_bulk_votes if arguments.bulk else acquire_votes)(
        state=arguments.state,
        session_id=config.session_id,
        bills=bills,
        **({} if arguments.bulk else {"concurrency": arguments.concurrency}),
        include_hearings=arguments.include_hearings,
    )
    atomic_write_json(arguments.report, summary)
    print(
        "Vote acquisition complete: "
        f"{summary['votes']} floor vote records and "
        f"{summary['executiveActionsWithVotes']} executive actions with votes "
        f"for {summary['bills']} bills "
        f"({summary['changed']} changed streams)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Acquire Montana Legislature vote records")
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--bill", action="append", default=[])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--include-hearings", action="store_true")
    parser.add_argument("--bulk", action="store_true", help="Use validated paginated batch searches and session hearing feed")
    parser.add_argument("--report", type=Path, default=Path(__file__).resolve().parents[2] / ".artifacts/vote-acquisition-report.json")
    arguments = parser.parse_args()
    if arguments.concurrency < 1 or arguments.concurrency > 32:
        parser.error("--concurrency must be between 1 and 32")
    if arguments.limit is not None and arguments.limit < 1:
        parser.error("--limit must be positive")
    asyncio.run(main_async(arguments))


if __name__ == "__main__":
    main()
