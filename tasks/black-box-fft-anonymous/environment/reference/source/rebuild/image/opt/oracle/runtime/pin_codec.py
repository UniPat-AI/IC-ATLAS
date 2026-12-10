"""Fixed pin-row transport. No implementation, hidden corpus, or case selector."""
import re
import io

FIXED_CONFIGURATION = {'NPOINTS': 1024, 'BITREV': 0, 'DATAW': 16, 'COEFW': 18, 'HINT': 64}
CFG_KEYS = ('NPOINTS', 'BITREV', 'DATAW', 'COEFW', 'HINT')
LIMITS = {key: (value, value) for key, value in FIXED_CONFIGURATION.items()}
MAX_ROWS = None
MAX_BYTES = None
MAX_REQUEST_BYTES = 16 * 1024 * 1024
# Fields 0..35: the hidden-trace layout (output0..4 @9 ns, output2 @4 ns, then for SRAM 0..2 raddr waddr wdata we re @4 ns,
# then the same @9 ns). Fields 36..41: sram0..2_rdata @4 ns, then sram0..2_rdata @9 ns.
OUTPUT_WIDTHS = (1, 1, 1, 16, 16, 1, 9, 9, 34, 1, 1, 8, 8, 36, 1, 1, 7, 7, 34, 1, 1,
                 9, 9, 34, 1, 1, 8, 8, 36, 1, 1, 7, 7, 34, 1, 1, 34, 36, 34, 34, 36, 34)
# Same qualification as the hidden gold: v1 valid rule (output0 = 0 prints output1, output3, output4 as x), then
# waddr/wdata print x unless we=1 and raddr prints x unless re=1 (same sample).
VALID_FIELD, VALID_MASKED = 0, (1, 3, 4)
REQUEST_GROUPS = (6, 11, 16, 21, 26, 31)
_HEADER = re.compile(r'^#config C0=0$')
_ROW = re.compile(r'^[01] [01] [0-9a-f]{4} [0-9a-f]{4} [01]$')


class StimulusError(ValueError):
    pass


def iter_rows(source):
    """Validate a binary stream; arbitrary comment lengths use bounded memory."""
    configured, count, lineno = False, 0, 0
    while True:
        raw = source.readline(512)
        if not raw:
            break
        lineno += 1
        if not raw.isascii():
            raise StimulusError('stimulus must be ASCII')
        if raw.startswith(b'#') and (configured or not raw.startswith(b'#config')):
            while raw and not raw.endswith(b'\n'):
                raw = source.readline(65536)
                if not raw.isascii():
                    raise StimulusError('stimulus must be ASCII')
            continue
        if len(raw) == 512 and not raw.endswith(b'\n'):
            raise StimulusError(f'line {lineno}: invalid pin row')
        try:
            line = raw.decode('ascii').rstrip('\n').rstrip('\r')
        except UnicodeDecodeError as error:
            raise StimulusError('stimulus must be ASCII') from error
        if not line:
            continue
        if not configured:
            if not _HEADER.fullmatch(line):
                raise StimulusError(f'line {lineno}: missing configuration header')
            configured = True
            continue
        if not _ROW.fullmatch(line):
            raise StimulusError(f'line {lineno}: invalid pin row')
        count += 1
        yield line
    if not configured:
        raise StimulusError('missing configuration header')
    if not count:
        raise StimulusError('no input rows')

def normalize_file(source, target):
    count = 0
    for row in iter_rows(source):
        target.write(row.encode('ascii') + b'\n')
        count += 1
    return count

def parse_stimulus(text, max_rows=None):
    """Compatibility convenience API; its strings/lists are caller-sized."""
    if not isinstance(text, str):
        raise StimulusError('stimulus must be text')
    try:
        data = text.encode('ascii')
    except UnicodeEncodeError as error:
        raise StimulusError('stimulus must be ASCII') from error
    return dict(FIXED_CONFIGURATION), list(iter_rows(io.BytesIO(data)))


def canonical_text(cfg, rows):
    if cfg != FIXED_CONFIGURATION:
        raise StimulusError('unsupported configuration')
    return '#config C0=0\n' + '\n'.join(rows) + '\n'


def transport_bytes(rows):
    """The verified executable consumes only the original native rows, no header."""
    return ('\n'.join(rows) + '\n').encode('ascii')


def validate_output_row(line):
    if not isinstance(line, bytes) or not line.endswith(b'\n'):
        raise ValueError('incomplete reference row')
    fields = line[:-1].split(b' ')
    if len(fields) != len(OUTPUT_WIDTHS) or any(
        len(value) != width or set(value) - set(b'01x')
        for value, width in zip(fields, OUTPUT_WIDTHS)
    ):
        raise ValueError('invalid reference output row')
    out = [bytearray(value) for value in fields]
    if fields[VALID_FIELD] == b'0':
        for field in VALID_MASKED:
            out[field][:] = b'x' * len(out[field])
    for base in REQUEST_GROUPS:
        if fields[base + 3] != b'1':
            for field in (base + 1, base + 2):
                out[field][:] = b'x' * len(out[field])
        if fields[base + 4] != b'1':
            out[base][:] = b'x' * len(out[base])
    return b' '.join(bytes(value) for value in out) + b'\n'
