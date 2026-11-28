import csv
import io
import json
from hashlib import sha256
from .contracts import plating_Export


def plating_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def plating_fingerprint(payload):
    return sha256(plating_canonical_json(payload).encode()).hexdigest()


def plating_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def plating_export_plan(plan, reference):
    plating_buffer = io.StringIO(newline='')
    plating_writer = csv.writer(plating_buffer,lineterminator='\r\n')
    plating_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for plating_entry in plan.queue:
        item = plating_entry.candidate
        plating_writer.writerow([plating_cell(item.reference),plating_cell(item.area),item.prediction,*item.band,item.source_revision,
                         plating_entry.state,plating_entry.units,'|'.join(plating_entry.resolution)])
    plating_contents = plating_buffer.getvalue().encode('utf-8-sig')
    return plating_Export(plating_contents,'platecell-'+reference[:12]+'.csv',sha256(plating_contents).hexdigest(),len(plan.queue))
