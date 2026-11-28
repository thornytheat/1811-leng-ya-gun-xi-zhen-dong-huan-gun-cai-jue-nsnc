from collections import defaultdict
from hashlib import sha256
from .contracts import rolling_ImportBatch, rolling_Rejection
from .parser import rolling_InvalidRow, rolling_parse_rows, rolling_parse_ticket


def rolling_reconcile_delivery(payload):
    rolling_indexed = defaultdict(list)
    rolling_quarantine = []
    rolling_delivery_count = 0
    for row, header, values in rolling_parse_rows(payload):
        rolling_delivery_count += 1
        if tuple(values) == header:
            rolling_quarantine.append(rolling_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        rolling_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            rolling_record = rolling_parse_ticket(row, header, values)
        except rolling_InvalidRow as rolling_error:
            rolling_quarantine.append(rolling_Rejection(row, rolling_candidate[:48], rolling_error.code, str(rolling_error)))
        else:
            rolling_indexed[rolling_record.identity()].append(rolling_record)
    rolling_accepted = []
    for key, rolling_versions in sorted(rolling_indexed.items()):
        rolling_branches = {rolling_item.payload() for rolling_item in rolling_versions}
        if len(rolling_branches) == 1:
            rolling_accepted.append(rolling_versions[0])
            rolling_rejected = rolling_versions[1:]
            code = 'REDELIVERY'
        else:
            rolling_rejected = rolling_versions
            code = 'REVISION_CONFLICT'
        for rolling_record in rolling_rejected:
            rolling_quarantine.append(rolling_Rejection(rolling_record.row, key[0], code, f'修订 {key[1]}'))
    rolling_result = rolling_ImportBatch(tuple(rolling_accepted), tuple(sorted(rolling_quarantine, key=lambda rolling_item: rolling_item.row)),
                         rolling_delivery_count, sha256(payload).hexdigest())
    if not rolling_result.reconciles:
        raise ValueError('导入笔数未对平')
    return rolling_result
