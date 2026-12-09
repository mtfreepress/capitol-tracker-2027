from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Any

from packages.data.relationships import source_json, source_exists
from packages.data.release import canonical_json

from packages.interface.session import configured_input

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ACTIONS = ROOT / ".artifacts" / "generated" / "actions"
DEFAULT_BILLS = ROOT / ".artifacts" / "generated" / "bills" / "bills.json"
DEFAULT_ROSTER = configured_input("lawmakerRoster")
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "vote-analysis" / "lawmakers.json"
DEFAULT_REPORT = ROOT / ".artifacts" / "vote-analysis-parity.json"


def read_json(path: Path) -> Any:
    return source_json(path)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def lawmaker_key(name: str) -> str:
    return name.replace(" ", "-")


def bill_key(value: str | None) -> str:
    return (value or "").replace(" ", "-").upper()


def load_actions(path: Path = DEFAULT_ACTIONS) -> dict[str, list[dict[str, Any]]]:
    by_bill: dict[str, list[dict[str, Any]]] = {}
    for item in sorted(path.glob("*-actions.json")):
        actions = read_json(item)
        if isinstance(actions, list):
            by_bill[bill_key(item.name.removesuffix("-actions.json"))] = [
                action for action in actions if isinstance(action, dict)
            ]
    return by_bill


def vote_ballots(vote: dict[str, Any]) -> list[dict[str, Any]]:
    ballots = vote.get("votes")
    return ballots if isinstance(ballots, list) else []


def average(items: list[dict[str, Any]], field: str) -> float:
    if not items:
        return 0
    return sum(float(item.get(field) or 0) for item in items) / len(items)


