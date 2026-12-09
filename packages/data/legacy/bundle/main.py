import os
import re
from datetime import datetime

from bundle.utils import (
    collect_jsons, get_json, get_yaml, collect_yamls, get_text,
    write_json,
)
from bundle.models.lawmaker import Lawmaker
from bundle.models.bill import Bill
from bundle.models.article import Article
from bundle.models.voting_analysis import VotingAnalysis
from bundle.models.calendar_page import CalendarPage
from bundle.models.house_page import HousePage
from bundle.models.senate_page import SenatePage
from bundle.models.governor_page import GovernorPage


def normalize_bill_key(key):
    return re.sub(r'[\s\-]', '', key).lower()


def main():
    update_time = datetime.now()

    print('\n### Loading inputs')

    # Inputs from official bill tracking system (Python-processed)
    bills_raw = collect_jsons('./process/cleaned/bills-2/*-data.json')
    actions_raw = collect_jsons('./process/cleaned/actions-2/*-actions.json')

    # Flatten if each file contains an array
    if actions_raw and isinstance(actions_raw[0], list):
        actions_flat = [item for sublist in actions_raw for item in sublist]
    else:
        actions_flat = actions_raw

    actions_flat.sort(key=lambda a: a.get('bill', ''))

    districts_raw = get_json('./js-inputs/districts/districts-2025.json')
    lawmakers_raw = get_json('./js-inputs/lawmakers/legislator-roster-2025.json')

    # Legislative article list from Montana Free Press CMS
    articles_raw = get_json('./js-inputs/coverage/articles.json')

    # Annotations from YAML files
    bill_annotations = collect_yamls('./js-inputs/annotations/bills/*.yml')
    lawmaker_annotations = collect_yamls('./js-inputs/annotations/lawmakers/*.yml')
    process_notes = get_yaml('./js-inputs/annotations/process-notes.yml')

    # Text content
    home_page_topper = get_text('./js-inputs/annotations/pages/home.md')
    house_page_topper = get_text('./js-inputs/annotations/pages/house.md')
    senate_page_topper = get_text('./js-inputs/annotations/pages/senate.md')
    governor_page_topper = get_text('./js-inputs/annotations/pages/governor.md')
    participation_page_content = get_text('./js-inputs/annotations/pages/participation.md')
    contact_us_component_text = get_text('./js-inputs/annotations/components/about.md')

    print('### Bundling tracker data')

    # Articles
    articles = [Article(article=a).export() for a in articles_raw]

    # Lawmakers (constructed before bills so they can receive bill-dependent data later)
    lawmakers = [
        Lawmaker(
            lawmaker=lawmaker,
            district=next((d for d in districts_raw if d.get('key') == lawmaker.get('district')), None),
            annotation=next(
                (a for a in lawmaker_annotations
                 if a.get('slug') == lawmaker.get('name', '').replace(' ', '-').lower()),
                {}
            ),
            articles=[a for a in articles if lawmaker.get('name') in a.get('lawmakerTags', [])],
        )
        for lawmaker in lawmakers_raw
    ]

    # Bills
    bills = [
        Bill(
            bill=bill,
            actions=[a for a in actions_flat if a.get('bill') == bill.get('key')],
            votes=[
                a['vote'] for a in actions_flat
                if a.get('vote') and a['vote'].get('bill') == bill.get('key')
            ],
            annotation=next(
                (a for a in bill_annotations
                 if a.get('identifier') and normalize_bill_key(a['identifier']) == normalize_bill_key(bill.get('key', ''))),
                {}
            ),
            articles=[a for a in articles if bill.get('key') in a.get('billTags', [])],
        )
        for bill in bills_raw
    ]

    # Vote data for floor analysis
    votes = [v for bill in bills for v in bill.export_vote_data()]

    house_floor_votes = [
        v for bill in bills for a in bill.actions
        if a.vote and a.vote.data.get('voteLocation') == 'floor' and a.vote.data.get('voteChamber') == 'house'
        for v in [a.vote]
    ]
    senate_floor_votes = [
        v for bill in bills for a in bill.actions
        if a.vote and a.vote.data.get('voteLocation') == 'floor' and a.vote.data.get('voteChamber') == 'senate'
        for v in [a.vote]
    ]

    if house_floor_votes:
        house_floor_vote_analysis = VotingAnalysis(house_floor_votes)
    else:
        house_floor_vote_analysis = None

    if senate_floor_votes:
        senate_floor_vote_analysis = VotingAnalysis(senate_floor_votes)
    else:
        senate_floor_vote_analysis = None

    # Calculations that need both lawmakers and bills populated
    for lawmaker in lawmakers:
        lawmaker.add_sponsored_bills(
            sponsored_bills=[bill for bill in bills if bill.sponsor == lawmaker.name]
        )
        lawmaker.add_key_bill_votes(
            name=lawmaker.name,
            key_bills=[bill for bill in bills if bill.data.get('isMajorBill')],
        )
        if lawmaker.data.get('chamber') == 'house' and house_floor_vote_analysis:
            lawmaker.voting_summary = house_floor_vote_analysis.get_lawmaker_stats(lawmaker.name)
        elif lawmaker.data.get('chamber') == 'senate' and senate_floor_vote_analysis:
            lawmaker.voting_summary = senate_floor_vote_analysis.get_lawmaker_stats(lawmaker.name)

    # Calendar
    all_actions = [action for bill in bills for action in bill.actions]
    calendar_output = CalendarPage(
        actions=all_actions,
        update_time=update_time,
    ).export()

    for bill in bills:
        bill.data['isOnCalendar'] = bill.data['identifier'] in calendar_output.get('billsOnCalendar', [])

    # Manual handling for house blast motions (55-vote constitutional majority requirement)
    for bill in bills:
        for action in bill.actions:
            action_data = action.data
            if (
                action.vote
                and action_data.get('billHolder') == 'house'
                and action_data.get('description') == 'Taken from Committee; Placed on 2nd Reading'
                and action.vote.data.get('count', {}).get('Y', 0) < 55
            ):
                action.vote.data['motionPassed'] = False

    # Key bill category list
    category_keys = list(dict.fromkeys(
        a.get('category') for a in bill_annotations
        if a.get('category') not in (None, '')
    ))
    key_bill_category_list = []
    for category in category_keys:
        match = next((a for a in bill_annotations if a.get('category') == category), None)
        if match:
            key_bill_category_list.append({
                'category': category,
                'description': match.get('categoryDescription'),
                'order': match.get('categoryOrder'),
                'show': match.get('showCategory'),
            })

    header_output = {'updateTime': update_time.isoformat()}

    governor_articles = [a for a in articles if 'Greg Gianforte' in a.get('governorTags', [])]

    house_page_output = HousePage(text=house_page_topper, lawmakers=lawmakers).export()
    senate_page_output = SenatePage(text=senate_page_topper, lawmakers=lawmakers).export()
    governor_page_output = GovernorPage(text=governor_page_topper, articles=governor_articles).export()
    contact_component_output = {'text': contact_us_component_text}

    print('### Writing outputs')

    bills_output = [b.export_bill_data_only() for b in bills]
    actions_output = [
        {
            'bill': b.data['identifier'],
            'actions': b.export_action_data_with_votes(),
        }
        for b in bills
    ]

    # Write per-bill action files
    os.makedirs('./output/data/bills', exist_ok=True)
    for bill_actions in actions_output:
        safe_bill_id = bill_actions['bill'].replace(' ', '-')
        write_json(f"./output/data/bills/{safe_bill_id}-actions.json", bill_actions['actions'])

    write_json('./output/data/bills.json', bills_output)

    lawmaker_output = [l.export_merged() for l in lawmakers]
    write_json('./output/data/lawmakers.json', lawmaker_output)

    write_json('./output/data/header.json', header_output)
    write_json('./output/data/articles.json', articles)
    write_json('./output/data/process-annotations.json', process_notes)
    write_json('./output/data/bill-categories.json', key_bill_category_list)
    write_json('./output/data/calendar.json', calendar_output)
    write_json('./output/data/contact.json', contact_component_output)
    write_json('./output/data/house.json', house_page_output)
    write_json('./output/data/senate.json', senate_page_output)
    write_json('./output/data/governor.json', governor_page_output)

    print('### Done')


if __name__ == '__main__':
    main()
