from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from .contracts import rolling_Receipt, rolling_ReplayConflict, rolling_StalePlan
from .wire import rolling_canonical_json, rolling_fingerprint, rolling_export_plan


class rolling_ReceiptStore:
    def __init__(self,path):
        self.path = str(path)
        with closing(self.connect()) as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS runbook(
                revision INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                operator TEXT NOT NULL, issued_at TEXT NOT NULL, document TEXT NOT NULL, supersedes TEXT)''')

    def connect(self):
        connection = sqlite3.connect(self.path,timeout=12,isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def hydrate(row):
        if row is None:
            return None
        return rolling_Receipt(row['revision'],row['fingerprint'],row['operator'],row['issued_at'],
                       json.loads(row['document']),row['supersedes'])

    def latest(self):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())

    def revision(self, number):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook WHERE revision=?',(number,)).fetchone())

    def timeline(self):
        with closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute(
                'SELECT revision, fingerprint,operator,issued_at,supersedes FROM runbook ORDER BY revision DESC')]

    def publish(self,key,operator,expected,content):
        operator = operator.strip()
        if not 4 <= len(key) <= 96 or not 1 <= len(operator) <= 64:
            raise ValueError('签发人或重放标识格式错误')
        identity = rolling_fingerprint(content)
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = self.hydrate(connection.execute('SELECT * FROM runbook WHERE key=?',(key,)).fetchone())
            if existing:
                if existing.fingerprint != identity or existing.operator != operator:
                    raise rolling_ReplayConflict('重放标识已绑定其他内容')
                return existing, False
            current = self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())
            version = current.revision if current else 0
            if expected != version:
                raise rolling_StalePlan(f'当前签发版本为 {version}')
            issued = datetime.now(timezone.utc).isoformat()
            supersedes = current.fingerprint if current else None
            receipt = rolling_Receipt(version+1,identity,operator,issued,content,supersedes)
            connection.execute('INSERT INTO runbook VALUES (?,?,?,?,?,?,?)',
                               (receipt.revision,key,identity,operator,issued,rolling_canonical_json(content),supersedes))
            return receipt, True


def rolling_verify_receipt_chain(store):
    rolling_index = list(reversed(store.timeline()))
    rolling_previous = None
    rolling_issues = []
    for rolling_counter, rolling_descriptor in enumerate(rolling_index,1):
        row = store.revision(rolling_descriptor['revision'])
        if row.revision!=rolling_counter:
            rolling_issues.append(f'REVISION_GAP:{row.revision}')
        if row.supersedes!=rolling_previous:
            rolling_issues.append(f'SUPERSEDES_MISMATCH:{row.revision}')
        if row.fingerprint!=rolling_fingerprint(row.payload):
            rolling_issues.append(f'PAYLOAD_MISMATCH:{row.revision}')
        rolling_previous = row.fingerprint
    return {'healthy':len(rolling_issues)==0,'versions':len(rolling_index),'last':rolling_previous,'violations':rolling_issues}


def rolling_signed_batch_totals(store,revision):
    from collections import defaultdict
    row = store.revision(revision)
    if row is None:
        return None
    if not {'queue','summary'} <= row.payload.keys():
        raise ValueError('签发回执没有方案清单')
    rolling_numbers = defaultdict(int)
    rolling_state_count = defaultdict(int)
    rolling_references = set()
    for rolling_item in row.payload['queue']:
        if rolling_item['reference'] in rolling_references:
            raise ValueError('签发快照含同号单据')
        rolling_references.add(rolling_item['reference'])
        rolling_numbers[rolling_item['area']] += rolling_item['units']
        rolling_state_count[rolling_item['state']] += 1
    source = row.payload['summary']
    rolling_cons = source['used']==sum(rolling_numbers.values()) and len(rolling_references)==source['total']
    return {'revision':revision,'fingerprint':row.fingerprint,'cleared':rolling_cons,
            'by_area':dict(rolling_numbers),'states':dict(rolling_state_count),'total':len(rolling_references),
            'capacity':source['capacity'],'remaining':source['remaining']}


def rolling_signed_review_queue(store,revision):
    rolling_signed = store.revision(revision)
    if rolling_signed is None:
        return None
    return sorted((rolling_entry for rolling_entry in rolling_signed.payload['queue'] if rolling_entry['state']=='manual'),
                  key=lambda rolling_item:(rolling_item['deadline'],rolling_item['area'],rolling_item['reference']))
