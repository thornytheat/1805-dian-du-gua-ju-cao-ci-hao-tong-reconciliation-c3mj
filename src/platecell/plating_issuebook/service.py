from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from .contracts import plating_Receipt, plating_ReplayConflict, plating_StalePlan
from .wire import plating_canonical_json, plating_fingerprint, plating_export_plan


class plating_ReceiptStore:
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
        return plating_Receipt(row['revision'],row['fingerprint'],row['operator'],row['issued_at'],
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
        identity = plating_fingerprint(content)
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = self.hydrate(connection.execute('SELECT * FROM runbook WHERE key=?',(key,)).fetchone())
            if existing:
                if existing.fingerprint != identity or existing.operator != operator:
                    raise plating_ReplayConflict('重放标识已绑定其他内容')
                return existing, False
            current = self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())
            version = current.revision if current else 0
            if expected != version:
                raise plating_StalePlan(f'当前签发版本为 {version}')
            issued = datetime.now(timezone.utc).isoformat()
            supersedes = current.fingerprint if current else None
            receipt = plating_Receipt(version+1,identity,operator,issued,content,supersedes)
            connection.execute('INSERT INTO runbook VALUES (?,?,?,?,?,?,?)',
                               (receipt.revision,key,identity,operator,issued,plating_canonical_json(content),supersedes))
            return receipt, True


def plating_verify_receipt_chain(store):
    plating_index = list(reversed(store.timeline()))
    plating_previous = None
    plating_issues = []
    for plating_counter, plating_descriptor in enumerate(plating_index,1):
        row = store.revision(plating_descriptor['revision'])
        if row.revision!=plating_counter:
            plating_issues.append(f'REVISION_GAP:{row.revision}')
        if row.supersedes!=plating_previous:
            plating_issues.append(f'SUPERSEDES_MISMATCH:{row.revision}')
        if row.fingerprint!=plating_fingerprint(row.payload):
            plating_issues.append(f'PAYLOAD_MISMATCH:{row.revision}')
        plating_previous = row.fingerprint
    return {'healthy':len(plating_issues)==0,'versions':len(plating_index),'last':plating_previous,'violations':plating_issues}


def plating_signed_batch_totals(store,revision):
    from collections import defaultdict
    row = store.revision(revision)
    if row is None:
        return None
    if not {'queue','summary'} <= row.payload.keys():
        raise ValueError('签发回执没有方案清单')
    plating_numbers = defaultdict(int)
    plating_state_count = defaultdict(int)
    plating_references = set()
    for item in row.payload['queue']:
        if item['reference'] in plating_references:
            raise ValueError('签发快照含同号单据')
        plating_references.add(item['reference'])
        plating_numbers[item['area']] += item['units']
        plating_state_count[item['state']] += 1
    source = row.payload['summary']
    plating_cons = source['used']==sum(plating_numbers.values()) and len(plating_references)==source['total']
    return {'revision':revision,'fingerprint':row.fingerprint,'cleared':plating_cons,
            'by_area':dict(plating_numbers),'states':dict(plating_state_count),'total':len(plating_references),
            'capacity':source['capacity'],'remaining':source['remaining']}


def plating_signed_review_queue(store,revision):
    plating_signed = store.revision(revision)
    if plating_signed is None:
        return None
    return sorted((plating_entry for plating_entry in plating_signed.payload['queue'] if plating_entry['state']=='manual'),
                  key=lambda item:(item['deadline'],item['area'],item['reference']))
