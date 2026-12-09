"""Private build-time entity repository with lossless source projections.

Logical identities use session, entity kind and official IDs. SQLite row IDs only
identify source views (full record vs summary); they never become public IDs.
"""
from __future__ import annotations

import argparse
import atexit
import csv
import hashlib
import json
import os
import sqlite3
import tempfile
from functools import lru_cache
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = ROOT / '.artifacts/relationships/model.sqlite'
ENVIRONMENT = 'CAPITOL_RELATIONSHIPS'
KINDS = {
    'bill': 'bills', 'draft': 'drafts', 'billStatuses': 'statuses',
    'billStatus': 'statuses', 'billStatusCode': 'statusCodes',
    'billProgressCategory': 'progressCategories', 'billType': 'billTypes',
    'standingCommitteeStatusGrouping': 'statusGroups', 'subjects': 'subjects',
    'subjectCode': 'subjectCodes', 'vote': 'votes', 'standingCommittee': 'committees',
    'committeeMeeting': 'meetings', 'committeeCode': 'committeeCodes',
    'committeeType': 'committeeTypes', 'district': 'districts',
    'politicalParty': 'parties', 'membership': 'committeeMemberships',
}
SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE entities(
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, source_id TEXT NOT NULL, UNIQUE(kind,source_id));
CREATE VIEW identities AS SELECT id,kind,source_id,
 (SELECT value FROM metadata WHERE key='sessionId') || '/' || kind || '/' || source_id AS identity FROM entities;
CREATE TABLE entity_views(
 id INTEGER PRIMARY KEY, entity_id INTEGER NOT NULL REFERENCES entities(id),
 sha256 BLOB NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)),
 UNIQUE(entity_id,sha256));
CREATE TABLE edges(
 parent INTEGER NOT NULL REFERENCES entity_views(id),
 position TEXT NOT NULL, child INTEGER NOT NULL REFERENCES entity_views(id),
 PRIMARY KEY(parent,position)) WITHOUT ROWID;
CREATE TABLE roots(path TEXT PRIMARY KEY, payload TEXT NOT NULL CHECK(json_valid(payload)), sha256 BLOB NOT NULL) WITHOUT ROWID;
CREATE TABLE root_edges(
 path TEXT NOT NULL REFERENCES roots(path), child INTEGER NOT NULL REFERENCES entity_views(id),
 PRIMARY KEY(path,child)) WITHOUT ROWID;
CREATE TABLE links(
 owner INTEGER NOT NULL REFERENCES entities(id), role TEXT NOT NULL,
 target INTEGER NOT NULL REFERENCES entities(id), PRIMARY KEY(owner,role,target)) WITHOUT ROWID;
