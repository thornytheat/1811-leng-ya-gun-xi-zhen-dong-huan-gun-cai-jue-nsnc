from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from millbearing.maintenance_permit.service import rolling_ReceiptStore,rolling_export_plan,rolling_fingerprint
from millbearing.maintenance_permit.contracts import rolling_StalePlan,rolling_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    rolling_result=rolling_export_plan(plan,key)
    rows=list(DictReader(StringIO(rolling_result.contents.decode('utf-8-sig'))))
    assert len(rows)==rolling_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(rolling_result.contents).hexdigest()==rolling_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=rolling_ReceiptStore(tmp_path/'book.db')
    rolling_first,rolling_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    rolling_again,rolling_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert rolling_first==rolling_again and rolling_fresh and not rolling_replayed
    rolling_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert rolling_next_row.revision==2 and rolling_next_row.supersedes==rolling_first.fingerprint
    assert store.revision(1)==rolling_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    rolling_different,_,_=session.preview(0)
    assert before!=rolling_different
    assert before==session.preview()[0]
    assert rolling_fingerprint({'b':2,'a':1})==rolling_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=rolling_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(rolling_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=rolling_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except rolling_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as rolling_workers:
        rolling_results=list(rolling_workers.map(perform,range(3)))
    assert rolling_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=rolling_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    rolling_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert rolling_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from millbearing.maintenance_permit.service import rolling_verify_receipt_chain
    store=rolling_ReceiptStore(tmp_path/'book.db')
    rolling_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert rolling_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as rolling_conn:
        rolling_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',rolling_original.revision))
    rolling_audit=rolling_verify_receipt_chain(store)
    assert not rolling_audit['healthy']
    assert rolling_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from millbearing.maintenance_permit.service import rolling_signed_batch_totals,rolling_signed_review_queue
    store=rolling_ReceiptStore(tmp_path/'book.db')
    rolling_signed=session.document()
    rolling_entry,_=store.publish('docket-check','测试复核员',0,rolling_signed)
    report=rolling_signed_batch_totals(store,rolling_entry.revision)
    assert report['cleared'] and report['total']==rolling_signed['summary']['total']
    assert sum(report['by_area'].values())==rolling_signed['summary']['used']
    rolling_jobs=rolling_signed_review_queue(store,rolling_entry.revision)
    assert all(row['state']=='manual' for row in rolling_jobs)
    assert len(rolling_jobs)==rolling_signed['summary']['states']['manual']
    assert rolling_signed_batch_totals(store,77) is None
    assert rolling_signed_review_queue(store,77) is None
