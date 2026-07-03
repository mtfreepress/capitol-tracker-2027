from __future__ import annotations

import argparse
import collections
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from packages.data.generated_bills import read_yaml
from packages.data.generated_committees import DEFAULT_OUTPUT as DEFAULT_GENERATED_COMMITTEES_DIR
from packages.data.release import canonical_json
from packages.data.legacy.bundle.config.overrides import LAWMAKER_REPLACEMENTS

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROSTER = ROOT / "inputs" / "lawmakers" / "legislator-roster-2025.json"
DEFAULT_DISTRICTS = ROOT / "inputs" / "districts" / "districts-2025.json"
DEFAULT_ANNOTATIONS = ROOT / "inputs" / "annotations" / "lawmakers"
DEFAULT_GENERATED_BILLS = ROOT / ".artifacts" / "generated" / "bills" / "bills.json"
DEFAULT_GENERATED_ARTICLES = ROOT / ".artifacts" / "generated" / "pages" / "articles.json"
DEFAULT_GENERATED_COMMITTEES = DEFAULT_GENERATED_COMMITTEES_DIR / "committees.json"
DEFAULT_GENERATED_VOTE_ANALYSIS = ROOT / ".artifacts" / "generated" / "vote-analysis" / "lawmakers.json"
DEFAULT_LEGACY = ROOT / "src" / "data" / "lawmakers.json"
DEFAULT_OUTPUT = ROOT / ".artifacts" / "generated" / "lawmakers"
DEFAULT_REPORT = ROOT / ".artifacts" / "lawmaker-parity.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def lawmaker_key(name: str) -> str:
    return name.replace(" ", "-")


def annotation_slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def district_number(district: str | None) -> int | None:
    if not district:
        return None
    digits = "".join(character for character in district if character.isdigit())
    return int(digits) if digits else None


def district_record(district: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "last_election": district.get("last_election") if district else None,
        "pri_elex": district.get("pri_elex") if district else None,
        "gen_elex": district.get("gen_elex") if district else None,
        "replacementNote": replacement_note(district.get("key") if district else None),
    }


def replacement_note(district_key: str | None) -> str | None:
    replacement = next(
        (item for item in LAWMAKER_REPLACEMENTS if item.get("district") == district_key),
        None,
    )
    return replacement.get("note") if replacement else None


def display_role(value: str | None) -> str:
    return {
        "chair": "Chair",
        "vice-chair": "Vice Chair",
        "vice chair": "Vice Chair",
        "member": "Member",
    }.get((value or "member").lower(), (value or "Member").title())


def annotation_text(value: Any) -> Any:
    if isinstance(value, str) and not value.strip():
        return ""
    return value


def load_annotations(path: Path = DEFAULT_ANNOTATIONS) -> dict[str, dict[str, Any]]:
    annotations: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return annotations
    for item in sorted(path.glob("*.yml")):
        data = read_yaml(item) or {}
        if isinstance(data, dict):
            slug = data.get("slug") or item.stem
            annotations[str(slug)] = data
    return annotations


def load_articles_by_lawmaker(path: Path = DEFAULT_GENERATED_ARTICLES) -> dict[str, list[dict[str, Any]]]:
    if not path.exists():
        return {}
    articles = read_json(path)
    by_lawmaker: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    if not isinstance(articles, list):
        return {}
    for article in articles:
        if not isinstance(article, dict):
            continue
        for tag in article.get("lawmakerTags") or []:
            if isinstance(tag, str):
                by_lawmaker[tag].append(article)
    return dict(by_lawmaker)


def committee_lookup(path: Path = DEFAULT_GENERATED_COMMITTEES) -> tuple[dict[str, dict[str, Any]], list[str]]:
    committees = read_json(path) if path.exists() else []
    by_key = {committee["key"]: committee for committee in committees if isinstance(committee, dict)}
    order = [committee["key"] for committee in committees if isinstance(committee, dict)]
    return by_key, order


def lawmaker_committees(
    assignments: list[dict[str, Any]],
    *,
    committees_by_key: dict[str, dict[str, Any]],
    committee_order: list[str],
) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    for assignment in assignments:
        key = assignment.get("committee")
        committee = committees_by_key.get(key)
        if not committee:
            continue
        merged.append(
            {
                "key": key,
                "displayName": committee["name"],
                "role": display_role(assignment.get("role")),
            }
        )
    return sorted(
        merged,
        key=lambda item: (
            committee_order.index(item["key"])
            if item["key"] in committee_order
            else len(committee_order),
            item["displayName"],
        ),
    )


