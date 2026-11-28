import csv
import io
import json
from hashlib import sha256
from .contracts import rolling_Export


def rolling_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def rolling_fingerprint(payload):
    return sha256(rolling_canonical_json(payload).encode()).hexdigest()


def rolling_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def rolling_export_plan(plan, reference):
    rolling_buffer = io.StringIO(newline='')
    rolling_writer = csv.writer(rolling_buffer,lineterminator='\r\n')
    rolling_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for rolling_entry in plan.queue:
        rolling_item = rolling_entry.candidate
        rolling_writer.writerow([rolling_cell(rolling_item.reference),rolling_cell(rolling_item.area),rolling_item.prediction,*rolling_item.band,rolling_item.source_revision,
                         rolling_entry.state,rolling_entry.units,'|'.join(rolling_entry.resolution)])
    rolling_contents = rolling_buffer.getvalue().encode('utf-8-sig')
    return rolling_Export(rolling_contents,'millbearing-'+reference[:12]+'.csv',sha256(rolling_contents).hexdigest(),len(plan.queue))
