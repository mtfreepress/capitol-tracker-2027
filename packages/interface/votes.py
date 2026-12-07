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


async def main_async(arguments: argparse.Namespace) -> None:
    config = load_session_config(arguments.session_config)
    bills = load_bill_list(arguments.state, config.session_id)
    filters = parse_bill_filter(arguments.bill)
    if filters:
        bills = [bill for bill in bills if bill_file_key(bill) in filters]
    if arguments.limit:
        bills = bills[: arguments.limit]
    summary = await acquire_votes(
        state=arguments.state,
        session_id=config.session_id,
        bills=bills,
        concurrency=arguments.concurrency,
        include_hearings=arguments.include_hearings,
    )
    print(
        "Vote acquisition complete: "
        f"{summary['votes']} floor vote records and "
        f"{summary['executiveActionsWithVotes']} executive actions with votes "
        f"for {summary['bills']} bills "
        f"({summary['changed']} changed cache entries)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Acquire Montana Legislature vote records")
    parser.add_argument("--session-config", type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--bill", action="append", default=[])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--include-hearings", action="store_true")
    arguments = parser.parse_args()
    if arguments.concurrency < 1 or arguments.concurrency > 32:
        parser.error("--concurrency must be between 1 and 32")
    if arguments.limit is not None and arguments.limit < 1:
        parser.error("--limit must be positive")
    asyncio.run(main_async(arguments))


if __name__ == "__main__":
    main()