def sponsored_bill_summary(bill: dict[str, Any], sponsor: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": bill.get("key"),
        "identifier": bill.get("identifier"),
        "title": bill.get("title"),
        "chamber": bill.get("chamber"),
        "status": bill.get("status"),
        "progress": bill.get("progress"),
        "label": bill.get("label"),
        "textUrl": bill.get("textUrl"),
        "fiscalNoteUrl": bill.get("fiscalNoteUrl"),
        "legalNoteUrl": bill.get("legalNoteUrl"),
        "numArticles": len(bill.get("articles") or []),
        "sponsor": sponsor,
    }


def bills_by_sponsor(path: Path = DEFAULT_GENERATED_BILLS) -> dict[str, list[dict[str, Any]]]:
    bills = read_json(path) if path.exists() else []
    grouped: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for bill in bills:
        if not isinstance(bill, dict):
            continue
        sponsor = bill.get("sponsor") or {}
        name = sponsor.get("name")
        if isinstance(name, str):
            grouped[name].append(bill)
    return {
        name: sorted(items, key=lambda bill: bill.get("identifier") or "")
        for name, items in grouped.items()
    }


def load_vote_analysis(path: Path = DEFAULT_GENERATED_VOTE_ANALYSIS) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    data = read_json(path)
    return data if isinstance(data, dict) else {}


