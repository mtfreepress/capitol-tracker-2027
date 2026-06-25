import calendar as _calendar
from datetime import datetime


class CalendarPage:
    def __init__(self, actions, update_time, calendar_annotations=None):
        if calendar_annotations is None:
            calendar_annotations = {}

        beginning_of_today = update_time.replace(hour=7, minute=0, second=0, microsecond=0)
        active_dates = set()

        def _parse_date(date_str):
            month, day, year = map(int, date_str.split('/'))
            return datetime(year, month, day)

        def _compare_dates(a, b):
            return _parse_date(a) < _parse_date(b)

        canceled_hearings = {}
        for action in actions:
            if action.data.get('description') == 'Hearing Canceled':
                key = f"{action.data.get('bill')}|{action.data.get('committee')}|{action.data.get('committeeHearingTime')}"
                canceled_hearings[key] = True

        date_map = {}
        for action in actions:
            if action.data.get('description') == 'Hearing Canceled':
                continue

            if action.data.get('committeeHearingTime') and action.data.get('committee'):
                hearing_key = f"{action.data.get('bill')}|{action.data.get('committee')}|{action.data.get('committeeHearingTime')}"
                if canceled_hearings.get(hearing_key):
                    continue

            date = action.data.get('committeeHearingTime') or (
                action.data.get('date') if action.data.get('isCommitteeAction') else None
            )

            if action.data.get('scheduledForFloorDebate') or action.data.get('scheduledForFinalVote'):
                date = action.data.get('date')

            if not date:
                continue

            page_key = date.replace('/', '-')

            if page_key not in date_map:
                date_map[page_key] = {
                    'key': page_key,
                    'date': date,
                    'hearings': [],
                    'floorDebates': [],
                    'finalVotes': [],
                    'annotation': calendar_annotations.get(date) or None,
                    'billsInvolved': [],
                }

            if action.data.get('committeeHearingTime') or action.data.get('isCommitteeAction'):
                date_map[page_key]['hearings'].append(action)

            if action.data.get('scheduledForFloorDebate'):
                date_map[page_key]['floorDebates'].append(action)

            if action.data.get('scheduledForFinalVote'):
                date_map[page_key]['finalVotes'].append(action)

            bill_id = action.data.get('bill')
            if bill_id not in date_map[page_key]['billsInvolved']:
                date_map[page_key]['billsInvolved'].append(bill_id)

        for key, date_entry in date_map.items():
            if date_entry['hearings'] or date_entry['floorDebates'] or date_entry['finalVotes']:
                active_dates.add(key)
                date_entry['hasActivity'] = True
            else:
                date_entry['hasActivity'] = False

        active_keys_sorted = sorted(
            active_dates,
            key=lambda k: datetime.strptime(k.replace('-', '/'), '%m/%d/%Y')
        )

        today = datetime.now()
        formatted_today = f"{today.month:02d}-{today.day:02d}-{today.year}"
        if formatted_today in active_dates:
            most_recent_active_day = formatted_today
        else:
            today_obj = datetime.strptime(formatted_today.replace('-', '/'), '%m/%d/%Y')
            prev_active_days = sorted(
                [k for k in active_dates
                 if datetime.strptime(k.replace('-', '/'), '%m/%d/%Y') <= today_obj],
                key=lambda k: datetime.strptime(k.replace('-', '/'), '%m/%d/%Y'),
                reverse=True,
            )
            most_recent_active_day = (
                prev_active_days[0] if prev_active_days
                else (active_keys_sorted[0] if active_keys_sorted else None)
            )

        # Expand date_map to fill all days in months with activity
        all_dates = set(date_map.keys())
        for key in list(date_map.keys()):
            parts = key.split('-')
            month, year = int(parts[0]), int(parts[2])
            days_in_month = _calendar.monthrange(year, month)[1]
            for day in range(1, days_in_month + 1):
                day_str = f"{month:02d}-{day:02d}-{year}"
                if day_str not in all_dates:
                    all_dates.add(day_str)
                    date_map[day_str] = {
                        'key': day_str,
                        'date': f"{month:02d}/{day:02d}/{year}",
                        'hearings': [],
                        'floorDebates': [],
                        'finalVotes': [],
                        'annotation': None,
                        'billsInvolved': [],
                    }

        sorted_date_keys = sorted(
            [date_map[k]['date'] for k in all_dates],
            key=lambda d: _parse_date(d),
        )
        sorted_date_keys = [d.replace('/', '-') for d in sorted_date_keys]

        dates = [
            {**date_map[key], 'billsInvolved': sorted(date_map[key]['billsInvolved'])}
            for key in sorted_date_keys
        ]

        self.date_map = date_map
        self.data = {
            'dates': dates,
            'dateKeys': sorted_date_keys,
            'dateMap': date_map,
            'billsOnCalendar': sorted(set(b for d in dates for b in d['billsInvolved'])),
            'datesOnCalendar': [k.replace('-', '/') for k in sorted_date_keys],
            'scheduledHearings': [a for a in actions if a.data.get('committeeHearingTime')],
            'scheduledFloorDebates': [a for a in actions if a.data.get('scheduledForFloorDebate')],
            'scheduledFinalVotes': [a for a in actions if a.data.get('scheduledForFinalVote')],
            'calendarAnnotations': calendar_annotations,
            'activeDates': list(active_dates),
            'mostRecentActiveDay': most_recent_active_day,
        }

    def _serialize_date_entry(self, entry):
        return {
            **{k: v for k, v in entry.items() if k not in ('hearings', 'floorDebates', 'finalVotes')},
            'hearings': [a.export() for a in entry['hearings']],
            'floorDebates': [a.export() for a in entry['floorDebates']],
            'finalVotes': [a.export() for a in entry['finalVotes']],
        }

    def export(self):
        data = dict(self.data)
        data['dates'] = [self._serialize_date_entry(d) for d in data['dates']]
        data['dateMap'] = {k: self._serialize_date_entry(v) for k, v in data['dateMap'].items()}
        data['scheduledHearings'] = [a.export() for a in data['scheduledHearings']]
        data['scheduledFloorDebates'] = [a.export() for a in data['scheduledFloorDebates']]
        data['scheduledFinalVotes'] = [a.export() for a in data['scheduledFinalVotes']]
        return data
