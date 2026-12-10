"""Private complete-row four-state comparator: only reference x bits are masked."""
from pathlib import Path
import gzip


class TraceError(RuntimeError):
    pass


def compare_files(reference, observed, samples, ports):
    output_ports = [p for p in ports if p['direction'] == 'output']
    width = sum(p['width'] for p in output_ports)
    count = defined = 0
    first = None
    with (gzip.open(reference,'rt',encoding='ascii') if Path(reference).suffix=='.gz' else Path(reference).open('rt',encoding='ascii')) as expected, \
            Path(observed).open('rt', encoding='ascii') as actual:
        for target_line, actual_line in zip(expected, actual, strict=True):
            target, value = target_line.rstrip('\n'), actual_line.rstrip('\n')
            if (len(target) != width or len(value) != width or
                    set(target) - set('01xz') or set(value) - set('01xz')):
                raise TraceError('malformed complete output row at sample ' + str(count))
            offset = 0
            for port in output_ports:
                for index in range(port['width']):
                    e, a = target[offset + index], value[offset + index]
                    defined += int(e != 'x')
                    if e != 'x' and a != e and first is None:
                        first = {'sample': count, 'port': port['name'],
                                 'bit': port['width'] - index - 1,
                                 'expected': e, 'observed': a}
                offset += port['width']
            count += 1
    if count != samples:
        raise TraceError('incomplete output sample count')
    return {'passed': first is None, 'samples': count, 'defined_bits': defined,
            'first_difference': first}