def build_lawmaker(
    record: dict[str, Any],
    *,
    districts_by_key: dict[str, dict[str, Any]],
    annotations: dict[str, dict[str, Any]],
    articles_by_lawmaker: dict[str, list[dict[str, Any]]],
    committees_by_key: dict[str, dict[str, Any]],
    committee_order: list[str],
    sponsored_bills_by_name: dict[str, list[dict[str, Any]]],
    vote_analysis_by_key: dict[str, dict[str, Any]],
    legacy_by_key: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    name = record["name"]
    key = lawmaker_key(name)
    district_key = record.get("district")
    district = districts_by_key.get(district_key)
    chamber = "senate" if str(district_key).startswith("SD") else "house"
    annotation = annotations.get(annotation_slug(name), {})
    summary = {
        "name": name,
        "lastName": record.get("last_name"),
        "party": record.get("party"),
        "locale": record.get("locale"),
        "district": district_key,
    }
    legacy = legacy_by_key.get(key, {})
    vote_analysis = vote_analysis_by_key.get(key, {})
    has_vote_analysis = key in vote_analysis_by_key
    return {
        "key": key,
        "name": name,
        "lastName": record.get("last_name"),
        "locale": record.get("locale"),
        "isActive": record.get("active") is not False,
        "district": district_key,
        "districtElexHistory": district_record(district),
        "districtNum": district_number(district_key),
        "districtLocale": district.get("locale_description") if district else None,
        "chamber": chamber,
        "title": "Sen." if chamber == "senate" else "Rep.",
        "fullTitle": "Senator" if chamber == "senate" else "Representative",
        "party": record.get("party"),
        "phone": record.get("phone"),
        "email": record.get("email"),
        "committees": lawmaker_committees(
            record.get("committees") or [],
            committees_by_key=committees_by_key,
            committee_order=committee_order,
        ),
        "leadershipTitle": annotation_text(annotation.get("leadershipRole")),
        "legislativeHistory": [
            {"year": session.get("year"), "chamber": session.get("chamber")}
            for session in record.get("sessions") or []
        ],
        "articles": articles_by_lawmaker.get(name, []),
        "lawmakerPageText": annotation_text(annotation.get("lawmakerPageText")),
        "imageSlug": str(record.get("image_path") or "").replace("portraits/", "").lower(),
        "sponsoredBills": [
            sponsored_bill_summary(bill, summary)
            for bill in sponsored_bills_by_name.get(name, [])
        ],
        "votingSummary": (
            vote_analysis.get("votingSummary")
            if has_vote_analysis
            else legacy.get("votingSummary")
        ),
        "keyBillVotes": (
            vote_analysis.get("keyBillVotes", [])
            if has_vote_analysis
            else legacy.get("keyBillVotes") or []
        ),
    }


def compare_lawmakers(
    *,
    generated: list[dict[str, Any]],
    legacy_path: Path = DEFAULT_LEGACY,
) -> dict[str, Any]:
    legacy = read_json(legacy_path) if legacy_path.exists() else []
    legacy_by_key = {lawmaker.get("key"): lawmaker for lawmaker in legacy if isinstance(lawmaker, dict)}
    fields = (
        "name",
        "lastName",
        "locale",
        "isActive",
        "district",
        "districtNum",
        "districtLocale",
        "chamber",
        "title",
        "fullTitle",
        "party",
        "phone",
        "email",
        "committees",
        "leadershipTitle",
        "legislativeHistory",
        "articles",
        "lawmakerPageText",
        "imageSlug",
        "sponsoredBills",
        "votingSummary",
        "keyBillVotes",
    )
    compared = 0
    field_matches = collections.Counter()
    field_mismatches = collections.Counter()
    examples: list[dict[str, Any]] = []
    for lawmaker in generated:
        key = lawmaker["key"]
        old = legacy_by_key.get(key)
        if not old:
            examples.append({"key": key, "field": "missingLegacyLawmaker"})
            continue
        compared += 1
        for field in fields:
            if lawmaker.get(field) == old.get(field):
                field_matches[field] += 1
            else:
                field_mismatches[field] += 1
                if len(examples) < 25:
                    examples.append(
                        {
                            "key": key,
                            "field": field,
                            "generated": lawmaker.get(field),
                            "legacy": old.get(field),
                        }
                    )
    return {
        "counts": {
            "generatedLawmakers": len(generated),
            "legacyLawmakers": len(legacy_by_key),
            "lawmakersCompared": compared,
            "missingLegacyLawmakers": len(generated) - compared,
        },
        "fieldMatches": {field: field_matches[field] for field in fields},
        "fieldMismatches": {field: field_mismatches[field] for field in fields},
        "examples": examples,
    }


def build_generated_lawmakers(
    *,
    roster_path: Path = DEFAULT_ROSTER,
    districts_path: Path = DEFAULT_DISTRICTS,
    annotations_path: Path = DEFAULT_ANNOTATIONS,
    generated_articles: Path = DEFAULT_GENERATED_ARTICLES,
    generated_bills: Path = DEFAULT_GENERATED_BILLS,
    generated_committees: Path = DEFAULT_GENERATED_COMMITTEES,
    generated_vote_analysis: Path = DEFAULT_GENERATED_VOTE_ANALYSIS,
    legacy_path: Path = DEFAULT_LEGACY,
    output: Path = DEFAULT_OUTPUT,
    report: Path = DEFAULT_REPORT,
) -> dict[str, Any]:
    roster = read_json(roster_path)
    districts_by_key = {district["key"]: district for district in read_json(districts_path)}
    annotations = load_annotations(annotations_path)
    articles_by_lawmaker = load_articles_by_lawmaker(generated_articles)
    committees_by_key, committee_order = committee_lookup(generated_committees)
    sponsored_bills_by_name = bills_by_sponsor(generated_bills)
    vote_analysis_by_key = load_vote_analysis(generated_vote_analysis)
    legacy = read_json(legacy_path) if legacy_path.exists() else []
    legacy_by_key = {lawmaker.get("key"): lawmaker for lawmaker in legacy if isinstance(lawmaker, dict)}
    lawmakers = [
        build_lawmaker(
            record,
            districts_by_key=districts_by_key,
            annotations=annotations,
            articles_by_lawmaker=articles_by_lawmaker,
            committees_by_key=committees_by_key,
            committee_order=committee_order,
            sponsored_bills_by_name=sponsored_bills_by_name,
            vote_analysis_by_key=vote_analysis_by_key,
            legacy_by_key=legacy_by_key,
        )
        for record in roster
    ]
    comparison = compare_lawmakers(generated=lawmakers, legacy_path=legacy_path)

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".generated-lawmakers-", dir=output.parent))
    try:
        write_json(temporary / "lawmakers.json", lawmakers)
        shutil.rmtree(output, ignore_errors=True)
        temporary.replace(output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    write_json(report, comparison)
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Build source-derived lawmaker collection preview")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER)
    parser.add_argument("--districts", type=Path, default=DEFAULT_DISTRICTS)
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--generated-articles", type=Path, default=DEFAULT_GENERATED_ARTICLES)
    parser.add_argument("--generated-bills", type=Path, default=DEFAULT_GENERATED_BILLS)
    parser.add_argument("--generated-committees", type=Path, default=DEFAULT_GENERATED_COMMITTEES)
    parser.add_argument("--generated-vote-analysis", type=Path, default=DEFAULT_GENERATED_VOTE_ANALYSIS)
    parser.add_argument("--legacy", type=Path, default=DEFAULT_LEGACY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    arguments = parser.parse_args()
    summary = build_generated_lawmakers(
        roster_path=arguments.roster,
        districts_path=arguments.districts,
        annotations_path=arguments.annotations,
        generated_articles=arguments.generated_articles,
        generated_bills=arguments.generated_bills,
        generated_committees=arguments.generated_committees,
        generated_vote_analysis=arguments.generated_vote_analysis,
        legacy_path=arguments.legacy,
        output=arguments.output,
        report=arguments.report,
    )
    counts = summary["counts"]
    exact_fields = sum(1 for value in summary["fieldMismatches"].values() if value == 0)
    print(
        "Generated lawmaker preview: "
        f"{counts['generatedLawmakers']} lawmakers; "
        f"{exact_fields}/{len(summary['fieldMismatches'])} fields match legacy exactly"
    )
    print(f"Lawmaker parity report: {arguments.report}")


if __name__ == "__main__":
    main()
