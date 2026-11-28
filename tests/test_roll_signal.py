from io import StringIO
import csv
import pytest
from millbearing.workflow import rolling_DEFAULT_INPUT
from millbearing.roll_signal.service import rolling_reconcile_delivery
from millbearing.roll_signal.parser import number,rolling_timestamp,rolling_InvalidRow


def test_delivery_conservation():
    rolling_result = rolling_reconcile_delivery(rolling_DEFAULT_INPUT.read_bytes())
    assert rolling_result.reconciles
    assert rolling_result.delivery_count > 220
    assert len(rolling_result.digest) == 64
    assert len({rolling_entry.identity() for rolling_entry in rolling_result.rows}) == len(rolling_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    rolling_batch = rolling_reconcile_delivery(rolling_DEFAULT_INPUT.read_bytes())
    rolling_conflicts = [row for row in rolling_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(rolling_conflicts)==2
    assert rolling_conflicts[0].reference==rolling_conflicts[1].reference
    assert all(rolling_entry.reference!=rolling_conflicts[0].reference for rolling_entry in rolling_batch.rows)


def test_duplicate_is_not_a_conflict():
    rolling_batch = rolling_reconcile_delivery(rolling_DEFAULT_INPUT.read_bytes())
    rolling_duplicate = next(row for row in rolling_batch.rejected if row.reason=='REDELIVERY')
    rolling_winning = [row for row in rolling_batch.rows if row.reference==rolling_duplicate.reference]
    assert len(rolling_winning)==1 and rolling_winning[0].row<rolling_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(rolling_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(rolling_InvalidRow) as rolling_error:
        number('NaN','outcome')
    assert rolling_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert rolling_timestamp('2025-04-08T08:00+08:00','received')==rolling_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(rolling_InvalidRow) as rolling_error:
        rolling_timestamp('2025-04-08T08:00','received')
    assert rolling_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        rolling_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(rolling_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    rolling_stream=StringIO(newline='')
    csv.writer(rolling_stream).writerows([rolling_entry[::-1] for rolling_entry in source])
    rolling_reversed_batch=rolling_reconcile_delivery(rolling_stream.getvalue().encode())
    rolling_compare=StringIO(newline='')
    csv.writer(rolling_compare).writerows(source)
    rolling_original=rolling_reconcile_delivery(rolling_compare.getvalue().encode())
    assert [rolling_entry.payload() for rolling_entry in rolling_reversed_batch.rows]==[rolling_entry.payload() for rolling_entry in rolling_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    rolling_delivery = rolling_reconcile_delivery(rolling_DEFAULT_INPUT.read_bytes())
    rolling_repeated = [rolling_entry for rolling_entry in rolling_delivery.rejected if rolling_entry.reason=='REPEATED_HEADER']
    assert len(rolling_repeated)==1
    assert rolling_repeated[0].row==rolling_delivery.delivery_count+1
    assert rolling_repeated[0].reference==''


def test_legacy_export_is_readable():
    rolling_original = rolling_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = rolling_reconcile_delivery(rolling_original.encode('utf-8'))
    rolling_legacy = rolling_reconcile_delivery(rolling_original.encode('gb18030'))
    assert rolling_legacy.rows==expected.rows
    assert rolling_legacy.rejected==expected.rejected
    assert rolling_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with rolling_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        rolling_cols,rolling_entry = [next(rolling_feed) for rolling_feed in [csv.reader(source),csv.reader(source)]]
    rolling_entry[3]='2020-04-08T00:00Z'
    rolling_output=StringIO(newline='')
    csv.writer(rolling_output).writerows([rolling_cols,rolling_entry])
    rolling_result=rolling_reconcile_delivery(rolling_output.getvalue().encode())
    assert rolling_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert rolling_result.reconciles and not rolling_result.rows
