"""Bounded-memory input-row parser; comments and whitespace are streamed, not capped."""
import json


class _Reader:
    def __init__(self, source):
        self.source, self.buffer, self.offset, self.line = source, '', 0, 1

    def peek(self):
        if self.offset == len(self.buffer):
            self.buffer, self.offset = self.source.read(65536), 0
        return self.buffer[self.offset:self.offset + 1]

    def take(self):
        value = self.peek()
        if value:
            self.offset += 1
            self.line += value == '\n'
        return value

    def comment(self):
        while self.peek():
            end = self.buffer.find('\n', self.offset)
            if end >= 0:
                self.offset = end + 1
                self.line += 1
                return
            self.offset = len(self.buffer)

    def spaces(self, across_lines=False):
        while (value := self.peek()) and value.isspace() and (across_lines or value != '\n'):
            self.take()

    def json_spaces(self):
        while self.peek() and self.peek() in ' \t\r':
            self.take()

    def string(self, max_decoded_width):
        if self.take() != '"':
            raise ValueError('expected a JSON string')
        chars, escaped = ['"'], False
        # A legal field can encode each decoded character as at most six
        # characters (a Unicode escape). This is a field-shape bound, not a
        # limit on the bulk line or on discarded comments/whitespace.
        while True:
            value = self.take()
            if not value or value == '\n':
                raise ValueError('incomplete JSON string')
            chars.append(value)
            if len(chars) > 6 * max_decoded_width + 2:
                raise ValueError('JSON field exceeds its declared width')
            if value == '"' and not escaped:
                return json.loads(''.join(chars))
            escaped = value == '\\' and not escaped

    def integer(self, width):
        chars = []
        if self.peek() == '-':
            chars.append(self.take())
        while (value := self.peek()) and value in '0123456789':
            chars.append(self.take())
            if len(chars) > max(2, len(str((1 << width) - 1))):
                raise ValueError('input integer exceeds its declared width')
        if not chars or chars == ['-']:
            raise ValueError('input must be an integer or exact-width 01xz string')
        return json.loads(''.join(chars))

    def object(self, widths):
        from chipprobe import _bits
        assert self.take() == '{'
        values = {}
        self.json_spaces()
        if self.peek() == '}':
            self.take()
            return values
        while True:
            self.json_spaces()
            name = self.string(max(map(len, widths)))
            if name not in widths:
                raise ValueError('only row input pins may be supplied')
            self.json_spaces()
            if self.take() != ':':
                raise ValueError('expected a JSON member separator')
            self.json_spaces()
            value = self.string(widths[name]) if self.peek() == '"' else self.integer(widths[name])
            values[name] = _bits(name, value, widths[name])
            self.json_spaces()
            separator = self.take()
            if separator == '}':
                return values
            if separator != ',':
                raise ValueError('expected a JSON member or object end')

    def native(self, limits):
        words = []
        while self.peek() and self.peek() != '\n':
            self.spaces()
            if not self.peek() or self.peek() == '\n':
                break
            if len(words) == len(limits):
                raise ValueError('wrong typed input field count')
            chars = []
            while (value := self.peek()) and not value.isspace():
                chars.append(self.take())
                if len(chars) > limits[len(words)]:
                    raise ValueError('typed input field exceeds its declared width')
            words.append(''.join(chars))
        return ' '.join(words)

    def end_row(self):
        self.spaces()
        if self.peek() == '\n':
            self.take()
        elif self.peek():
            raise ValueError('unexpected content after the input row')


def stimulus_rows(source, interface):
    """Original typed/JSONL row semantics, with bounded comments, spacing and fields."""
    from chipprobe import BINARY_ROW_FIELDS, decode_inputs, encode_row, row_pins
    names = row_pins(interface)[0]
    widths = {name: interface['inputs'][name] for name in names}
    limits = [widths[name] if name in BINARY_ROW_FIELDS else (widths[name] + 3) // 4 for name in names]
    current = {name: 0 for name in names}
    reader = _Reader(source)
    while True:
        reader.spaces(across_lines=True)
        if not reader.peek():
            return
        if reader.peek() == '#':
            reader.comment()
            continue
        number = reader.line
        try:
            if reader.peek() == '{':
                row = encode_row(reader.object(widths), interface, current)
            else:
                row = encode_row(decode_inputs(reader.native(limits), interface), interface)
            reader.end_row()
            current = decode_inputs(row, interface)
            yield row
        except ValueError as error:
            raise ValueError('stimulus line %d: %s' % (number, error)) from None
