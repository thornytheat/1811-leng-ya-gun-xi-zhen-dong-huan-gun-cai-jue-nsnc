import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import rolling_Record
from ..profile import rolling_FIELDS, rolling_AREA_NAMES, rolling_CLASSIFICATION

rolling_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
rolling_SCHEMA = rolling_BASE_COLUMNS + tuple(field[0] for field in rolling_FIELDS)

class rolling_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def rolling_timestamp(value, field):
    try:
        rolling_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if rolling_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as rolling_error:
        raise rolling_InvalidRow('BAD_TIMESTAMP', field) from rolling_error
    return rolling_result.astimezone(timezone.utc)


def number(value, field):
    rolling_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in rolling_normalized:
        rolling_groups = rolling_normalized.partition('.')[0].split(',')
        if not (1 <= len(rolling_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in rolling_groups[1:])):
            raise rolling_InvalidRow('BAD_NUMBER', field)
    try:
        rolling_result = float(rolling_normalized.replace(',', ''))
    except ValueError as rolling_error:
        raise rolling_InvalidRow('BAD_NUMBER', field) from rolling_error
    if not math.isfinite(rolling_result):
        raise rolling_InvalidRow('NONFINITE_READING', field)
    return rolling_result


def rolling_decode(payload):
    for rolling_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(rolling_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def rolling_parse_rows(payload):
    rows = csv.reader(io.StringIO(rolling_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(rolling_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as rolling_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from rolling_error


def rolling_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise rolling_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise rolling_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in rolling_AREA_NAMES:
        raise rolling_InvalidRow('UNKNOWN_AREA', area)
    rolling_happened = rolling_timestamp(raw['happened'], 'happened')
    rolling_received = rolling_timestamp(raw['received'], 'received')
    if rolling_received < rolling_happened:
        raise rolling_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    rolling_rev = raw['revision'].strip()
    if not rolling_rev.isascii() or not rolling_rev.isdecimal() or not 1 <= int(rolling_rev) <= 9999:
        raise rolling_InvalidRow('BAD_REVISION', reference)
    rolling_resolved = rolling_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    rolling_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if rolling_resolved is not None and rolling_resolved < rolling_happened:
        raise rolling_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (rolling_resolved is None) != (rolling_outcome is None):
        raise rolling_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (rolling_CLASSIFICATION or rolling_outcome is None)):
        raise rolling_InvalidRow('BAD_CENSORING', reference)
    if rolling_outcome is not None and (rolling_outcome < 0 or (rolling_CLASSIFICATION and rolling_outcome not in (0., 1.))):
        raise rolling_InvalidRow('OUTCOME_RANGE', reference)
    readings = rolling_parse_readings(raw)
    return rolling_Record(reference, area, rolling_happened, rolling_received, int(rolling_rev), rolling_resolved, rolling_outcome, readings, row, raw['censored']=='1')


def rolling_parse_readings(raw):
    rolling_rms_band = number(raw['rms_band'], 'rms_band')
    if not 0 <= rolling_rms_band <= 224:
        raise rolling_InvalidRow("READING_RANGE", '振动均方根')
    rolling_oil_heat = number(raw['oil_heat'], 'oil_heat')
    if not 0 <= rolling_oil_heat <= 184:
        raise rolling_InvalidRow("READING_RANGE", '轴承油温增量')
    rolling_strip_speed = number(raw['strip_speed'], 'strip_speed')
    if not 0 <= rolling_strip_speed <= 384:
        raise rolling_InvalidRow("READING_RANGE", '带钢速度档')
    rolling_run_hours = number(raw['run_hours'], 'run_hours')
    if not 0 <= rolling_run_hours <= 400:
        raise rolling_InvalidRow("READING_RANGE", '辊系服役时长')
    return rolling_rms_band, rolling_oil_heat, rolling_strip_speed, rolling_run_hours
