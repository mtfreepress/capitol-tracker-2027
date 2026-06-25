from datetime import datetime

from bundle.models.action import Action
from bundle.config.overrides import MANUAL_SIGNINGS, MANUAL_VETOS
from bundle.config.procedure import BILL_TYPES, VOTE_THRESHOLDS, VOTE_THRESHOLD_MAPPING, BILL_STATUSES
from bundle.config.session import SESSION_END_DATE
from bundle.functions import (
    capitalize,
    bill_key,
    standardize_lawmaker_name,
    get_lawmaker_summary,
)

_session_end_date = datetime.strptime(SESSION_END_DATE, '%Y-%m-%d')


class Bill:
    def __init__(self, bill, votes, actions, annotation, articles):
        key = bill.get('key')
        identifier_long = bill.get('identifierLong')
        session = bill.get('session')
        bill_page_url = bill.get('billPageUrl')
        bill_pdf_url = bill.get('billPdfUrl')
        lc = bill.get('lc')
        title = bill.get('title')
        sponsor = bill.get('sponsor')
        vote_requirements = bill.get('voteRequirements') or []
        bill_status = bill.get('billStatus')
        fiscal_notes_list_url = bill.get('fiscalNotesListUrl')
        legal_note_url = bill.get('legalNoteUrl')
        amendment_list_url = bill.get('amendmentListUrl')
        bill_requestor = bill.get('billRequestor')
        subjects = bill.get('subjects') or []
        deadline_category = bill.get('deadlineCategory')
        transmittal_deadline = bill.get('transmittalDeadline')
        amended_return_deadline = bill.get('amendedReturnDeadline')

        is_key_bill = annotation.get('isKeyBill')
        category = annotation.get('category')
        explanation = annotation.get('Explanation')
        bill_page_text = annotation.get('billPageText', None)
        tags = annotation.get('tags') or []
        veto_memo_url = annotation.get('vetoMemoUrl')

        self.identifier = key
        self.chamber = self._get_chamber(key)
        self.type = self._get_type(bill)
        self.sponsor = standardize_lawmaker_name(sponsor) if sponsor else None
        self.vote_majority_required = self._get_vote_majority_required(vote_requirements)
        self.actions = self._build_action_list(actions, votes, self.vote_majority_required, self.chamber)
        self.committees = list(set(
            a.data['committee'] for a in self.actions if a.data.get('committee') is not None
        ))
        self.progress = self._get_progress(
            identifier=key,
            bill_type=self.type,
            first_chamber=self.chamber,
            actions=[a.data for a in self.actions],
        )

        self.data = {
            'key': bill_key(key),
            'identifier': key,
            'identifierLong': identifier_long,
            'chamber': self.chamber,
            'title': title,
            'session': session,
            'lcIdentifier': lc,
            'type': self.type,
            'status': self._get_status(key, bill_status),
            'progress': self.progress,
            'hasBeenSentToGovernor': self._has_been_sent_to_governor(),

            'sponsor': get_lawmaker_summary(self.sponsor) if self.sponsor else None,
            'requestor': bill_requestor,

            'deadlineCategory': deadline_category,
            'transmittalDeadline': transmittal_deadline,
            'secondHouseReturnIfAmendedDeadline': amended_return_deadline,
            'voteMajorityRequired': self.vote_majority_required,
            'voteRequirements': vote_requirements,

            'subjects': [d['subject'] for d in subjects],
            'tags': [d['name'] for d in tags] if tags else [],

            'lawsUrl': bill_page_url or None,
            'textUrl': bill_pdf_url or None,
            'fiscalNoteUrl': fiscal_notes_list_url or None,
            'amendmentsUrl': amendment_list_url or None,
            'legalNoteUrl': legal_note_url or None,
            'vetoMemoUrl': veto_memo_url or bill.get('governorVetoLetterUrl') or None,

            'isMajorBill': is_key_bill,
            'majorBillCategory': category,
            'explanation': explanation,
            'billPageText': bill_page_text,

            'articles': articles,
            'numArticles': len(articles),
        }

    def _build_action_list(self, actions, votes, vote_majority_required, chamber):
        return [
            Action(
                action=action,
                bill_vote_majority_required=vote_majority_required,
                bill_starting_chamber=chamber,
            )
            for action in actions
        ]

    def _get_type(self, bill):
        bill_type = next((t for t in BILL_TYPES if t['test'](bill)), None)
        if not bill_type:
            raise ValueError(f'No bill type matched for bill {bill.get("key")}')
        return bill_type['key']

    def _get_chamber(self, identifier):
        return {'H': 'house', 'S': 'senate'}.get(identifier[0]) if identifier else None

    def _get_status(self, identifier, status):
        if identifier in MANUAL_SIGNINGS:
            return next((d for d in BILL_STATUSES if d['key'] == 'Became Law'), None)
        if identifier in MANUAL_VETOS:
            return next((d for d in BILL_STATUSES if d['key'] == 'Probably Dead'), None)
        match = next((d for d in BILL_STATUSES if d['key'] == status), None)
        if not match:
            raise ValueError(f'Missing bill status match for {status}')
        return match

    def _has_been_sent_to_governor(self):
        return any(a.data.get('transmittedToGovernor') for a in self.actions)

    def _get_vote_majority_required(self, vote_requirements):
        this_bill_thresholds = [VOTE_THRESHOLD_MAPPING.get(req, req) for req in vote_requirements]

        if not this_bill_thresholds:
            raise ValueError(f'{self.identifier} has no vote requirements')

        if not all(d in VOTE_THRESHOLDS for d in this_bill_thresholds):
            raise ValueError(f'{self.identifier} has vote threshold missing from VOTE_THRESHOLDS')

        controlling = sorted(
            this_bill_thresholds,
            key=lambda x: VOTE_THRESHOLDS.index(x)
        )[0]
        return controlling

    def _get_progress(self, identifier, bill_type, first_chamber, actions):
        now = datetime.now()

        def progress_flag_in_actions(acts, flag):
            return any(a.get(flag) for a in acts)

        def actions_with_flag(acts, flag):
            return [a for a in acts if a.get(flag)]

        def first_action_with_flag(acts, flag):
            return next((a for a in acts if a.get(flag)), None)

        def last_action_with_flag(acts, flag):
            matches = [a for a in acts if a.get(flag)]
            return matches[-1] if matches else None

        first_chamber_actions = [a for a in actions if a.get('billHolder') == first_chamber]
        second_chamber = 'senate' if first_chamber == 'house' else 'house'
        second_chamber_actions = [a for a in actions if a.get('billHolder') == second_chamber]
        has_reached_governor = len(actions_with_flag(actions, 'transmittedToGovernor')) > 0

        committee_actions_in_first_chamber = actions_with_flag(first_chamber_actions, 'committeeAction')

        _approps_subs = {
            'Joint Appropriations Section A — General Government',
            'Joint Appropriations Section B — Health and Human Services',
            'Joint Appropriations Section E — Education',
            'Joint Appropriations Section C — Natural Resources and Transportation',
            'Joint Appropriations Section D — Judicial Branch, Law Enforcement, and Justice',
        }
        first_chamber_committees = [
            c for c in list(dict.fromkeys(a.get('committee') for a in committee_actions_in_first_chamber))
            if c not in _approps_subs
        ]

        committee_actions_in_first_committee = [
            a for a in committee_actions_in_first_chamber
            if a.get('committee') == (first_chamber_committees[0] if first_chamber_committees else None)
        ]
        committee_actions_in_subsequent_committees = [
            a for a in committee_actions_in_first_chamber
            if a.get('committee') in first_chamber_committees[1:]
        ]

        type_config = next((t for t in BILL_TYPES if t['key'] == bill_type), None)
        if not type_config:
            raise ValueError(f'Unhandled bill type "{bill_type}"')

        has_been_introduced = False
        has_passed_a_committee = False
        has_passed_first_chamber = False
        has_passed_second_chamber = False
        reconciliation_necessary = False
        reconciliation_complete = False
        has_passed_governor = False

        progression_steps = []

        for step in type_config['steps']:
            if step == 'introduced':
                introduced_step = first_action_with_flag(actions, 'introduction')
                has_been_introduced = introduced_step is not None
                progression_steps.append({
                    'step': step,
                    'status': 'passed' if has_been_introduced else 'future',
                    'statusLabel': 'Introduced' if has_been_introduced else 'Not introduced',
                    'statusDate': introduced_step['date'] if has_been_introduced else None,
                })

            elif step == 'first committee':
                status, status_label, status_date = 'future', None, None
                if not has_been_introduced:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    status = 'current'
                    status_label = 'Pending'

                # Blast motion check — a.vote is not set on action.data so this is always None in practice
                failed_blast = next(
                    (a for a in committee_actions_in_first_chamber
                     if a.get('key') == 'Taken from Committee; Placed on 2nd Reading'
                     and a.get('vote') and a.get('vote', {}).get('motionPassed') is False),
                    None
                )
                if failed_blast:
                    progression_steps.append({
                        'step': step,
                        'status': 'blocked',
                        'statusLabel': 'Blast motion failed',
                        'statusDate': failed_blast.get('date'),
                    })
                    continue

                if not committee_actions_in_first_chamber:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    last_committee_action = committee_actions_in_first_committee[-1] if committee_actions_in_first_committee else None
                    if last_committee_action:
                        if last_committee_action.get('failed'):
                            status, status_label = 'blocked', 'Voted down'
                        if last_committee_action.get('missedDeadline'):
                            status, status_label = 'blocked', 'Missed deadline'
                        if last_committee_action.get('tabled'):
                            status, status_label = 'blocked', 'Tabled'
                        if last_committee_action.get('withdrawn'):
                            status, status_label = 'blocked', 'Withdrawn'
                        if last_committee_action.get('advanced'):
                            status, status_label = 'passed', 'Advanced'
                            has_passed_a_committee = True
                        if last_committee_action.get('blasted'):
                            status, status_label = 'passed', 'Blasted to floor'
                            has_passed_a_committee = True
                        status_date = last_committee_action.get('date')
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})

            elif step == 'first chamber':
                status, status_label, status_date = 'future', None, None
                if not has_passed_a_committee:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    status = 'current'
                    status_label = 'Pending'

                floor_actions_in_first_chamber = actions_with_flag(first_chamber_actions, 'firstChamberFloorAction')
                if not floor_actions_in_first_chamber:
                    if not committee_actions_in_subsequent_committees:
                        progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                        continue
                    else:
                        last_committee_action = committee_actions_in_subsequent_committees[-1]
                        if last_committee_action.get('failed'):
                            status, status_label = 'blocked', 'Voted down'
                        if last_committee_action.get('missedDeadline'):
                            status, status_label = 'blocked', 'Missed deadline'
                        if last_committee_action.get('tabled'):
                            status, status_label = 'blocked', 'Tabled'
                        if last_committee_action.get('withdrawn'):
                            status, status_label = 'blocked', 'Withdrawn'
                        if last_committee_action.get('advanced'):
                            status, status_label = 'passed', 'Advanced'
                            has_passed_a_committee = True
                        if last_committee_action.get('blasted'):
                            status, status_label = 'passed', 'Blasted to floor'
                            has_passed_a_committee = True
                        status_date = last_committee_action.get('date')
                        progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                else:
                    last_floor_action = floor_actions_in_first_chamber[-1]
                    if last_floor_action.get('failed'):
                        status, status_label = 'blocked', 'Voted down'
                    if last_floor_action.get('preliminaryPassage'):
                        status, status_label = 'current', 'Passed preliminary floor vote'
                    if last_floor_action.get('finalPassage'):
                        status = 'passed'
                        status_label = f'Passed {capitalize(first_chamber)}'
                        has_passed_first_chamber = True
                    status_date = last_floor_action.get('date')
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})

            elif step == 'second chamber':
                status, status_label, status_date = 'future', None, None
                if not has_passed_first_chamber:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    status = 'current'
                    status_label = 'Pending'

                actions_in_second_chamber = actions_with_flag(second_chamber_actions, 'secondChamberAction')
                if not actions_in_second_chamber:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    last_floor_action = actions_in_second_chamber[-1]
                    if last_floor_action.get('failed'):
                        status, status_label = 'blocked', 'Voted down'
                    if last_floor_action.get('preliminaryPassage'):
                        status, status_label = 'current', 'Passed preliminary vote'
                    if last_floor_action.get('finalPassage'):
                        status = 'passed'
                        status_label = f'Passed {capitalize(second_chamber)}'
                        has_passed_second_chamber = True
                        if progress_flag_in_actions(second_chamber_actions, 'amended'):
                            needs_reconciliation = any(
                                a.get('description') and (
                                    'Returned to House with Amendments' in a.get('description', '') or
                                    'Returned to Senate with Amendments' in a.get('description', '')
                                )
                                for a in actions
                            )
                            reconciliation_necessary = needs_reconciliation
                    status_date = last_floor_action.get('date')
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})

            elif step == 'reconciliation':
                status, status_label, status_date = 'skipped', None, None
                if not reconciliation_necessary:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    status = 'current'
                    status_label = 'Pending'

                reconciliation_actions = actions_with_flag(actions, 'reconciliationAction')
                if not reconciliation_actions:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    last_reconciliation_action = reconciliation_actions[-1]
                    if last_reconciliation_action.get('advanced'):
                        status, status_label = 'passed', 'Reconciled'
                        reconciliation_complete = True
                    status_date = last_reconciliation_action.get('date')
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})

            elif step == 'governor':
                status, status_label, status_date = 'future', None, None
                if (
                    not has_reached_governor
                    and (not has_passed_second_chamber or (reconciliation_necessary and not reconciliation_complete))
                ):
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    status = 'current'
                    status_label = 'Pending'

                governor_actions = actions_with_flag(actions, 'governorAction')
                became_law = progress_flag_in_actions(actions, 'ultimatelyPassed')

                if not governor_actions and not became_law:
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                elif not governor_actions and became_law:
                    status, status_label = 'passed', 'Became law unsigned'
                    has_passed_governor = True
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})
                    continue
                else:
                    last_gov_action = governor_actions[-1]
                    house_overrode = progress_flag_in_actions(governor_actions, 'vetoOverriddenHouse')
                    senate_overrode = progress_flag_in_actions(governor_actions, 'vetoOverriddenSenate')
                    legislature_overrode = progress_flag_in_actions(governor_actions, 'vetoOverridden')

                    if last_gov_action.get('lineItemVetoed'):
                        if now > _session_end_date:
                            status, status_label = 'passed', 'Became law with line-item vetoes'
                            has_passed_governor = True
                        else:
                            status_label = 'Line-item veto: awaiting legislative action'
                    if last_gov_action.get('signed'):
                        status, status_label = 'passed', 'Signed'
                        has_passed_governor = True
                    if last_gov_action.get('vetoed'):
                        status, status_label = 'blocked', 'Vetoed'
                    if last_gov_action.get('amendmentSuggested'):
                        status_label = 'Amendment suggested'
                    if (
                        last_gov_action.get('vetoOverridePending')
                        or ((house_overrode or senate_overrode) and not last_gov_action.get('vetoOverrideFailed'))
                    ):
                        status, status_label = 'blocked', 'Veto Override Pending'
                    if (
                        legislature_overrode
                        or last_gov_action.get('vetoOverridden')
                        or (house_overrode and senate_overrode)
                    ):
                        status, status_label = 'passed', 'Veto Overridden'
                        has_passed_governor = True
                    status_date = last_gov_action.get('date')
                    progression_steps.append({'step': step, 'status': status, 'statusLabel': status_label, 'statusDate': status_date})

        # Post-session corrections
        if now > _session_end_date:
            committee_step_idx = next(
                (i for i, s in enumerate(progression_steps) if s['step'] == 'first committee'), -1
            )
            committee_step_was_blast = False
            if committee_step_idx != -1:
                committee_step = progression_steps[committee_step_idx]
                last_committee_action = committee_actions_in_first_committee[-1] if committee_actions_in_first_committee else None
                if (
                    last_committee_action
                    and last_committee_action.get('key') == 'Taken from Table in Committee'
                    and (not last_committee_action.get('vote') or last_committee_action.get('vote', {}).get('motionPassed') is False)
                ):
                    committee_step['status'] = 'blocked'
                    committee_step['statusLabel'] = 'Blast motion not taken up'
                    committee_step_was_blast = True

            blocked_found = False
            for s in progression_steps:
                if blocked_found:
                    s['status'] = 'future'
                    s['statusLabel'] = None
                    s['statusDate'] = None
                if s['status'] == 'blocked':
                    blocked_found = True

            first_committee_idx = next(
                (i for i, s in enumerate(progression_steps) if s['step'] == 'first committee'), -1
            )
            bill_ultimately_passed = any(a.get('ultimatelyPassed') for a in actions)

            if (
                first_committee_idx != -1
                and progression_steps[first_committee_idx]['status'] == 'current'
                and not bill_ultimately_passed
            ):
                progression_steps[first_committee_idx]['status'] = 'blocked'
                progression_steps[first_committee_idx]['statusLabel'] = 'No committee action before deadline'

            first_chamber_idx = next(
                (i for i, s in enumerate(progression_steps)
                 if s['step'] == 'first chamber' and s['status'] in ('current', 'future')),
                -1
            )
            any_blocked_before_first = any(
                s['status'] == 'blocked'
                for s in progression_steps[:first_chamber_idx]
            ) if first_chamber_idx != -1 else False
            committee_passed = (
                first_committee_idx != -1
                and progression_steps[first_committee_idx]['status'] == 'passed'
            )
            if (
                first_chamber_idx != -1
                and not any_blocked_before_first
                and committee_passed
                and not bill_ultimately_passed
            ):
                progression_steps[first_chamber_idx]['status'] = 'blocked'
                progression_steps[first_chamber_idx]['statusLabel'] = f'Failed in {capitalize(first_chamber)}'

            second_chamber_idx = next(
                (i for i, s in enumerate(progression_steps)
                 if s['step'] == 'second chamber' and s['status'] in ('current', 'future')),
                -1
            )
            any_blocked_before_second = any(
                s['status'] == 'blocked'
                for s in progression_steps[:second_chamber_idx]
            ) if second_chamber_idx != -1 else False
            has_transmitted_to_second = any(
                a.get('key') == f'Transmitted to {capitalize(second_chamber)}'
                for a in actions
            )
            if (
                second_chamber_idx != -1
                and not any_blocked_before_second
                and has_transmitted_to_second
            ):
                second_chamber_name = 'Senate' if first_chamber == 'house' else 'House'
                progression_steps[second_chamber_idx]['status'] = 'blocked'
                progression_steps[second_chamber_idx]['statusLabel'] = f'Failed in {second_chamber_name}'

            reconciliation_idx = next(
                (i for i, s in enumerate(progression_steps) if s['step'] == 'reconciliation'), -1
            )
            if (
                reconciliation_idx != -1
                and has_reached_governor
                and progression_steps[reconciliation_idx]['status'] != 'passed'
            ):
                progression_steps[reconciliation_idx]['status'] = 'skipped'
                progression_steps[reconciliation_idx]['statusLabel'] = 'Not required'

            any_blocked_before_reconciliation = any(
                s['status'] == 'blocked'
                for s in progression_steps[:reconciliation_idx]
            ) if reconciliation_idx != -1 else False
            if (
                reconciliation_idx != -1
                and not any_blocked_before_reconciliation
                and progression_steps[reconciliation_idx]['status'] not in ('skipped', 'passed')
            ):
                progression_steps[reconciliation_idx]['status'] = 'blocked'
                progression_steps[reconciliation_idx]['statusLabel'] = 'No agreement between chambers'

        bill_ultimately_passed = any(a.get('ultimatelyPassed') for a in actions)
        first_chamber_idx = next(
            (i for i, s in enumerate(progression_steps) if s['step'] == 'first chamber'), -1
        )
        second_chamber_idx = next(
            (i for i, s in enumerate(progression_steps) if s['step'] == 'second chamber'), -1
        )
        reconciliation_idx = next(
            (i for i, s in enumerate(progression_steps) if s['step'] == 'reconciliation'), -1
        )

        if (has_reached_governor or bill_ultimately_passed) and first_chamber_idx != -1:
            progression_steps[first_chamber_idx]['status'] = 'passed'
            progression_steps[first_chamber_idx]['statusLabel'] = f'Passed {capitalize(first_chamber)}'
        if (has_reached_governor or bill_ultimately_passed) and second_chamber_idx != -1:
            progression_steps[second_chamber_idx]['status'] = 'passed'
            progression_steps[second_chamber_idx]['statusLabel'] = f'Passed {capitalize(second_chamber)}'
        if (has_reached_governor or bill_ultimately_passed) and reconciliation_idx != -1:
            progression_steps[reconciliation_idx]['status'] = 'skipped'
            progression_steps[reconciliation_idx]['statusLabel'] = 'Not required'

        return progression_steps

    def get_last_vote_involving_lawmaker(self, name):
        bill_votes = [a.vote for a in self.actions if a.vote]
        votes_with_lawmaker = [v for v in bill_votes if name in [d['name'] for d in v.votes]]
        if not votes_with_lawmaker:
            return None
        return votes_with_lawmaker[-1]

    def export_bill_data_only(self):
        return self.data

    def export_action_data(self):
        return [a.export_action_data_only() for a in self.actions]

    def export_action_data_with_votes(self):
        return [a.export() for a in self.actions]

    def export_vote_data(self):
        return [a.export_vote() for a in self.actions if a.vote is not None]

    def export_merged(self):
        return {
            **self.data,
            'actions': [a.export() for a in self.actions],
        }
