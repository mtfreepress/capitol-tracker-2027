from bundle.functions import (
    standardize_lawmaker_name,
    get_lawmaker_summary,
    standardize_date,
)


class Vote:
    def __init__(self, vote, vote_location, bill_vote_majority_required, bill_starting_chamber):
        url = vote.get('url')
        bill = vote.get('bill')
        action_id = vote.get('action_id')
        session = vote.get('session')
        vote_type = vote.get('type')
        seq_number = vote.get('seqNumber')
        date = vote.get('date')
        description = vote.get('description')
        count = vote.get('count')
        raw_votes = vote.get('votes') or []
        error = vote.get('error')

        self.bill = bill
        self.votes = self._clean_votes(raw_votes)

        vote_chamber = self._get_vote_chamber(seq_number)
        threshold_required = self._classify_motion_threshold(
            vote_type=vote_type,
            motion=description,
            vote_chamber=vote_chamber,
            bill_vote_majority_required=bill_vote_majority_required,
            bill_starting_chamber=bill_starting_chamber,
        )
        gop_count = self._get_party_count(self.votes, 'R')
        dem_count = self._get_party_count(self.votes, 'D')

        self.data = {
            'action': action_id,
            'bill': bill,
            'date': standardize_date(date),
            'type': vote_type,
            'voteLocation': vote_location,
            'seqNumber': seq_number,
            'voteChamber': vote_chamber,
            'voteUrl': url,
            'session': session,
            'motion': description,
            'thresholdRequired': threshold_required,
            'count': count,
            'gopCount': gop_count,
            'demCount': dem_count,
            'motionPassed': self._did_motion_pass(count, threshold_required, bill_starting_chamber, vote_chamber),
            'gopSupported': self._did_motion_pass(gop_count, threshold_required, bill_starting_chamber, vote_chamber),
            'demSupported': self._did_motion_pass(dem_count, threshold_required, bill_starting_chamber, vote_chamber),
        }

    def _get_vote_chamber(self, seq_number):
        if not seq_number:
            return None
        if seq_number[0] == 'S':
            return 'senate'
        if seq_number[0] == 'H':
            return 'house'
        raise ValueError(f'getChamber error on seqNumber {seq_number}')

    def _clean_votes(self, raw_votes):
        cleaned = []
        for ballot in raw_votes:
            standard_name = standardize_lawmaker_name(ballot['name'])
            lawmaker_summary = get_lawmaker_summary(standard_name)
            cleaned.append({
                'option': ballot['option'],
                **lawmaker_summary,
                'lastName': ballot['lastName'],
            })
        return cleaned

    def _get_party_count(self, votes, party_key):
        party_votes = [v for v in votes if v.get('party') == party_key]
        return {
            'Y': sum(1 for v in party_votes if v.get('option') == 'Y'),
            'N': sum(1 for v in party_votes if v.get('option') == 'N'),
            'A': sum(1 for v in party_votes if v.get('option') == 'A'),
            'E': sum(1 for v in party_votes if v.get('option') == 'E'),
            'O': sum(1 for v in party_votes if v.get('option') not in ('Y', 'N', 'A', 'E')),
        }

    def _classify_motion_threshold(self, vote_type, motion, vote_chamber,
                                   bill_vote_majority_required, bill_starting_chamber):
        if vote_type == 'veto override':
            return '2/3 each chamber'
        elif vote_type == 'committee':
            return 'simple'
        elif vote_type == 'floor':
            if bill_vote_majority_required == 'Simple':
                return 'simple'
            else:
                if motion not in ('Do Pass', 'Do Pass As Amended', 'Do Concur', 'Do Concur As Amended'):
                    return 'simple'
                elif bill_vote_majority_required == '2/3 of Entire Legislature':
                    return '2/3 entire legislature'
                elif bill_vote_majority_required == '3/4 of Each House':
                    return '3/4 each chamber'
                elif bill_vote_majority_required == '2/3 of Each House':
                    return '2/3 each chamber'
        raise ValueError(f'classifyMotionThreshold failed, {vote_type}, {bill_vote_majority_required}')

    def _did_motion_pass(self, count, threshold, bill_starting_chamber, vote_chamber):
        if not count:
            return False
        is_vote_in_first_chamber = (bill_starting_chamber == vote_chamber)
        if threshold == 'simple':
            return count.get('Y', 0) > count.get('N', 0)
        elif threshold == '2/3 entire legislature':
            if is_vote_in_first_chamber:
                return count.get('Y', 0) >= 50
            else:
                return False
        elif threshold == '3/4 each chamber':
            threshold_val = -(-int(0.75 * (count.get('Y', 0) + count.get('N', 0))) // 1)  # ceil
            import math
            threshold_val = math.ceil(0.75 * (count.get('Y', 0) + count.get('N', 0)))
            return count.get('Y', 0) >= threshold_val
        elif threshold == '2/3 each chamber':
            import math
            threshold_val = math.ceil(0.75 * (count.get('Y', 0) + count.get('N', 0)))
            return count.get('Y', 0) >= threshold_val
        else:
            raise ValueError('Unsupported vote threshold')

    def export(self):
        return {
            **self.data,
            'votes': self.votes,
        }
