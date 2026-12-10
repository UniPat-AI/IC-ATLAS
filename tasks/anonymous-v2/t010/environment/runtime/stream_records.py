import codecs
import json
import sys

_UNREPRESENTABLE = object()


class ObjectRecord:
    """A bounded summary preserves final duplicate-key values and JSON syntax."""
    def __init__(self, max_string, max_members, max_number):
        self.max_string, self.max_members, self.max_number = max_string, max_members, max_number
        self.stack, self.token = [], []
        self.kind = self.literal = self.number_phase = None
        self.escaped = self.done = self.too_large = False
        self.unicode_left = 0
        self.value = None

    def accept(self, value):
        if not self.stack:
            self.value, self.done = value, True
            return
        frame = self.stack[-1]
        if frame['phase'] not in ('value', 'value_or_end'):
            raise ValueError('malformed JSON record')
        if frame['kind'] == 'object' and frame['object'] is not None:
            key = frame['key']
            if key is _UNREPRESENTABLE or (key not in frame['object'] and len(frame['object']) >= self.max_members):
                frame['object'] = None
            else:
                frame['object'][key] = value
        frame['phase'], frame['key'] = 'comma_or_end', None

    def container(self, kind):
        if len(self.stack) >= sys.getrecursionlimit():
            raise RecursionError('JSON nesting exceeds the Python parser representation')
        collect = kind == 'object' and len(self.stack) < 2
        if self.stack and (self.stack[-1]['kind'] == 'array' or self.stack[-1]['object'] is None):
            collect = False
        self.stack.append({'kind': kind, 'object': {} if collect else None,
                           'phase': 'key_or_end' if kind == 'object' else 'value_or_end', 'key': None})

    def close(self):
        frame = self.stack.pop()
        self.accept(frame['object'] if frame['object'] is not None else _UNREPRESENTABLE)

    def string_char(self, char):
        closing = False
        if self.unicode_left:
            if char not in '0123456789abcdefABCDEF':
                raise ValueError('malformed JSON escape')
            self.unicode_left -= 1
        elif self.escaped:
            if char not in ('"', '\\', '/', 'b', 'f', 'n', 'r', 't', 'u'):
                raise ValueError('malformed JSON escape')
            self.escaped = False
            if char == 'u':
                self.unicode_left = 4
        elif char == '\\':
            self.escaped = True
        elif char == '"':
            closing = True
        elif ord(char) < 32:
            raise ValueError('malformed JSON string')
        if not self.too_large:
            self.token.append(char)
            if len(self.token) > 12 * self.max_string + 2:
                self.token, self.too_large = [], True
        if closing:
            value = _UNREPRESENTABLE if self.too_large else json.loads(''.join(self.token))
            if value is not _UNREPRESENTABLE and len(value) > self.max_string:
                value = _UNREPRESENTABLE
            self.kind, self.token, self.too_large = None, [], False
            frame = self.stack[-1]
            if frame['kind'] == 'object' and frame['phase'] in ('key', 'key_or_end'):
                frame['key'], frame['phase'] = value, 'colon'
            else:
                self.accept(value)

    def number_char(self, char):
        digit = char in '0123456789'
        phase = self.number_phase
        next_phase = None
        if phase == 'sign':
            if char == 'I':
                self.kind, self.literal, self.token = 'literal', '-Infinity', ['-', 'I']
                return
            if char == '0': next_phase = 'zero'
            elif char in '123456789': next_phase = 'integer'
        elif phase == 'zero':
            if char == '.': next_phase = 'dot'
            elif char in 'eE': next_phase = 'exponent'
            elif digit: raise ValueError('malformed JSON integer')
        elif phase == 'integer':
            if digit: next_phase = phase
            elif char == '.': next_phase = 'dot'
            elif char in 'eE': next_phase = 'exponent'
        elif phase == 'dot' and digit: next_phase = 'fraction'
        elif phase == 'fraction':
            if digit: next_phase = phase
            elif char in 'eE': next_phase = 'exponent'
        elif phase == 'exponent':
            if digit: next_phase = 'exponent_digits'
            elif char in '+-': next_phase = 'exponent_sign'
        elif phase == 'exponent_sign' and digit: next_phase = 'exponent_digits'
        elif phase == 'exponent_digits' and digit: next_phase = phase
        if next_phase is not None:
            self.number_phase = next_phase
            if not self.too_large:
                self.token.append(char)
                if len(self.token) > self.max_number:
                    self.token, self.too_large = [], True
            return
        if phase not in ('zero', 'integer', 'fraction', 'exponent_digits'):
            raise ValueError('malformed JSON number')
        value = _UNREPRESENTABLE
        if phase in ('zero', 'integer') and not self.too_large:
            value = json.loads(''.join(self.token))
        self.kind, self.token, self.too_large = None, [], False
        self.accept(value)
        self.feed(char)

    def feed(self, char):
        if self.kind == 'string':
            self.string_char(char); return
        if self.kind == 'number':
            self.number_char(char); return
        if self.kind == 'literal':
            self.token.append(char)
            text = ''.join(self.token)
            if not self.literal.startswith(text):
                raise ValueError('malformed JSON record')
            if text == self.literal:
                value = {'true': True, 'false': False, 'null': None}.get(text, _UNREPRESENTABLE)
                self.kind, self.token = None, []
                self.accept(value)
            return
        if char in ' \t\r':
            return
        if self.done:
            if char.isspace():
                return
            raise ValueError('send one JSON object per record')
        if not self.stack:
            if char != '{':
                raise ValueError('JSON record must be an object')
            self.container('object'); return
        frame = self.stack[-1]
        phase = frame['phase']
        if frame['kind'] == 'object' and phase in ('key', 'key_or_end'):
            if char == '}' and phase == 'key_or_end': self.close()
            elif char == '"': self.kind, self.token = 'string', ['"']
            else: raise ValueError('malformed JSON object field')
            return
        if phase == 'colon':
            if char != ':': raise ValueError('malformed JSON object field')
            frame['phase'] = 'value'; return
        if phase == 'comma_or_end':
            if char == ',': frame['phase'] = 'key' if frame['kind'] == 'object' else 'value'
            elif char == ('}' if frame['kind'] == 'object' else ']'): self.close()
            else: raise ValueError('malformed JSON record')
            return
        if phase == 'value_or_end' and char == ']':
            self.close(); return
        if char == '{': self.container('object')
        elif char == '[': self.container('array')
        elif char == '"': self.kind, self.token = 'string', ['"']
        elif char in '-0123456789':
            self.kind, self.token = 'number', [char]
            self.number_phase = 'sign' if char == '-' else 'zero' if char == '0' else 'integer'
        elif char in 'tfnNI':
            self.kind, self.token = 'literal', [char]
            self.literal = {'t': 'true', 'f': 'false', 'n': 'null', 'N': 'NaN', 'I': 'Infinity'}[char]
        else: raise ValueError('malformed JSON value')

    def finish(self):
        if not self.done or self.stack or self.kind is not None:
            raise ValueError('incomplete JSON record')
        def fits(value):
            if value is _UNREPRESENTABLE: return False
            if isinstance(value, dict): return all(fits(key) and fits(item) for key, item in value.items())
            return True
        if not fits(self.value):
            raise ValueError('record fields do not fit the fixed interface')
        return json.dumps(self.value, ensure_ascii=True, separators=(',', ':')) + '\n'


