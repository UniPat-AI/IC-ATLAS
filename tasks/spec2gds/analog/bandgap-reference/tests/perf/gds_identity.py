"""Strict timestamp-only GDS identity; no measurements or geometry substitutions."""
import hashlib
from pathlib import Path


def _gds_identity(path):
    """Keep every GDS byte except the two standard date-record payloads.

    This checks record framing and library/structure boundaries. It does not
    replace native physical qualification or prove that different geometry is
    equivalent. Paths, library names, element order, labels and all coordinates
    remain significant.
    """
    raw = Path(path).read_bytes()
    normalized = bytearray(raw)
    position, dates, in_structure, saw_library, ended = 0, [], False, False, False
    if len(raw) < 6 or raw[:4] != b'\x00\x06\x00\x02':
        raise ValueError('GDS identity requires a framed HEADER record')
    while position < len(raw):
        if position + 4 > len(raw):
            raise ValueError('Truncated GDS record header')
        length = int.from_bytes(raw[position:position + 2], 'big')
        kind, datatype = raw[position + 2:position + 4]
        if length < 4 or length % 2 or position + length > len(raw) or ended:
            raise ValueError('Invalid GDS record framing')
        if kind in (0x01, 0x05):
            if length != 28 or datatype != 2:
                raise ValueError('Malformed GDS date record')
            if kind == 0x01:
                if saw_library or position != 6:
                    raise ValueError('Invalid GDS BGNLIB boundary')
                saw_library = True
            else:
                if not saw_library or in_structure:
                    raise ValueError('Invalid GDS BGNSTR boundary')
                in_structure = True
            normalized[position + 4:position + length] = b'\x00' * 24
            dates.append({'offset': position, 'record_type': kind})
        elif kind == 0x07:
            if not in_structure or length != 4 or datatype != 0:
                raise ValueError('Invalid GDS ENDSTR boundary')
            in_structure = False
        elif kind == 0x04:
            if not saw_library or in_structure or length != 4 or datatype != 0:
                raise ValueError('Invalid GDS ENDLIB boundary')
            ended = True
        position += length
    if not ended or not saw_library or in_structure:
        raise ValueError('Incomplete GDS library boundaries')
    return {'raw_sha256': hashlib.sha256(raw).hexdigest(),
            'timestamp_normalized_sha256': hashlib.sha256(normalized).hexdigest(),
            'byte_count': len(raw), 'ignored_date_records': dates}, bytes(normalized)


def gds_content_identity(candidate, oracle):
    """Return a strict timestamp-only identity proof, or None for different bytes.

    A caller may reuse one *qualified actual oracle measurement* only after the
    candidate passes native physical checks. Oracle measurement completion,
    function and every reference axis must still be validated independently.
    """
    try:
        candidate_record, candidate_bytes = _gds_identity(candidate)
        oracle_record, oracle_bytes = _gds_identity(oracle)
    except ValueError:
        # This is an optional measurement-reuse proof, not another physical
        # acceptance gate. Native-accepted encodings outside this strict parser
        # (for example padding) fall back to two independently qualified runs.
        return None
    if candidate_bytes != oracle_bytes:
        return None
    return {'schema': 'ams.spec-gds.timestamp-only-content-identity.v1',
            'identity': True, 'candidate': candidate_record, 'oracle': oracle_record,
            'ignored_fields': 'BGNLIB and BGNSTR standard creation/modification timestamps only',
            'all_other_bytes_identical': True,
            'does_not_replace_physical_or_oracle_measurement_qualification': True}
