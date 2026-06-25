from bundle.config.overrides import LAWMAKER_REPLACEMENTS
from bundle.config.committees import EXCLUDE_COMMITTEES
from bundle.functions import (
    lawmaker_key,
    bill_key,
    standardize_lawmaker_name,
    get_lawmaker_summary,
    get_lawmaker_locale,
    is_lawmaker_active,
    capitalize,
    get_committee_data_by_key,
    get_committee_display_order,
)


class Lawmaker:
    def __init__(self, lawmaker, district, annotation, articles):
        name = lawmaker.get('name')
        last_name = lawmaker.get('last_name')
        party = lawmaker.get('party')
        phone = lawmaker.get('phone')
        email = lawmaker.get('email')
        committees = lawmaker.get('committees') or []
        image_path = lawmaker.get('image_path') or ''
        sessions = lawmaker.get('sessions') or []

        leadership_role = annotation.get('leadershipRole')
        lawmaker_page_text = annotation.get('lawmakerPageText')

        standard_name = standardize_lawmaker_name(name)
        self.name = standard_name
        self.summary = get_lawmaker_summary(standard_name)

        district_key = district.get('key') if district else None

        self.data = {
            'key': lawmaker_key(standard_name),
            'name': standard_name,
            'lastName': last_name,
            'locale': get_lawmaker_locale(standard_name),
            'isActive': is_lawmaker_active(standard_name),
            'district': district_key,
            'districtElexHistory': {
                'last_election': district.get('last_election') if district else None,
                'pri_elex': district.get('pri_elex') if district else None,
                'gen_elex': district.get('gen_elex') if district else None,
                'replacementNote': self._look_for_replacement_note(district_key),
            },
            'districtNum': int(district_key.replace('HD ', '').replace('SD ', '')) if district_key else None,
            'districtLocale': district.get('locale_description') if district else None,

            'chamber': 'senate' if (district_key or '')[0] == 'S' else 'house',
            'title': 'Sen.' if (district_key or '')[0] == 'S' else 'Rep.',
            'fullTitle': 'Senator' if (district_key or '')[0] == 'S' else 'Representative',
            'party': party,
            'phone': phone,
            'email': email,
            'committees': self._merge_committee_data_to_assignments(committees, get_committee_display_order()),
            'leadershipTitle': leadership_role,

            'legislativeHistory': [{'year': s.get('year'), 'chamber': s.get('chamber')} for s in sessions],

            'articles': articles,

            'lawmakerPageText': lawmaker_page_text,

            'imageSlug': image_path.replace('portraits/', '').lower(),
        }

        self.sponsored_bills = []
        self.voting_summary = None
        self.key_bill_votes = []

    def _look_for_replacement_note(self, district_key):
        replacement = next((d for d in LAWMAKER_REPLACEMENTS if d['district'] == district_key), None)
        return replacement['note'] if replacement else None

    def _merge_committee_data_to_assignments(self, committee_assignments, committee_display_order):
        merged = []
        for assignment in committee_assignments:
            committee = get_committee_data_by_key(assignment.get('committee'))
            if not committee:
                continue
            merged.append({
                'key': committee['committeeKey'],
                'displayName': committee['displayName'],
                'role': capitalize(assignment.get('role') or ''),
            })
        merged.sort(key=lambda x: (
            committee_display_order.index(x['key'])
            if x['key'] in committee_display_order else len(committee_display_order)
        ))
        return [d for d in merged if d['displayName'] not in EXCLUDE_COMMITTEES]

    def add_sponsored_bills(self, sponsored_bills):
        self.sponsored_bills = []
        for bill_obj in sponsored_bills:
            bd = bill_obj.data
            self.sponsored_bills.append({
                'key': bd.get('key'),
                'identifier': bd.get('identifier'),
                'title': bd.get('title'),
                'chamber': bd.get('chamber'),
                'status': bd.get('status'),
                'progress': bd.get('progress'),
                'label': bd.get('label'),
                'textUrl': bd.get('textUrl'),
                'fiscalNoteUrl': bd.get('fiscalNoteUrl'),
                'legalNoteUrl': bd.get('legalNoteUrl'),
                'numArticles': len(bd.get('articles') or []),
                'sponsor': self.summary,
            })

    def add_key_bill_votes(self, name, key_bills):
        key_bill_votes = []
        for bill in key_bills:
            last_vote = bill.get_last_vote_involving_lawmaker(name)
            if last_vote is None:
                continue
            bd = bill.data
            lawmaker_vote_option = next(
                (v['option'] for v in last_vote.votes if v.get('name') == name), None
            )
            key_bill_votes.append({
                'identifier': bd.get('identifier'),
                'key': bd.get('key'),
                'title': bd.get('title'),
                'explanation': bd.get('explanation'),
                'lawmakerVote': lawmaker_vote_option,
                'voteData': last_vote.data,
            })
        self.key_bill_votes = key_bill_votes

    def export_merged(self):
        return {
            **self.data,
            'sponsoredBills': self.sponsored_bills or [],
            'votingSummary': self.voting_summary,
            'keyBillVotes': self.key_bill_votes or [],
        }
