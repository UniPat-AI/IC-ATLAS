"""Attach exactly two verified annotations to a derived alignment document.

The caller must read source references with its existing hash-checking Reader.
This pure function never edits a source report, alignment, comparison or score.
"""
import hashlib
import json
from pathlib import PurePosixPath
import re


FIELDS = frozenset(('current_reference', 'defined_bits'))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _ref(value):
    if (type(value) is not dict or set(value) != {'path', 'sha256'}
            or type(value['path']) is not str
            or not PurePosixPath(value['path']).is_absolute()
            or '..' in PurePosixPath(value['path']).parts
            or type(value['sha256']) is not str
            or re.fullmatch(r'[0-9a-f]{64}', value['sha256']) is None):
        raise ValueError('exact canonical source file reference required')
    return json.loads(canonical(value))


def attach_case_metadata(alignment, full_case_result, *, case_id, gold,
                         defined_bits, source_alignment, source_full_functional_result):
    """Return (derived alignment, attachment); attachment=None means exact identity.

    gold and defined_bits must come from the independent complete-case proof,
    not from the two annotations being checked. Both original strict consumer
    predicates continue to compare the complete result dictionary unchanged.
    """
    gold = _ref(gold)
    original_ref = _ref(source_alignment)
    functional_ref = _ref(source_full_functional_result)
    if (type(alignment) is not dict or type(full_case_result) is not dict
            or alignment.get('format') != 'chip-recorded-original-event-alignment-candidate-v1'
            or alignment.get('functional_case_id') != case_id
            or alignment.get('original_function_executed_unmodified') is not True
            or alignment.get('cycle_exact') is not True):
        raise ValueError('original complete cycle-exact alignment required')
    raw = alignment.get('case_result')
    if type(raw) is not dict or raw.get('passed') is not True:
        raise ValueError('original successful comparison required')
    if type(defined_bits) is not int or defined_bits < 0:
        raise ValueError('independent defined-bit count must be a nonnegative integer')
    for value in (raw.get('compared_binary_bits'), alignment.get('oracle_defined_bits'),
                  alignment.get('defined_bits_compared')):
        if type(value) is not int or value != defined_bits:
            raise ValueError('independent original comparison defined-bit counts differ')
    if canonical(raw) == canonical(full_case_result):
        return json.loads(canonical(alignment)), None
    if (set(full_case_result) - set(raw) != FIELDS or set(raw) - set(full_case_result)
            or FIELDS.intersection(raw)):
        raise ValueError('only current_reference and defined_bits may be added')
    if canonical(_ref(full_case_result['current_reference'])) != canonical(gold):
        raise ValueError('current_reference differs from independent canonical gold')
    if (type(full_case_result['defined_bits']) is not int
            or full_case_result['defined_bits'] != defined_bits):
        raise ValueError('defined_bits differs from independent original comparison')
    inverse = {key: value for key, value in full_case_result.items() if key not in FIELDS}
    if canonical(inverse) != canonical(raw):
        raise ValueError('complete original comparison changed beyond the two annotations')
    attachment = {
        'format': 'chip-exact-case-metadata-attachment-v1',
        'functional_case_id': case_id,
        'source_original_alignment': original_ref,
        'source_actual_full_functional_result': functional_ref,
        'added_fields': sorted(FIELDS),
        'canonical_current_reference': gold,
        'canonical_defined_bits': defined_bits,
        'raw_comparison_canonical_sha256': hashlib.sha256(canonical(raw).encode()).hexdigest(),
        'annotated_result_canonical_sha256': hashlib.sha256(canonical(full_case_result).encode()).hexdigest(),
        'original_comparison_preserved': True,
        'scope': 'Metadata attachment only; original F/alignment/execution/observed bytes and identities remain unchanged.',
    }
    derived = json.loads(canonical(alignment))
    derived['case_result'] = json.loads(canonical(full_case_result))
    derived['case_metadata_attachment'] = attachment
    return derived, attachment
