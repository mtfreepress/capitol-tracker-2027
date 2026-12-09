import re

from bundle.models.vote import Vote
from bundle.functions import standardize_date, standardize_commitee_names
from bundle.config.procedure import ACTIONS


class Action:
    def __init__(self, action, bill_vote_majority_required, bill_starting_chamber):
        action_id = action.get('id')
        bill = action.get('bill')
        date = action.get('date')
        committee_hearing_time = action.get('committeeHearingTime')
        committee = action.get('committee')
        recordings = action.get('recordings')
        transcript_url = action.get('transcriptUrl')
        vote_data = action.get('vote')

        raw_desc = action.get('description', '')
        cleaned_description = re.sub(r'\((C|LC|H|S)\) ', '', raw_desc).replace('&nbsp', '')

        action_flags = self._get_action_flags(cleaned_description)
        bill_holder = self._determine_bill_holder(
            action_id, action.get('possession'), cleaned_description, action_flags
        )

        self.vote = Vote(
            vote=vote_data,
            vote_location='committee' if action_flags.get('committeeAction') else 'floor',
            bill_vote_majority_required=bill_vote_majority_required,
            bill_starting_chamber=bill_starting_chamber,
        ) if vote_data else None

        committee_name = standardize_commitee_names(committee) if committee else None

        self.data = {
            'id': action_id,
            'bill': bill,
            'date': standardize_date(date),
            'committeeHearingTime': standardize_date(committee_hearing_time) if committee_hearing_time else None,
            'description': cleaned_description,
            'billHolder': bill_holder,
            'committee': committee_name,
            'recordings': recordings,
            'transcriptUrl': transcript_url or None,
            **action_flags,
        }

    def _determine_bill_holder(self, action_id, raw_possession, cleaned_description, action_flags):
        bill_holder = None

        if action_flags.get('inDrafting'):
            bill_holder = 'drafter'
        if action_flags.get('draftToSponsor'):
            bill_holder = 'sponsor'
        if raw_possession == 'House':
            bill_holder = 'house'
        if raw_possession == 'Senate':
            bill_holder = 'senate'
        if cleaned_description == 'Returned to House':
            bill_holder = 'house'
        if cleaned_description == 'Returned to Senate':
            bill_holder = 'senate'
        if action_flags.get('transmittedToGovernor') or action_flags.get('governorAction'):
            bill_holder = 'governor'
        if action_flags.get('secretaryOfStateAction'):
            bill_holder = 'sos'

        if bill_holder is None:
            print(f'Warning for action {action_id}: unspecified billHolder situation')

        return bill_holder

    def _get_action_flags(self, description):
        match = next((a for a in ACTIONS if a['key'] == description), None)
        if not match:
            print(f'Missing cat for bill action {description}')
            return {'key': description}
        return dict(match)

    def export_vote(self):
        return self.vote.export() if self.vote else None

    def export_action_data_only(self):
        return self.data

    def export(self):
        return {
            **self.data,
            'vote': self.vote.export() if self.vote else None,
        }