CREATE INDEX links_target ON links(target,role);
'''


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def refs(value, position=''):
    if isinstance(value, dict):
        if set(value) == {'$ref'}:
            if type(value['$ref']) is not int or value['$ref'] < 1:
                raise ValueError('Invalid entity reference')
            yield position, value['$ref']
        else:
            for key, child in value.items():
                yield from refs(child, position + '/' + key.replace('~', '~0').replace('/', '~1'))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from refs(child, position + '/' + str(index))


def save_root(db, label, value):
    payload = encode(value)
    db.execute('INSERT INTO roots VALUES(?,?,?)', (label, payload, hashlib.sha256(payload.encode()).digest()))


class Builder:
    def __init__(self, connection, session_id, committee_ids):
        self.db, self.session_id, self.committee_ids = connection, session_id, committee_ids
        self.pending_links = set()
        self.input_hash = hashlib.sha256()
        self.input_bytes = 0

    def identity(self, kind, source_id):
        if isinstance(source_id, (dict, list, bool)) or source_id is None or str(source_id) == '':
            raise ValueError(f'{kind}: missing official identity')
        return self._identity(kind, str(source_id))

    @lru_cache(maxsize=8192)
    def _identity(self, kind, source_id):
        self.db.execute('INSERT OR IGNORE INTO entities(kind,source_id) VALUES(?,?)', (kind, source_id))
        return self.db.execute('SELECT id FROM entities WHERE kind=? AND source_id=?', (kind, source_id)).fetchone()[0]

    def normalize(self, value, kind=None, owner=None):
        if isinstance(value, list):
            return [self.normalize(item, kind, owner) for item in value]
        if not isinstance(value, dict):
            return value
        if '$ref' in value:
            raise ValueError('Reserved $ref field in source data')
        if value.get('sessionId') is not None and value['sessionId'] != self.session_id:
            raise ValueError(f'{kind}: wrong source session {value["sessionId"]}')
        source_id = value.get('id')
        if kind == 'legislatorProfiles':
            source_id = value.get('sourceId') or value.get('name')
        elif kind == 'committeeProfiles':
            source_id = value.get('sourceId') or value.get('committeeKey')
        elif kind == 'assignments':
            source_id = self.db.execute('SELECT source_id FROM entities WHERE id=?', (owner,)).fetchone()[0] + ':' + str(value.get('committee'))
        identity = self.identity(kind, source_id) if kind and source_id is not None else None
        next_owner = identity or owner
        normalized = {}
        for field, child in value.items():
            child_kind = KINDS.get(field)
            if field == 'legislatorVotes':
                child_kind = 'committeeBallots' if kind == 'executiveActions' else 'floorBallots'
            elif field == 'memberships':
                child_kind = 'committeeMemberships' if kind == 'committees' else 'legislativeMemberships'
            elif field == 'committees' and kind == 'legislatorProfiles':
                child_kind = 'assignments'
            elif field == 'type' and kind in {'committeeMemberships', 'legislativeMemberships'}:
                child_kind = 'membershipTypes'
            normalized[field] = self.normalize(child, child_kind, next_owner)
        if identity is None:
            return normalized
        # Explicit foreign-key relationships supplement nested source references.
        targets = {'legislatorId': 'legislators', 'standingCommitteeId': 'committees',
                   'billId': 'bills', 'billStatusId': 'statuses',
                   'scheduledBillHearingId': 'hearings', 'executiveActionId': 'executiveActions'}
        if kind == 'bills':
            targets.update(sponsorId='legislators', carrierId='legislators')
        if kind == 'drafts' and value.get('requesterType') == 'LEGISLATOR':
            targets['requesterId'] = 'legislators'
        for field, target_kind in targets.items():
            if value.get(field) is not None:
                target = self.identity(target_kind, value[field])
                self.pending_links.add((identity, field, target))
        if kind == 'legislatorProfiles' and value.get('sourceId') is not None:
            self.pending_links.add((identity, 'legislator', self.identity('legislators', value['sourceId'])))
        if kind == 'committeeProfiles' and value.get('sourceId'):
            self.pending_links.add((identity, 'committee', self.identity('committees', value['sourceId'])))
        if kind == 'assignments':
            slug = value.get('committee')
            if slug not in self.committee_ids:
                if any(str(value).isdigit() for value in self.committee_ids.values()):
                    raise ValueError(f'Unknown committee assignment: {slug}')
                target = self.identity('committeeProfiles', slug)
            else:
                target = self.identity('committees' if str(self.committee_ids[slug]).isdigit() else 'committeeProfiles', self.committee_ids[slug])
            self.pending_links.add((identity, 'committee', target))
            self.pending_links.add((identity, 'legislatorProfile', owner))
        payload = encode(normalized)
        checksum = hashlib.sha256(payload.encode()).digest()
        self.db.execute('INSERT OR IGNORE INTO entity_views(entity_id,sha256,payload) VALUES(?,?,?)', (identity, checksum, payload))
        node = self.db.execute('SELECT id FROM entity_views WHERE entity_id=? AND sha256=?', (identity, checksum)).fetchone()[0]
        self.db.executemany('INSERT OR IGNORE INTO edges VALUES(?,?,?)', ((node, path, child) for path, child in refs(normalized)))
        return {'$ref': node}

    def root(self, label, value, kind=None, *, byte_count=None):
        raw = encode(value).encode()
        self.input_hash.update(label.encode() + b'\0' + hashlib.sha256(raw).digest())
        self.input_bytes += byte_count if byte_count is not None else len(raw)
        normalized = self.normalize(value, kind)
        save_root(self.db, label, normalized)
        self.db.executemany('INSERT OR IGNORE INTO root_edges VALUES(?,?)', ((label, child) for _, child in refs(normalized)))


def build_repository(state, session_id, output, *, roster_path=None, committees_path=None):
    started = monotonic()
    state, output = Path(state).resolve(), Path(output).resolve()
    session = state / 'sessions' / str(session_id)
    if type(session_id) is not int or session_id < 1:
        raise ValueError('Invalid relationship session ID')
    if not (session / 'bills/records').is_dir() or not any((session / 'bills/records').glob('*.json')):
        raise ValueError('Missing acquired bill records')
    committee_rows = []
    if committees_path:
        with Path(committees_path).open(newline='', encoding='utf-8') as source:
            committee_rows = list(csv.DictReader(source))
    committee_ids = {row['committeeKey']: row.get('sourceId') or row['committeeKey'] for row in committee_rows}
    bindings = {'state': str(state), 'inputs': {}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.relationships-') as temporary:
        candidate = Path(temporary) / 'model.sqlite'
        db = sqlite3.connect(candidate)
        builder = None
        try:
            db.executescript(SCHEMA)
            builder = Builder(db, session_id, committee_ids)
            paths = []
            for subpath, kind in [('bills/raw.json', None), ('bills/records', 'bills'),
                                  ('votes', 'votes'), ('executive-actions', 'executiveActions'),
                                  ('hearings', 'hearings'), ('documents/metadata', 'documents'),
                                  ('session-inputs/standing.json', 'committees')]:
                path = session / subpath
                paths.extend((p, kind) for p in (sorted(path.rglob('*.json')) if path.is_dir() else [path]) if p.is_file())
            lookup = state / 'legislators/lookup.json'
            if lookup.is_file(): paths.append((lookup, None))
            for path, kind in paths:
                value = json.loads(path.read_text())
                label = 'state/' + path.relative_to(state).as_posix()
                if path == lookup:
                    value = {key: builder.normalize(person, 'legislators') for key, person in value.items()}
                    # Root is already normalized; don't pass reference markers through the source encoder.
                    save_root(db, label, value)
                    db.executemany('INSERT INTO root_edges VALUES(?,?)', ((label, child) for _, child in refs(value)))
                    builder.input_bytes += path.stat().st_size
                    builder.input_hash.update(label.encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())
                elif path.name == 'raw.json':
                    # Bill search includes unnumbered drafts as well as displayable bills.
                    content = value.get('content') if isinstance(value, dict) else None
                    if not isinstance(content, list): raise ValueError('Bill search requires content array')
                    # Normalize each bill while retaining the exact envelope/order.
                    builder.input_hash.update(label.encode() + b'\0' + hashlib.sha256(encode(value).encode()).digest())
                    builder.input_bytes += path.stat().st_size
                    normalized = {key: builder.normalize(item, 'bills' if key == 'content' else None) for key, item in value.items()}
                    save_root(db, label, normalized)
                    db.executemany('INSERT OR IGNORE INTO root_edges VALUES(?,?)', ((label, child) for _, child in refs(normalized)))
                else:
                    builder.root(label, value, kind, byte_count=path.stat().st_size)
            for name, path, kind in [('roster', roster_path, 'legislatorProfiles'), ('committees', committees_path, 'committeeProfiles')]:
                if path:
                    path = Path(path).resolve()
                    value = committee_rows if name == 'committees' else json.loads(path.read_text())
                    label = 'input/' + name
                    builder.root(label, value, kind, byte_count=path.stat().st_size)
                    bindings['inputs'][str(path)] = label
            db.executemany('INSERT INTO links VALUES(?,?,?)', sorted(builder.pending_links))
            db.executemany('INSERT INTO metadata VALUES(?,?)', [('schemaVersion', '1'), ('sessionId', str(session_id)), ('sourceFingerprint', builder.input_hash.hexdigest())])
            db.commit()
            if db.execute('PRAGMA foreign_key_check').fetchall() or db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError('Invalid internal relationship graph')
            counts = dict(db.execute('SELECT kind,count(*) FROM entities WHERE id IN (SELECT entity_id FROM entity_views) GROUP BY kind'))
            unresolved = [row[0] for row in db.execute('SELECT identity FROM identities WHERE id NOT IN (SELECT entity_id FROM entity_views) ORDER BY identity')]
            report = {'schemaVersion': 1, 'sessionId': session_id, 'sourceFingerprint': builder.input_hash.hexdigest(),
                      'entities': counts, 'views': db.execute('SELECT count(*) FROM entity_views').fetchone()[0],
                      'roots': db.execute('SELECT count(*) FROM roots').fetchone()[0],
                      'relationships': db.execute('SELECT count(*) FROM links').fetchone()[0],
                      'unresolvedSourceIdentities': unresolved, 'inputBytes': builder.input_bytes}
        finally:
            if builder is not None: builder._identity.cache_clear()
            db.close()
        # Publish only a fully validated candidate; a failed rebuild preserves the old model.
        bindings_path = output.with_suffix('.bindings.json')
        bindings_temporary = Path(temporary) / 'bindings.json'
        bindings_temporary.write_text(json.dumps(bindings, sort_keys=True) + '\n')
        os.replace(candidate, output)
        os.replace(bindings_temporary, bindings_path)
    report.update(bytes=output.stat().st_size, seconds=round(monotonic() - started, 3))
    output.with_suffix('.report.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return report


class Repository:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.db = sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)
        self.bindings = json.loads(self.path.with_suffix('.bindings.json').read_text())
        self.metadata = dict(self.db.execute('SELECT key,value FROM metadata'))
        if self.metadata.get('schemaVersion') != '1': raise ValueError('Unsupported relationship schema')

    def close(self):
        self.db.close()

    def label(self, path):
        path = Path(path).resolve()
        if str(path) in self.bindings['inputs']: return self.bindings['inputs'][str(path)]
        try: return 'state/' + path.relative_to(self.bindings['state']).as_posix()
        except ValueError: return None

    def contains(self, path):
        label = self.label(path)
        return label is not None and self.db.execute('SELECT 1 FROM roots WHERE path=?', (label,)).fetchone() is not None

    def read(self, path):
        label = self.label(path)
        row = self.db.execute('SELECT payload,sha256 FROM roots WHERE path=?', (label,)).fetchone()
        if row is None: raise ValueError(f'Missing relationship source view: {label}')
        if hashlib.sha256(row[0].encode()).digest() != row[1]:
            raise ValueError('Relationship root checksum mismatch')
        # One indexed traversal fetches an entire requested source view, avoiding
        # a SQL query per ballot while keeping memory bounded to that view.
        nodes = self.db.execute('''WITH RECURSIVE reachable(id) AS (
          SELECT child FROM root_edges WHERE path=? UNION
          SELECT edges.child FROM edges JOIN reachable ON edges.parent=reachable.id)
          SELECT id,payload,sha256 FROM entity_views JOIN reachable USING(id)''', (label,)).fetchall()
        bodies = {}
        for identity, payload, checksum in nodes:
            if hashlib.sha256(payload.encode()).digest() != checksum:
                raise ValueError('Relationship entity checksum mismatch')
            bodies[identity] = json.loads(payload)
        visiting = set()
        def expand(value):
            if isinstance(value, dict):
                if set(value) == {'$ref'}:
                    identity = value['$ref']
                    if identity not in bodies or identity in visiting:
                        raise ValueError('Missing or cyclic relationship reference')
                    visiting.add(identity)
                    result = expand(bodies[identity]); visiting.remove(identity)
                    return result
                return {key: expand(child) for key, child in value.items()}
            if isinstance(value, list): return [expand(child) for child in value]
            return value
        return expand(json.loads(row[0]))

    def related(self, identity, role=None):
        """Join stable source identities without expanding any entity payloads."""
        session, kind, source_id = identity.split('/', 2)
        if session != self.metadata['sessionId']:
            raise ValueError('Relationship identity has the wrong session')
        owner = self.db.execute('SELECT id FROM entities WHERE kind=? AND source_id=?', (kind, source_id)).fetchone()
        if owner is None: return []
        rows = self.db.execute('''SELECT l.role,target.identity FROM links l
          JOIN identities target ON target.id=l.target WHERE l.owner=? UNION
          SELECT e.position,target.identity FROM entity_views parent
          JOIN edges e ON e.parent=parent.id JOIN entity_views child ON child.id=e.child
          JOIN identities target ON target.id=child.entity_id WHERE parent.entity_id=?''', (owner[0], owner[0])).fetchall()
        return sorted({(position, target) for position, target in rows
                       if role is None or position == role or position.startswith('/' + role + '/') or position == '/' + role})

    def bill_records(self, state, session_id):
        if int(self.metadata['sessionId']) != session_id or Path(state).resolve() != Path(self.bindings['state']):
            raise ValueError('Relationship repository has the wrong session/source root')
        prefix = f'state/sessions/{session_id}/bills/records/'
        paths = self.db.execute('SELECT path FROM roots WHERE substr(path,1,?)=? ORDER BY path', (len(prefix), prefix)).fetchall()
        return ((Path(path).name, self.read(Path(state) / path.removeprefix('state/'))) for (path,) in paths)


_repository = None
_repository_key = None


def close_active():
    global _repository, _repository_key
    if _repository is not None:
        _repository.close()
    _repository = _repository_key = None


def active():
    global _repository, _repository_key
    path = os.environ.get(ENVIRONMENT)
    if not path:
        close_active()
        return None
    key = (str(Path(path).resolve()), Path(path).stat().st_ino)
    if key != _repository_key:
        close_active()
        _repository = Repository(path)
        _repository_key = key
    return _repository


atexit.register(close_active)


def managed(label):
    if not label: return False
    return label.startswith('input/') or label == 'state/legislators/lookup.json' or any(
        part in label for part in ['/bills/records/', '/votes/', '/executive-actions/', '/hearings/', '/documents/metadata/'])


def source_json(path):
    repository = active()
    if repository and (repository.contains(path) or managed(repository.label(path))): return repository.read(path)
    return json.loads(Path(path).read_text(encoding='utf-8'))


def source_exists(path):
    repository = active()
    return repository.contains(path) if repository and repository.label(path) is not None else Path(path).exists()


def source_csv(path):
    repository = active()
    if repository and (repository.contains(path) or managed(repository.label(path))): return repository.read(path)
    with Path(path).open(encoding='utf-8', newline='') as source: return list(csv.DictReader(source))


def bill_records(state, session_id):
    repository = active()
    if repository: return repository.bill_records(state, session_id)
    root = Path(state) / 'sessions' / str(session_id) / 'bills/records'
    if not root.exists(): raise FileNotFoundError(f'missing state bill records: {root}')
    return ((path.name, json.loads(path.read_text())) for path in sorted(root.glob('*.json')))


def main():
    from packages.interface.session import DEFAULT_SESSION_CONFIG, load_session_config
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=ROOT / 'packages/interface/state')
    parser.add_argument('--session-config', type=Path, default=DEFAULT_SESSION_CONFIG)
    parser.add_argument('--output', type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()
    config = load_session_config(args.session_config)
    print(json.dumps(build_repository(args.state, config.session_id, args.output,
          roster_path=config.input_files.get('lawmakerRoster'), committees_path=config.input_files.get('committees', ROOT / 'inputs/committees/committees.csv')), indent=2))


if __name__ == '__main__': main()
