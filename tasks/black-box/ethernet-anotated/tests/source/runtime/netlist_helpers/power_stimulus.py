"""Power capture only: boundary-replayed external storage responses x -> 0 (public power rule).

The functional stimulus, gold and F grading are unchanged. For the power-capture simulation only,
a power stimulus is derived row by row from the fixed functional stimulus: in every field that the
private boundary metadata declares as an external storage read response, each undefined bit (x/X)
becomes 0. All other fields, every separator and the row count are byte-identical. Candidate and
oracle use the same derivation of the same fixed functional stimulus (no-op when no such x exists).
"""
import hashlib
import json
import re
from pathlib import Path

RULE = 'chip-power-only-boundary-storage-x-to-0-v1'
FORMAT = 'chip-power-boundary-storage-determinization-v1'
MODEL = 'boundary_replayed_storage_responses_x_to_0'
_SPLIT = re.compile(rb'(\s+)')


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def storage_columns(field_order, formats, storage_fields):
    """Validate the private declaration: every storage field is a four-state binary column."""
    if (type(storage_fields) is not list or len(set(storage_fields)) != len(storage_fields)
            or any(name not in field_order or formats.get(name) != 'b' for name in storage_fields)):
        raise ValueError('storage response fields must be declared four-state binary stimulus columns')
    if len(set(field_order)) != len(field_order):
        raise ValueError('typed transport fields must be distinct')
    return sorted(field_order.index(name) for name in storage_fields)


def derive(stimulus_bytes, field_order, formats, storage_fields):
    """Return (power_stimulus_bytes, receipt) for one fixed functional stimulus rowfile."""
    columns = set(storage_columns(field_order, formats, storage_fields))
    out, bits, rows, changed, storage_z, other_xz = [], 0, 0, 0, 0, 0
    for line in stimulus_bytes.split(b'\n'):
        tokens = _SPLIT.split(line)
        index, row_bits = 0, 0
        for position, token in enumerate(tokens):
            if not token or token.isspace():
                continue
            if index in columns:
                if re.fullmatch(rb'[01xXzZ]+', token) is None:
                    raise ValueError('storage response token must use four-state binary encoding')
                count = token.count(b'x') + token.count(b'X')
                storage_z += token.count(b'z') + token.count(b'Z')
                if count:
                    tokens[position] = token.replace(b'x', b'0').replace(b'X', b'0')
                    row_bits += count
            elif formats.get(field_order[index] if index < len(field_order) else '') == 'b':
                other_xz += sum(token.count(c) for c in (b'x', b'X', b'z', b'Z'))
            index += 1
        if index:
            rows += 1
            if index != len(field_order):
                raise ValueError('stimulus row field count differs from the typed transport order')
        if row_bits:
            changed += 1
            bits += row_bits
        out.append(b''.join(tokens))
    power = b'\n'.join(out)
    receipt = {'format': FORMAT, 'rule': RULE, 'external_storage_model': MODEL,
               'functional_stimulus_sha256': sha_bytes(stimulus_bytes), 'power_stimulus_sha256': sha_bytes(power),
               'storage_fields': list(storage_fields), 'rows': rows, 'rows_changed': changed,
               'external_storage_determinized_bits': bits,
               'storage_z_bits_kept': storage_z, 'other_binary_input_x_or_z_bits_kept': other_xz,
               'applies_to': 'power capture simulation only; functional stimulus, gold and F grading unchanged'}
    return power, receipt


def write(functional_stimulus, field_order, formats, storage_fields, power_path, receipt_path):
    power, receipt = derive(Path(functional_stimulus).read_bytes(), field_order, formats, storage_fields)
    Path(power_path).write_bytes(power)
    Path(receipt_path).write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return receipt
