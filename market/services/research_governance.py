"""Append-only research control; historical research never authorizes serving.

This is a control ledger, not a model runtime. No SQL model flags are promoted.
The separate prospective schema permits research shadow only. Qualification
evidence and production approval remain separate, unfulfilled prerequisites.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import re

from market.services.research_price_store import ResearchPriceStore, _utc
from market.services.research_release import audit_release, POLICY


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_lifecycle_event (
    id INTEGER PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE,
    intent_sha256 TEXT NOT NULL,
    event_json TEXT NOT NULL,
    event_sha256 TEXT NOT NULL
);
"""
ACTION_REASONS = {
    'register': 'candidate_registration', 'review': 'evidence_review',
    'shadow': 'shadow_requested', 'publish': 'publication_requested',
    'disable': 'operator_disable', 'rollback': 'rollback_to_no_recommendation',
    'retire': 'operator_retire',
}
ZERO = '0' * 64
MAX_EVENTS = 10000
MAX_BYTES = 10_000_000


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def key_of(identity):
    return tuple(identity[field] for field in ('model_id', 'version', 'horizon'))


class ResearchGovernance(ResearchPriceStore):
    def initialize(self):
        # A separate SQLite file: never add control tables to a model registry.
        with self._connect('rwc') as connection:
            tables={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables - {'research_lifecycle_event'}:
                raise ValueError('Governance ledger contains unrelated tables')
            connection.executescript(SCHEMA)

    @staticmethod
    def _read(connection):
        count, size = connection.execute('''SELECT COUNT(*),
            COALESCE(SUM(LENGTH(event_json)),0) FROM research_lifecycle_event''').fetchone()
        if count > MAX_EVENTS or size > MAX_BYTES:
            raise ValueError('Governance inspection budget exceeded')
        rows = connection.execute('''SELECT id,request_id,intent_sha256,event_json,event_sha256
            FROM research_lifecycle_event ORDER BY id''').fetchall()
        events, heads, previous = [], {}, ZERO
        for index, (event_id, request_id, intent_hash, raw, event_hash) in enumerate(rows, 1):
            if event_id != index or hashlib.sha256(raw.encode()).hexdigest() != event_hash:
                raise ValueError('Governance event integrity check failed')
            event = json.loads(raw)
            identity = key_of(event['intent']['identity'])
            old = heads.get(identity)
            intent=ResearchGovernance._intent(
                event['intent']['identity'],event['intent']['action'],
                event['intent']['expected_revision'],event['intent']['actor'])
            action=intent['action']
            target={'register':'candidate','disable':'disabled','rollback':'disabled','retire':'retired',
                    'shadow':'shadow',
                    'review':'rejected' if event['audit']['blockers'] else 'reviewed'}.get(action)
            policy_hash=hashlib.sha256(json.dumps(event['policy_document'],sort_keys=True).encode()).hexdigest()
            if (digest(event['intent']) != intent_hash or event['request_id'] != request_id
                    or intent != event['intent']
                    or event['previous_event_sha256'] != previous
                    or event['revision'] != (old['revision'] + 1 if old else 1)
                    or event['from_state'] != (old['state'] if old else None)
                    or event['intent']['expected_revision'] != event['revision'] - 1
                    or event['policy_sha256'] != policy_hash
                    or event['audit']['policy_sha256'] != policy_hash
                    or target is None or event['state'] != target
                    or re.fullmatch('[a-f0-9]{64}',event['artifact_sha256']) is None
                    or re.fullmatch('[a-f0-9]{64}',event['manifest_sha256']) is None
                    or event['servable'] is not False):
                raise ValueError('Governance event chain or state is inconsistent')
            if events and event['recorded_at'] < events[-1]['recorded_at']:
                raise ValueError('Governance timestamps moved backwards')
            # Timestamps must remain aware and canonical; lexical comparison is UTC.
            if _utc(datetime.fromisoformat(event['recorded_at'])) != event['recorded_at']:
                raise ValueError('Governance timestamp is invalid')
            previous = event_hash
            result = {**event, 'event_sha256': event_hash}
            heads[identity] = result
            events.append(result)
        return events, heads, previous

    def history(self):
        if not self.path.exists():
            return []
        with self._connect('ro') as connection:
            connection.execute('BEGIN')
            events, _, _ = self._read(connection)
        return events

    @contextmanager
    def locked_history(self):
        """Hold control writers until the caller's prediction transaction ends.

        A read transaction alone does not exclude writers in WAL mode. Reserve
        the writer slot without adding events or creating a missing ledger.
        New predictions always acquire this lock before their own write lock.
        """
        with self._connect('rw') as connection:
            connection.execute('BEGIN IMMEDIATE')
            events, _, _ = self._read(connection)
            yield events

    @staticmethod
    def _run(registry, identity):
        matches = [run for run in registry.status() if key_of(run) == key_of(identity)]
        if len(matches) != 1:
            raise ValueError('Registered immutable artifact is unavailable')
        return matches[0]

    @staticmethod
    def _intent(identity, action, expected_revision, actor):
        if (action not in ACTION_REASONS or type(expected_revision) is not int
                or not 0 <= expected_revision <= 10000
                or not isinstance(actor, str) or re.fullmatch(r'[a-zA-Z0-9_.-]{1,40}', actor) is None):
            raise ValueError('Invalid governance action, revision or actor identifier')
        if (not isinstance(identity, dict) or set(identity) != {'model_id','version','horizon'}
                or any(not isinstance(identity[field],str) or not 1 <= len(identity[field]) <= 150
                       for field in ('model_id','version'))
                or type(identity['horizon']) is not int or identity['horizon'] not in {1,3,5,126,252}):
            raise ValueError('Invalid governance model identity')
        return dict(identity=identity, action=action, expected_revision=expected_revision,
                    actor=actor, reason_code=ACTION_REASONS[action])

    @staticmethod
    def _decision(run, old, intent):
        state = old['state'] if old else None
        if intent['expected_revision'] != (old['revision'] if old else 0):
            raise ValueError('Governance revision changed; reload before retrying')
        audit = audit_release(run)
        action = intent['action']
        allowed = {
            'register': {None,'rejected','disabled'}, 'review': {'candidate','shadow'},
            'shadow': {'candidate'}, 'publish': {'qualified'},
            'disable': {'candidate','rejected','reviewed','shadow','qualified','serving','disabled'},
            'rollback': {'candidate','rejected','reviewed','shadow','qualified','serving','disabled'},
            'retire': {'candidate','rejected','reviewed','shadow','qualified','serving','disabled'},
        }
        blockers = []
        if state not in allowed[action]:
            blockers.append('invalid_lifecycle_transition')
        # Existing frozen folds, evaluation summaries and limit selectors do not
        # constitute a reviewed prospective runtime or an approval certificate.
        if action == 'shadow':
            runtime_ready=False
            if run['artifact_kind']=='shadow_model_json':
                from market.services.research_shadow_models import validate_shadow_model,timestamp
                validate_shadow_model(run['report'])
                now=datetime.now(timezone.utc)
                runtime_ready=timestamp(run['report']['trained_at'])<=now<timestamp(run['report']['expires_at'])
            if not runtime_ready:
                blockers.append('prospective_runtime_contract_not_registered')
        if action == 'publish':
            blockers.extend(audit['blockers'])
            blockers.append('production_serving_runtime_not_implemented')
            blockers.append('production_approval_not_recorded')
        target = {
            'register': 'candidate', 'shadow': 'shadow', 'publish': 'serving',
            'disable': 'disabled', 'rollback': 'disabled', 'retire': 'retired',
            'review': 'rejected' if audit['blockers'] else 'reviewed',
        }[action]
        return dict(state=target, allowed=not blockers, blockers=list(dict.fromkeys(blockers)),
                    audit=audit, from_state=state)

    def plan(self, registry, *, identity, action, expected_revision, actor='operator'):
        if self.path == registry.path:
            raise ValueError('Governance ledger must be separate from model registry')
        intent = self._intent(identity, action, expected_revision, actor)
        run = self._run(registry, identity)
        events = self.history()
        old = next((event for event in reversed(events)
                    if key_of(event['intent']['identity']) == key_of(identity)), None)
        if old and (old['artifact_sha256'] != run['artifact_sha256']
                    or old['manifest_sha256'] != run['manifest_sha256']):
            raise ValueError('Reviewed artifact or manifest changed')
        decision = self._decision(run, old, intent)
        return dict(intent=intent, **decision, dry_run=True, changed=False,
                    production_predictions_enabled=False)

    def transition(self, registry, *, identity, action, expected_revision, request_id, actor='operator'):
        if self.path == registry.path:
            raise ValueError('Governance ledger must be separate from model registry')
        if not isinstance(request_id, str) or re.fullmatch('[a-f0-9]{32}', request_id) is None:
            raise ValueError('A 32-character hexadecimal idempotency key is required')
        intent = self._intent(identity, action, expected_revision, actor)
        run = self._run(registry, identity)
        with self._connect('rw') as connection:
            connection.execute('BEGIN IMMEDIATE')
            events, heads, previous = self._read(connection)
            old = heads.get(key_of(identity))
            if old and (old['artifact_sha256'] != run['artifact_sha256']
                        or old['manifest_sha256'] != run['manifest_sha256']):
                raise ValueError('Reviewed artifact or manifest changed')
            replay = next((event for event in events if event['request_id'] == request_id), None)
            if replay:
                if replay['intent'] != intent:
                    raise ValueError('Idempotency key already has different governance intent')
                return False, replay
            decision = self._decision(run, old, intent)
            if not decision['allowed']:
                raise ValueError('Governance action blocked: ' + ','.join(decision['blockers']))
            event = dict(intent=intent, request_id=request_id, revision=expected_revision+1,
                         state=decision['state'], from_state=decision['from_state'],
                         recorded_at=_utc(datetime.now(timezone.utc)),
                         artifact_sha256=run['artifact_sha256'], manifest_sha256=run['manifest_sha256'],
                         policy_document=dict(POLICY),policy_sha256=decision['audit']['policy_sha256'],
                         audit=decision['audit'],
                         previous_event_sha256=previous, servable=False)
            if (events and event['recorded_at'] < events[-1]['recorded_at']
                    or _utc(datetime.fromisoformat(run['created_at'])) > event['recorded_at']):
                raise ValueError('Governance clock or artifact timestamp is inconsistent')
            raw = encoded(event)
            size=connection.execute('SELECT COALESCE(SUM(LENGTH(event_json)),0) FROM research_lifecycle_event').fetchone()[0]
            if len(events) >= MAX_EVENTS or size+len(raw) > MAX_BYTES:
                raise ValueError('Governance inspection budget exceeded')
            event_hash = hashlib.sha256(raw.encode()).hexdigest()
            connection.execute('''INSERT INTO research_lifecycle_event
                (request_id,intent_sha256,event_json,event_sha256) VALUES (?,?,?,?)''',
                (request_id,digest(intent),raw,event_hash))
        return True, {**event, 'event_sha256':event_hash}
