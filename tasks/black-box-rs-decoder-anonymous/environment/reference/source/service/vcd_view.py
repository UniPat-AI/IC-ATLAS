"""Private name/qualification projection of the native black-box port VCD (v2: output0 x while output2 is 0; SRAM requests shown only while enabled)."""
import re
import io

# Filled once from the reviewed physical port bijection, never from a request.
PORTS = {'clk': ('clk', 1), 'rst': ('rst', 1), 'input0': ('input0', 8), 'input1': ('input1', 1), 'output0': ('output0', 8), 'output1': ('output1', 1), 'output2': ('output2', 1), 'sram0_we': ('sram0_we', 1), 'sram0_waddr': ('sram0_waddr', 8), 'sram0_wdata': ('sram0_wdata', 8), 'sram0_re': ('sram0_re', 1), 'sram0_raddr': ('sram0_raddr', 8), 'sram0_rdata': ('sram0_rdata', 8), 'sram1_we': ('sram1_we', 1), 'sram1_waddr': ('sram1_waddr', 8), 'sram1_wdata': ('sram1_wdata', 8), 'sram1_re': ('sram1_re', 1), 'sram1_raddr': ('sram1_raddr', 8), 'sram1_rdata': ('sram1_rdata', 8), 'sram2_we': ('sram2_we', 1), 'sram2_waddr': ('sram2_waddr', 8), 'sram2_wdata': ('sram2_wdata', 8), 'sram2_re': ('sram2_re', 1), 'sram2_raddr': ('sram2_raddr', 8), 'sram2_rdata': ('sram2_rdata', 8), 'sram3_we': ('sram3_we', 1), 'sram3_waddr': ('sram3_waddr', 8), 'sram3_wdata': ('sram3_wdata', 8), 'sram3_re': ('sram3_re', 1), 'sram3_raddr': ('sram3_raddr', 8), 'sram3_rdata': ('sram3_rdata', 8)}
QUALIFIERS = {'output2': ('output0',), 'sram0_we': ('sram0_waddr', 'sram0_wdata'), 'sram0_re': ('sram0_raddr',), 'sram1_we': ('sram1_waddr', 'sram1_wdata'), 'sram1_re': ('sram1_raddr',), 'sram2_we': ('sram2_waddr', 'sram2_wdata'), 'sram2_re': ('sram2_raddr',), 'sram3_we': ('sram3_waddr', 'sram3_wdata'), 'sram3_re': ('sram3_raddr',)}
ENABLES = {q for q in QUALIFIERS if q != 'output2'}  # SRAM we/re: data shown only while 1; output2 (v1 rule): output0 x while 0
DATA = {n for names in QUALIFIERS.values() for n in names}
OWNER = {n: q for q, names in QUALIFIERS.items() for n in names}


def _lines(stream):
    while True:
        raw = stream.readline(4096)
        if not raw:
            return
        if len(raw) == 4096 and not raw.endswith(b'\n'):
            raise ValueError('invalid native VCD line')
        yield raw.decode('ascii').strip()


def project_stream(source, target, cancelled=lambda: False):
    """Project one native VCD using fixed port state and bounded line buffers."""
    lines = iter(_lines(source))
    scope, bycode, declared = [], {}, {}
    timescale = None
    scale_tokens = None
    for line in lines:
        if cancelled():
            raise RuntimeError('cancelled')
        tokens = line.split()
        if not tokens:
            continue
        if tokens[0] == '$timescale':
            scale_tokens = []
        if scale_tokens is not None:
            scale_tokens.extend(tokens)
            if len(scale_tokens) > 8:
                raise ValueError('invalid native VCD timescale')
            if '$end' in tokens:
                text = ''.join(scale_tokens[1:-1])
                if not re.fullmatch(r'\d+(?:s|ms|us|ns|ps|fs)', text):
                    raise ValueError('native VCD lacks a digital timescale')
                timescale = text
                scale_tokens = None
            continue
        if tokens[0] == '$scope':
            scope.append(tokens[2])
        elif tokens[0] == '$upscope':
            scope.pop()
        elif tokens[0] == '$var':
            width, code, old = int(tokens[2]), tokens[3], tokens[4].lstrip('\\')
            if scope != ['tb'] or old not in PORTS or old in declared:
                raise ValueError('unexpected native VCD boundary declaration')
            public, expected = PORTS[old]
            if width != expected:
                raise ValueError('native VCD port width changed')
            declared[old] = code
            bycode.setdefault(code, []).append((public, width))
        elif tokens[0] == '$enddefinitions':
            break
    if timescale is None or set(declared) != set(PORTS):
        raise ValueError('native VCD physical port set or timescale changed')
    widths = {name: width for name, width in PORTS.values()}
    names = sorted(widths)
    codes = {name: 'v' + str(i) for i, name in enumerate(names)}
    def write(text):
        target.write(text.encode('ascii'))
    write('$timescale ' + timescale + ' $end\n'
          '$comment Native top-level port events; no additional scored samples. $end\n'
          '$scope module dut $end\n')
    for name in names:
        write('$var wire %d %s %s $end\n' % (widths[name], codes[name], name))
    write('$upscope $end\n$enddefinitions $end\n')
    state = {name: 'x' * width for name, width in widths.items()}
    shown, seen, last_tick = dict(state), set(), -1
    def emit(name, force=False):
        owner = OWNER.get(name)
        masked = owner is not None and (state[owner] != '1' if owner in ENABLES else state[owner] == '0')
        value = 'x' * widths[name] if masked else state[name]
        if force or name not in seen or value != shown[name]:
            write((value + codes[name] if widths[name] == 1 else 'b' + value + ' ' + codes[name]) + '\n')
            shown[name] = value
            seen.add(name)
    comment = False
    for line in lines:
        if cancelled():
            raise RuntimeError('cancelled')
        if not line:
            continue
        if comment:
            comment = '$end' not in line
            continue
        if line.startswith('$comment'):
            comment = '$end' not in line
            continue
        if line.startswith('#'):
            if not re.fullmatch(r'#[0-9]+', line) or int(line[1:]) < last_tick:
                raise ValueError('nonmonotonic native VCD timestamp')
            last_tick = int(line[1:]); write(line + '\n'); continue
        if line.startswith('$'):
            if line not in ('$dumpvars', '$dumpall', '$dumpon', '$dumpoff', '$end'):
                raise ValueError('unsupported native port VCD directive')
            write(line + '\n'); continue
        if line[0].lower() in '01xz':
            value, code = line[0].lower(), line[1:]
        elif line[0].lower() == 'b':
            value, code = line[1:].lower().split()
        else:
            raise ValueError('unsupported native port VCD value')
        if code not in bycode or not re.fullmatch('[01xz]+', value):
            raise ValueError('unknown native VCD code or value')
        changed = set()
        for name, width in bycode[code]:
            if len(value) > width:
                raise ValueError('native VCD value exceeds width')
            state[name] = value.rjust(width, value[0] if value[0] in 'xz' else '0')
            changed.add(name)
        for name in sorted(changed):
            emit(name, force=name not in DATA)
        for qualifier in sorted(changed & QUALIFIERS.keys()):
            for name in QUALIFIERS[qualifier]:
                emit(name)
    if last_tick < 0:
        raise ValueError('empty native VCD waveform')


def project(source):
    """Small-fixture convenience wrapper; production uses project_stream."""
    source = source.encode('ascii') if isinstance(source, str) else source
    target = io.BytesIO()
    project_stream(io.BytesIO(source), target)
    return target.getvalue()
