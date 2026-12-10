"""Streaming mechanical pin-file validation and bounded transport buffers."""
MAX_REQUEST_BYTES = 16 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
MAX_TIME_FS = (1 << 64) - 1
_FORMAT = 'chip-pin-stimulus-v1'
_LOCK_FS, _NUM, _DEN = 310000000, 1980000000, 146


def stop_time(cycles):
    if type(cycles) is not int or cycles < 1:
        raise ValueError('cycle count must be a positive integer')
    stop = _LOCK_FS + ((2 * cycles - 1) * _NUM + _DEN // 2) // _DEN + 1
    if stop > MAX_TIME_FS:
        raise ValueError('batch schedule exceeds the unsigned 64-bit fs representation')
    return stop


def _rows(source):
    """Read arbitrary whitespace without retaining an entire input line."""
    fields, word = [], ''
    number, started, row_index, previous_cr, edge_blank = 0, False, 0, False, False

    def finish_token():
        nonlocal word, number, started
        if started:
            fields.append(word if row_index == 0 and not fields else number)
            if len(fields) > 2:
                raise ValueError('pin rows require exactly two fields')
            word, number, started = '', 0, False

    while True:
        block = source.read(CHUNK_BYTES)
        if not block:
            break
        if isinstance(block, str):
            block = block.encode('ascii')
        for char in block:
            if char > 127:
                raise ValueError('pin stimulus must be ASCII')
            if char == 10 and previous_cr:
                previous_cr = False
                continue
            previous_cr = char == 13
            if char in (10, 13):
                finish_token()
                if not fields:
                    edge_blank = row_index > 0
                    continue
                if len(fields) != 2:
                    raise ValueError('pin rows require exactly two fields')
                yield fields
                fields = []
                row_index += 1
            elif char in (9, 11, 12, 32):
                finish_token()
            else:
                if edge_blank:
                    raise ValueError('empty rows are only permitted around the complete stimulus')
                started = True
                if row_index == 0 and not fields:
                    word += chr(char)
                    if not _FORMAT.startswith(word):
                        raise ValueError('invalid pin stimulus header')
                else:
                    if not 48 <= char <= 57:
                        raise ValueError('pin fields require unsigned decimal integers')
                    number = number * 10 + char - 48
                    if number > MAX_TIME_FS:
                        raise ValueError('pin integer exceeds its unsigned 64-bit representation')
    finish_token()
    if fields:
        if len(fields) != 2:
            raise ValueError('pin rows require exactly two fields')
        yield fields


def pin_rows(source):
    """Yield a header then validated (phase,value) pairs with constant-size state."""
    rows = iter(_rows(source))
    header = next(rows, None)
    if header is None or header[0] != _FORMAT:
        raise ValueError('pin stimulus header required')
    cycles = header[1]
    stop_time(cycles)
    yield (_FORMAT, cycles)
    previous = -1
    for phase, value in rows:
        if phase <= previous or phase > 4 * cycles + 8 or value > 3:
            raise ValueError('invalid pin event ordering or transport value')
        previous = phase
        yield phase, value


def inspect_pin_stream(source):
    rows = iter(pin_rows(source))
    _, cycles = next(rows)
    count = 0
    for _ in rows:
        count += 1
    return dict(cycles=str(cycles), event_rows=count)


def write_pin_stimulus(target, cycles, events=()):
    """Write from an event iterator; no total event/file-size limit."""
    stop_time(cycles)
    target.write(_FORMAT + ' ' + str(cycles) + '\n')
    previous = -1
    for phase, value in events:
        if (type(phase) is not int or type(value) is not int or
                not previous < phase <= 4 * cycles + 8 or not 0 <= value <= 3):
            raise ValueError('invalid pin event')
        target.write('%d %d\n' % (phase, value))
        previous = phase
