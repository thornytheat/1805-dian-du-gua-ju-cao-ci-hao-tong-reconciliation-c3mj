from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from platecell.plating_issuebook.service import plating_ReceiptStore,plating_export_plan,plating_fingerprint
from platecell.plating_issuebook.contracts import plating_StalePlan,plating_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    plating_result=plating_export_plan(plan,key)
    rows=list(DictReader(StringIO(plating_result.contents.decode('utf-8-sig'))))
    assert len(rows)==plating_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(plating_result.contents).hexdigest()==plating_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=plating_ReceiptStore(tmp_path/'book.db')
    plating_first,plating_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    plating_again,plating_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert plating_first==plating_again and plating_fresh and not plating_replayed
    plating_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert plating_next_row.revision==2 and plating_next_row.supersedes==plating_first.fingerprint
    assert store.revision(1)==plating_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    plating_different,_,_=session.preview(0)
    assert before!=plating_different
    assert before==session.preview()[0]
    assert plating_fingerprint({'b':2,'a':1})==plating_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=plating_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(plating_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=plating_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except plating_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as plating_workers:
        plating_results=list(plating_workers.map(perform,range(3)))
    assert plating_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=plating_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    plating_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert plating_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from platecell.plating_issuebook.service import plating_verify_receipt_chain
    store=plating_ReceiptStore(tmp_path/'book.db')
    plating_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert plating_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as plating_conn:
        plating_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',plating_original.revision))
    plating_audit=plating_verify_receipt_chain(store)
    assert not plating_audit['healthy']
    assert plating_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from platecell.plating_issuebook.service import plating_signed_batch_totals,plating_signed_review_queue
    store=plating_ReceiptStore(tmp_path/'book.db')
    plating_signed=session.document()
    plating_entry,_=store.publish('docket-check','测试复核员',0,plating_signed)
    report=plating_signed_batch_totals(store,plating_entry.revision)
    assert report['cleared'] and report['total']==plating_signed['summary']['total']
    assert sum(report['by_area'].values())==plating_signed['summary']['used']
    plating_jobs=plating_signed_review_queue(store,plating_entry.revision)
    assert all(row['state']=='manual' for row in plating_jobs)
    assert len(plating_jobs)==plating_signed['summary']['states']['manual']
    assert plating_signed_batch_totals(store,77) is None
    assert plating_signed_review_queue(store,77) is None
