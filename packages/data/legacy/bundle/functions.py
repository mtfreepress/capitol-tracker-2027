from datetime import datetime

from bundle.config.people import LAWMAKER_NAME_CLEANING
from bundle.config.committees import COMMITEE_NAME_CLEANING
from bundle.utils import get_json, get_csv


_roster = get_json('./js-inputs/lawmakers/legislator-roster-2025.json')
_committees = get_csv('./js-inputs/committees/committees.csv')


def bill_key(identifier):
    return identifier[:2].lower() + '-' + identifier[3:]


def lawmaker_key(name):
    return name.replace(' ', '-')


def capitalize(s):
    if not s:
        return s
    return s[0].upper() + s[1:].lower()


def date_format(dt):
    if dt is None:
        return None
    return dt.strftime('%m/%d/%Y')


def date_parse(date_str):
    if not date_str:
        return None
    return datetime.strptime(date_str, '%m/%d/%Y').replace(hour=7, minute=0, second=0, microsecond=0)


def standardize_date(date_str):
    if not date_str:
        return None
    try:
        from dateutil import parser as _dateutil
        dt = _dateutil.parse(date_str)
        return dt.strftime('%m/%d/%Y')
    except Exception:
        return None


# --- Committee utilities ---

standard_commitee_names = list(set(COMMITEE_NAME_CLEANING.values()))


def standardize_commitee_names(name):
    if name == 'undefined':
        return None
    if name in standard_commitee_names:
        return name
    if not name or name.strip() in ('', ' ', '  ', '   ', '    '):
        return None
    pre_clean = name.replace('(H) (H)', '(H)').replace('(S) (S)', '(S)').replace('  ', ' ')
    if 'Free Conference Committee' in pre_clean:
        return 'Free Conference Committee'
    if 'Conference Committee' in pre_clean:
        return 'Conference Committee'
    clean = COMMITEE_NAME_CLEANING.get(pre_clean)
    if not clean:
        print(f'COMMITEE_NAME_CLEANING missing "{pre_clean}"')
    return clean


def get_committee_data_by_key(key):
    match = next((c for c in _committees if c.get('committeeKey') == key), None)
    if not match:
        print(f'/inputs/committees/committees.csv missing key "{key}"')
    return match


def get_committee_display_order():
    return [c['committeeKey'] for c in _committees]


# --- Lawmaker utilities ---

standard_lawmaker_names = list(set(LAWMAKER_NAME_CLEANING.values()))


def standardize_lawmaker_name(name):
    pre_clean = name.replace(';byproxy', '')
    if pre_clean in standard_lawmaker_names:
        return pre_clean
    clean = LAWMAKER_NAME_CLEANING.get(pre_clean)
    if not clean:
        print(f'NAME_CLEANING missing {pre_clean}')
    return clean


def get_lawmaker_last_name(standard_name):
    match = next((d for d in _roster if d['name'] == standard_name), None)
    if not match:
        print(f'Roster missing name {standard_name}')
        return None
    return match['lastName']


def get_lawmaker_locale(standard_name):
    match = next((d for d in _roster if d['name'] == standard_name), None)
    return match['locale'] if match else None


def is_lawmaker_active(standard_name):
    match = next((d for d in _roster if d['name'] == standard_name), None)
    if match and match.get('active') is False:
        return False
    return True


def get_lawmaker_summary(standard_name):
    match = next((d for d in _roster if d['name'] == standard_name), {})
    if not match.get('name'):
        print(f'Roster missing name {standard_name}')
    return {
        'name': standard_name,
        'lastName': match.get('lastName'),
        'party': match.get('party'),
        'locale': match.get('locale'),
        'district': match.get('district'),
    }


def get_legislative_leader_details(lawmakers, title):
    lawmaker = next((l for l in lawmakers if l.data.get('leadershipTitle') == title), None)
    if not lawmaker:
        return None
    return {
        'role': title,
        'key': lawmaker.data['key'],
        'name': lawmaker.data['name'],
        'party': lawmaker.data['party'],
        'locale': lawmaker.data['locale'],
    }
