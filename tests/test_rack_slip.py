from io import StringIO
import csv
import pytest
from platecell.workflow import plating_DEFAULT_INPUT
from platecell.rack_slip.service import plating_reconcile_delivery
from platecell.rack_slip.parser import number,plating_timestamp,plating_InvalidRow


def test_delivery_conservation():
    plating_result = plating_reconcile_delivery(plating_DEFAULT_INPUT.read_bytes())
    assert plating_result.reconciles
    assert plating_result.delivery_count > 220
    assert len(plating_result.digest) == 64
    assert len({plating_entry.identity() for plating_entry in plating_result.rows}) == len(plating_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    plating_batch = plating_reconcile_delivery(plating_DEFAULT_INPUT.read_bytes())
    plating_conflicts = [row for row in plating_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(plating_conflicts)==2
    assert plating_conflicts[0].reference==plating_conflicts[1].reference
    assert all(plating_entry.reference!=plating_conflicts[0].reference for plating_entry in plating_batch.rows)


def test_duplicate_is_not_a_conflict():
    plating_batch = plating_reconcile_delivery(plating_DEFAULT_INPUT.read_bytes())
    plating_duplicate = next(row for row in plating_batch.rejected if row.reason=='REDELIVERY')
    plating_winning = [row for row in plating_batch.rows if row.reference==plating_duplicate.reference]
    assert len(plating_winning)==1 and plating_winning[0].row<plating_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(plating_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(plating_InvalidRow) as plating_error:
        number('NaN','outcome')
    assert plating_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert plating_timestamp('2025-04-08T08:00+08:00','received')==plating_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(plating_InvalidRow) as plating_error:
        plating_timestamp('2025-04-08T08:00','received')
    assert plating_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        plating_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(plating_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    plating_stream=StringIO(newline='')
    csv.writer(plating_stream).writerows([plating_entry[::-1] for plating_entry in source])
    plating_reversed_batch=plating_reconcile_delivery(plating_stream.getvalue().encode())
    plating_compare=StringIO(newline='')
    csv.writer(plating_compare).writerows(source)
    plating_original=plating_reconcile_delivery(plating_compare.getvalue().encode())
    assert [plating_entry.payload() for plating_entry in plating_reversed_batch.rows]==[plating_entry.payload() for plating_entry in plating_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    plating_delivery = plating_reconcile_delivery(plating_DEFAULT_INPUT.read_bytes())
    plating_repeated = [plating_entry for plating_entry in plating_delivery.rejected if plating_entry.reason=='REPEATED_HEADER']
    assert len(plating_repeated)==1
    assert plating_repeated[0].row==plating_delivery.delivery_count+1
    assert plating_repeated[0].reference==''


def test_legacy_export_is_readable():
    plating_original = plating_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = plating_reconcile_delivery(plating_original.encode('utf-8'))
    plating_legacy = plating_reconcile_delivery(plating_original.encode('gb18030'))
    assert plating_legacy.rows==expected.rows
    assert plating_legacy.rejected==expected.rejected
    assert plating_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with plating_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        plating_cols,plating_entry = [next(plating_feed) for plating_feed in [csv.reader(source),csv.reader(source)]]
    plating_entry[3]='2020-04-08T00:00Z'
    plating_output=StringIO(newline='')
    csv.writer(plating_output).writerows([plating_cols,plating_entry])
    plating_result=plating_reconcile_delivery(plating_output.getvalue().encode())
    assert plating_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert plating_result.reconciles and not plating_result.rows