def analyze_floor_votes(votes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    ballots_by_lawmaker: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for vote in votes:
        motion_passed = bool(vote.get("motionPassed"))
        gop_supported = bool(vote.get("gopSupported"))
        dem_supported = bool(vote.get("demSupported"))
        for ballot in vote_ballots(vote):
            name = ballot.get("name")
            if not isinstance(name, str):
                continue
            option = ballot.get("option")
            present = option in ("Y", "N")
            enriched = {
                **ballot,
                "voteOutcome": motion_passed,
                "lawmakerPresent": present,
                "lawmakerOnWinningSide": (
                    (option == "Y" and motion_passed)
                    or (option == "N" and not motion_passed)
                ),
                "lawmakerWithGopCaucus": (
                    (option == "Y" and gop_supported)
                    or (option == "N" and not gop_supported)
                ),
                "lawmakerWithDemCaucus": (
                    (option == "Y" and dem_supported)
                    or (option == "N" and not dem_supported)
                ),
            }
            ballots_by_lawmaker[name].append(enriched)

    summaries: dict[str, dict[str, Any]] = {}
    for name, ballots in ballots_by_lawmaker.items():
        present = [ballot for ballot in ballots if ballot.get("lawmakerPresent")]
        present_count = len(present)
        votes_on_winning_side = sum(1 for ballot in ballots if ballot.get("lawmakerOnWinningSide"))
        votes_with_gop = sum(1 for ballot in ballots if ballot.get("lawmakerWithGopCaucus"))
        votes_with_dem = sum(1 for ballot in ballots if ballot.get("lawmakerWithDemCaucus"))
        summaries[name] = {
            "name": name,
            "party": ballots[0].get("party"),
            "numVotesCast": len(ballots),
            "numVotesNotPresent": sum(1 for ballot in ballots if not ballot.get("lawmakerPresent")),
            "numVotesPresent": present_count,
            "votesOnWinningSide": votes_on_winning_side,
            "fractionVotesOnWinningSide": votes_on_winning_side / present_count if present_count else 0,
            "votesWithGopCaucus": votes_with_gop,
            "fractionVotesWithGopCaucus": votes_with_gop / present_count if present_count else 0,
            "votesWithDemCaucus": votes_with_dem,
            "fractionVotesWithDemCaucus": votes_with_dem / present_count if present_count else 0,
        }

    all_summaries = list(summaries.values())
    gops = [summary for summary in all_summaries if summary.get("party") == "R"]
    dems = [summary for summary in all_summaries if summary.get("party") == "D"]
    averages = {
        "averageAbsences": average(all_summaries, "numVotesNotPresent"),
        "averageVotesOnWinningSideGop": average(gops, "fractionVotesOnWinningSide"),
        "averageVotesOnWinningSideDem": average(dems, "fractionVotesOnWinningSide"),
        "averageVotesWithGopCaucusGop": average(gops, "fractionVotesWithGopCaucus"),
        "averageVotesWithGopCaucusDem": average(dems, "fractionVotesWithGopCaucus"),
        "averageVotesWithDemCaucusGop": average(gops, "fractionVotesWithDemCaucus"),
        "averageVotesWithDemCaucusDem": average(dems, "fractionVotesWithDemCaucus"),
    }
    return {name: {**summary, **averages} for name, summary in summaries.items()}


def empty_voting_summary(name: str, party: str | None, averages: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "name": name,
        "party": party,
        "numVotesCast": 0,
        "numVotesNotPresent": 0,
        "numVotesPresent": 0,
        "votesOnWinningSide": 0,
        "fractionVotesOnWinningSide": 0,
        "votesWithGopCaucus": 0,
        "fractionVotesWithGopCaucus": 0,
        "votesWithDemCaucus": 0,
        "fractionVotesWithDemCaucus": 0,
        # The chamber sample also contains one member's identity and totals.
        # Only aggregate fields belong in another member's empty summary.
        **{field: value for field, value in (averages or {}).items() if field.startswith("average")},
    }


def floor_votes_by_chamber(actions_by_bill: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for actions in actions_by_bill.values():
        for action in actions:
            vote = action.get("vote")
            if not isinstance(vote, dict):
                continue
            if vote.get("voteLocation") != "floor" and vote.get("type") != "floor":
                continue
            chamber = vote.get("voteChamber")
            if isinstance(chamber, str):
                grouped[chamber].append(vote)
    return dict(grouped)


def last_vote_for_lawmaker(actions: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    matches: list[dict[str, Any]] = []
    for action in actions:
        vote = action.get("vote")
        if not isinstance(vote, dict):
            continue
        if any(ballot.get("name") == name for ballot in vote_ballots(vote)):
            matches.append(vote)
    return matches[-1] if matches else None


def key_bill_votes(
    *,
    name: str,
    bills: list[dict[str, Any]],
    actions_by_bill: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    votes: list[dict[str, Any]] = []
    for bill in bills:
        if not bill.get("isMajorBill"):
            continue
        identifier = bill.get("identifier")
        key = bill.get("key")
        if not isinstance(key, str):
            continue
        last_vote = last_vote_for_lawmaker(actions_by_bill.get(bill_key(key), []), name)
        if not last_vote:
            continue
        ballot = next(
            (item for item in vote_ballots(last_vote) if item.get("name") == name),
            None,
        )
        if not ballot:
            continue
        item = {
            "identifier": identifier,
            "key": key,
            "title": bill.get("title"),
            "lawmakerVote": ballot.get("option"),
            "voteData": {
                field: value
                for field, value in last_vote.items()
                if field not in {"votes", "action", "motion", "voteUrl"} and value is not None
            },
        }
        if bill.get("explanation") is not None:
            item["explanation"] = bill.get("explanation")
        votes.append(item)
    return votes


def build_vote_analysis(
    *,
    roster_path: Path = DEFAULT_ROSTER,
    bills_path: Path = DEFAULT_BILLS,
    actions_path: Path = DEFAULT_ACTIONS,
) -> dict[str, dict[str, Any]]:
    roster = read_json(roster_path)
    bills = read_json(bills_path) if bills_path.exists() else []
    actions_by_bill = load_actions(actions_path)
    floor_votes = floor_votes_by_chamber(actions_by_bill)
    summaries_by_chamber = {
        chamber: analyze_floor_votes(votes)
        for chamber, votes in floor_votes.items()
    }
    chamber_averages = {
        chamber: next(iter(summaries.values()), {})
        for chamber, summaries in summaries_by_chamber.items()
    }

    output: dict[str, dict[str, Any]] = {}
    for record in roster:
        if not isinstance(record, dict):
            continue
        name = record.get("name")
        if not isinstance(name, str):
            continue
        district = str(record.get("district") or "")
        chamber = "senate" if district.startswith("SD") else "house"
        summary = summaries_by_chamber.get(chamber, {}).get(name)
        if summary is None:
            summary = empty_voting_summary(name, record.get("party"), chamber_averages.get(chamber))
        output[lawmaker_key(name)] = {
            "votingSummary": summary,
            "keyBillVotes": key_bill_votes(name=name, bills=bills, actions_by_bill=actions_by_bill),
        }
    return output


def compare_vote_analysis(
    generated: dict[str, dict[str, Any]],
    legacy_path: Path | None = None,
) -> dict[str, Any]:
    legacy = read_json(legacy_path) if legacy_path is not None and legacy_path.exists() else []
    legacy_by_key = {item.get("key"): item for item in legacy if isinstance(item, dict)}
    fields = ("votingSummary", "keyBillVotes")
    field_matches = collections.Counter()
    field_mismatches = collections.Counter()
    examples: list[dict[str, Any]] = []
    compared = 0
    for key, generated_fields in generated.items():
        old = legacy_by_key.get(key)
        if not old:
            examples.append({"key": key, "field": "missingLegacyLawmaker"})
            continue
        compared += 1
        for field in fields:
            if generated_fields.get(field) == old.get(field):
                field_matches[field] += 1
            else:
                field_mismatches[field] += 1
                if len(examples) < 25:
                    examples.append(
                        {
                            "key": key,
                            "field": field,
                            "generated": generated_fields.get(field),
                            "legacy": old.get(field),
                        }
                    )
    return {
        "counts": {
            "generatedLawmakers": len(generated),
            "legacyLawmakers": len(legacy_by_key),
            "lawmakersCompared": compared,
            "missingLegacyLawmakers": len(generated) - compared,
            "lawmakersWithKeyBillVotes": sum(1 for item in generated.values() if item.get("keyBillVotes")),
        },
        "fieldMatches": {field: field_matches[field] for field in fields},
        "fieldMismatches": {field: field_mismatches[field] for field in fields},
        "examples": examples,
    }


def build_generated_vote_analysis(
    *,
    roster_path: Path = DEFAULT_ROSTER,
    bills_path: Path = DEFAULT_BILLS,
    actions_path: Path = DEFAULT_ACTIONS,
    legacy_path: Path | None = None,
    output: Path = DEFAULT_OUTPUT,
    report: Path = DEFAULT_REPORT,
) -> dict[str, Any]:
    analysis = build_vote_analysis(
        roster_path=roster_path,
        bills_path=bills_path,
        actions_path=actions_path,
    )
    comparison = compare_vote_analysis(analysis, legacy_path)
    write_json(output, analysis)
    comparison["comparisonEnabled"] = legacy_path is not None
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived lawmaker vote analysis")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER)
    parser.add_argument("--bills", type=Path, default=DEFAULT_BILLS)
    parser.add_argument("--actions", type=Path, default=DEFAULT_ACTIONS)
    parser.add_argument("--legacy", type=Path, help="Optional archived data for comparison only")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    arguments = parser.parse_args()
    summary = build_generated_vote_analysis(
        roster_path=arguments.roster,
        bills_path=arguments.bills,
        actions_path=arguments.actions,
        legacy_path=arguments.legacy,
        output=arguments.output,
        report=arguments.report,
    )
    counts = summary["counts"]
    print(
        "Generated vote analysis: "
        f"{counts['generatedLawmakers']} lawmakers; "
        f"{counts['lawmakersWithKeyBillVotes']} with key-bill votes"
    )
    print(f"Vote analysis parity report: {arguments.report}")


if __name__ == "__main__":
    main()