def normalized_lines(source, *, max_plain, max_string, max_members, max_number):
    """Consume physical lines incrementally; only real field shapes are bounded."""
    stream = getattr(source, 'buffer', source)
    read = getattr(stream, 'read1', stream.read)
    utf8 = codecs.getincrementaldecoder('utf-8')()
    mode = parser = None
    plain = []
    separator = seen = skip_lf = False

    def finish():
        if mode == 'json':
            return parser.finish()
        return ''.join(plain) + '\n' if mode == 'plain' else '\n'

    while True:
        block = read(65536)
        final = not block
        text = utf8.decode(block, final=final) if isinstance(block, bytes) else block
        index = 0
        while index < len(text):
            # Normal fixed-width records fit wholly in a read chunk. Their
            # normalization stays in the standard parsers; only a split or
            # unusually padded record needs the incremental state machine.
            if not skip_lf and mode in (None, 'comment'):
                ends = [at for at in (text.find('\n', index), text.find('\r', index)) if at >= 0]
                end = min(ends) if ends else -1
                if mode == 'comment':
                    if end < 0:
                        index = len(text)
                        continue
                    index = end
                elif end >= 0:
                    record = text[index:end].strip()
                    if not record or record.startswith('#'):
                        yield '\n'
                    elif record.startswith('{'):
                        yield json.dumps(json.loads(record), ensure_ascii=True,
                                         allow_nan=False, separators=(',', ':')) + '\n'
                    else:
                        record = ' '.join(record.split())
                        if len(record) > max_plain:
                            raise ValueError('encoded record does not fit the fixed field widths')
                        yield record + '\n'
                    skip_lf = text[end] == '\r'
                    seen = False
                    index = end + 1
                    continue
                elif not text[index:].strip():
                    seen = True
                    index = len(text)
                    continue
            char = text[index]
            index += 1
            if skip_lf:
                skip_lf = False
                if char == '\n':
                    continue
            if char in '\r\n':
                skip_lf = char == '\r'
                yield finish()
                mode = parser = None
                plain = []
                separator = seen = False
                continue
            seen = True
            if mode == 'comment':
                continue
            if mode is None:
                if char.isspace():
                    continue
                if char == '#':
                    mode = 'comment'
                    continue
                if char == '{':
                    mode = 'json'
                    parser = ObjectRecord(max_string, max_members, max_number)
                else:
                    mode = 'plain'
            if mode == 'json':
                parser.feed(char)
            elif char.isspace():
                separator = bool(plain)
            else:
                if separator:
                    plain.append(' ')
                    separator = False
                plain.append(char)
                if len(plain) > max_plain:
                    raise ValueError('encoded record does not fit the fixed field widths')
        if final:
            if seen:
                yield finish()
            return
