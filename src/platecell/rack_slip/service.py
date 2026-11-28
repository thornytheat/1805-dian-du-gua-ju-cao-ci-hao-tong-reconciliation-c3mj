from collections import defaultdict
from hashlib import sha256
from .contracts import plating_ImportBatch, plating_Rejection
from .parser import plating_InvalidRow, plating_parse_rows, plating_parse_ticket


def plating_reconcile_delivery(payload):
    plating_indexed = defaultdict(list)
    plating_quarantine = []
    plating_delivery_count = 0
    for row, header, values in plating_parse_rows(payload):
        plating_delivery_count += 1
        if tuple(values) == header:
            plating_quarantine.append(plating_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        plating_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            plating_record = plating_parse_ticket(row, header, values)
        except plating_InvalidRow as plating_error:
            plating_quarantine.append(plating_Rejection(row, plating_candidate[:48], plating_error.code, str(plating_error)))
        else:
            plating_indexed[plating_record.identity()].append(plating_record)
    plating_accepted = []
    for key, plating_versions in sorted(plating_indexed.items()):
        plating_branches = {item.payload() for item in plating_versions}
        if len(plating_branches) == 1:
            plating_accepted.append(plating_versions[0])
            plating_rejected = plating_versions[1:]
            code = 'REDELIVERY'
        else:
            plating_rejected = plating_versions
            code = 'REVISION_CONFLICT'
        for plating_record in plating_rejected:
            plating_quarantine.append(plating_Rejection(plating_record.row, key[0], code, f'修订 {key[1]}'))
    plating_result = plating_ImportBatch(tuple(plating_accepted), tuple(sorted(plating_quarantine, key=lambda item: item.row)),
                         plating_delivery_count, sha256(payload).hexdigest())
    if not plating_result.reconciles:
        raise ValueError('导入笔数未对平')
    return plating_result
