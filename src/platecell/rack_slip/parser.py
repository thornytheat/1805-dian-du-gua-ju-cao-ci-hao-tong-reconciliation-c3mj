import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import plating_Record
from ..profile import plating_FIELDS, plating_AREA_NAMES, plating_CLASSIFICATION

plating_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
plating_SCHEMA = plating_BASE_COLUMNS + tuple(field[0] for field in plating_FIELDS)

class plating_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def plating_timestamp(value, field):
    try:
        plating_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if plating_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as plating_error:
        raise plating_InvalidRow('BAD_TIMESTAMP', field) from plating_error
    return plating_result.astimezone(timezone.utc)


def number(value, field):
    plating_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in plating_normalized:
        plating_groups = plating_normalized.partition('.')[0].split(',')
        if not (1 <= len(plating_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in plating_groups[1:])):
            raise plating_InvalidRow('BAD_NUMBER', field)
    try:
        plating_result = float(plating_normalized.replace(',', ''))
    except ValueError as plating_error:
        raise plating_InvalidRow('BAD_NUMBER', field) from plating_error
    if not math.isfinite(plating_result):
        raise plating_InvalidRow('NONFINITE_READING', field)
    return plating_result


def plating_decode(payload):
    for plating_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(plating_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def plating_parse_rows(payload):
    rows = csv.reader(io.StringIO(plating_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(plating_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as plating_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from plating_error


def plating_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise plating_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise plating_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in plating_AREA_NAMES:
        raise plating_InvalidRow('UNKNOWN_AREA', area)
    plating_happened = plating_timestamp(raw['happened'], 'happened')
    plating_received = plating_timestamp(raw['received'], 'received')
    if plating_received < plating_happened:
        raise plating_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    plating_rev = raw['revision'].strip()
    if not plating_rev.isascii() or not plating_rev.isdecimal() or not 1 <= int(plating_rev) <= 9999:
        raise plating_InvalidRow('BAD_REVISION', reference)
    plating_resolved = plating_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    plating_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if plating_resolved is not None and plating_resolved < plating_happened:
        raise plating_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (plating_resolved is None) != (plating_outcome is None):
        raise plating_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (plating_CLASSIFICATION or plating_outcome is None)):
        raise plating_InvalidRow('BAD_CENSORING', reference)
    if plating_outcome is not None and (plating_outcome < 0 or (plating_CLASSIFICATION and plating_outcome not in (0., 1.))):
        raise plating_InvalidRow('OUTCOME_RANGE', reference)
    readings = plating_parse_readings(raw)
    return plating_Record(reference, area, plating_happened, plating_received, int(plating_rev), plating_resolved, plating_outcome, readings, row, raw['censored']=='1')


def plating_parse_readings(raw):
    plating_rack_area = number(raw['rack_area'], 'rack_area')
    if not 0 <= plating_rack_area <= 544:
        raise plating_InvalidRow("READING_RANGE", '挂具有效面积')
    plating_amp_hours = number(raw['amp_hours'], 'amp_hours')
    if not 0 <= plating_amp_hours <= 448:
        raise plating_InvalidRow("READING_RANGE", '槽次安时')
    plating_conductivity = number(raw['conductivity'], 'conductivity')
    if not 0 <= plating_conductivity <= 192:
        raise plating_InvalidRow("READING_RANGE", '槽液导电指数')
    plating_rinse_count = number(raw['rinse_count'], 'rinse_count')
    if not 0 <= plating_rinse_count <= 131:
        raise plating_InvalidRow("READING_RANGE", '漂洗次数')
    return plating_rack_area, plating_amp_hours, plating_conductivity, plating_rinse_count
