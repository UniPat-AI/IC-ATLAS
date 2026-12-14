"""Published output qualification for packed whole-pin output rows.

A qualification spec lists groups of output data bits. A group is replaced by
'x' only when its qualifier, evaluated on the same reference output row, is
known zero under four-state Verilog semantics. Qualifier 1, x or z leaves the
data unchanged, so any known data remains compared. The hidden gold and the
reference probe output apply the same function. Reference x data is not
compared. Masked qualifier bits may only be read under their complete positive
outer guard in a validated acyclic dependency graph. Every condition reads
the original immutable raw reference output, independent of group order.

Spec (JSON object, format chip-output-qualify-raw-guard-dag-v1):
  outputs     [[name, width], ...] complete output row layout, MSB first
  groups      [{"id": str, "data": [target, ...], "qualifier": expr, ...}]
              target := PORT | PORT[i] | PORT[msb:lsb]
              expr   := Verilog-like: PORT, PORT[i], PORT[m:l], ( ), ~ !,
                        & &&, | ||, reduction |V &V, V == CONST, V != CONST
                        CONST := decimal | N'bBITS | N'hHEX | N'dDEC
Other keys are documentation. Only the standard library is used.
"""
import hashlib
import json
import re

FORMAT = 'chip-output-qualify-raw-guard-dag-v1'
ZERO, ONE = 48, 49  # ord('0'), ord('1')


class SpecError(ValueError):
    pass


def _strict_pairs(rows):
    result = {}
    for key, value in rows:
        if key in result:
            raise SpecError('duplicate key in qualification spec: ' + key)
        result[key] = value
    return result


def loads(text):
    def invalid(value):
        raise SpecError('nonfinite value in qualification spec: ' + value)
    spec = json.loads(text, object_pairs_hook=_strict_pairs, parse_constant=invalid)
    if type(spec) is not dict or spec.get('format') != FORMAT:
        raise SpecError('qualification spec format %s required' % FORMAT)
    return spec


def load(path):
    with open(path, 'rb') as stream:
        data = stream.read()
    return loads(data.decode('utf-8')), hashlib.sha256(data).hexdigest()


def outputs_from_ports(ports):
    """[(name, width)] of output ports in row order from an interface port list."""
    result, offset = [], 0
    for port in ports:
        if port.get('direction') != 'output':
            continue
        if 'row_offset' in port and port['row_offset'] != offset:
            raise SpecError('interface output row offsets are not contiguous: ' + port['name'])
        result.append((port['name'], int(port['width'])))
        offset += int(port['width'])
    return result


# ---------------------------------------------------------------- expressions
TOKEN = re.compile(r"\s*(?:(\d+'[bBhHdD][0-9a-fA-FxXzZ_]+)|(\d+)|([A-Za-z_][A-Za-z0-9_$]*)|(&&|\|\||==|!=|[()\[\]:~!&|]))")


def _tokens(text):
    position, out = 0, []
    text = text.rstrip()
    while position < len(text):
        match = TOKEN.match(text, position)
        if not match:
            raise SpecError('cannot parse qualifier near: ' + text[position:position + 20])
        sized, number, name, op = match.groups()
        if sized:
            out.append(('const', sized))
        elif number:
            out.append(('int', number))
        elif name:
            out.append(('name', name))
        else:
            out.append(('op', op))
        position = match.end()
    return out


def _constant(text):
    if "'" not in text:
        return None, int(text)
    size, rest = text.split("'", 1)
    base, digits = rest[0].lower(), rest[1:].replace('_', '')
    if set(digits.lower()) & set('xz'):
        raise SpecError('x/z digits are not allowed in qualifier constants: ' + text)
    value = int(digits, {'b': 2, 'h': 16, 'd': 10}[base])
    return int(size), value


class _Parser:
    """Recursive descent over tokens; nodes are ('bit', pos) / ('vec', [pos...]) / bool nodes."""

    def __init__(self, text, layout):
        self.text, self.layout = text, layout
        self.items, self.index = _tokens(text), 0
        self.refs = set()

    def peek(self, *values):
        if self.index < len(self.items):
            kind, value = self.items[self.index]
            if not values or value in values and kind == 'op':
                return value
        return None

    def take(self, value=None):
        if self.index >= len(self.items):
            raise SpecError('unexpected end of qualifier: ' + self.text)
        item = self.items[self.index]
        if value is not None and item != ('op', value):
            raise SpecError('expected %r in qualifier: %s' % (value, self.text))
        self.index += 1
        return item

    def parse(self):
        node = self.expr()
        if self.index != len(self.items):
            raise SpecError('trailing tokens in qualifier: ' + self.text)
        return self.boolean(node)

    def boolean(self, node):
        if node[0] == 'vec':
            if len(node[1]) != 1:
                raise SpecError('multi-bit value used as a condition (use |V, &V, == or !=): ' + self.text)
            return ('bit', node[1][0])
        return node

    def expr(self):
        node = self.conj()
        while self.peek('|', '||'):
            self.take()
            node = ('or', self.boolean(node), self.boolean(self.conj()))
        return node

    def conj(self):
        node = self.unary()
        while self.peek('&', '&&'):
            self.take()
            node = ('and', self.boolean(node), self.boolean(self.unary()))
        return node

    def unary(self):
        op = self.peek('~', '!', '|', '&')
        if op in ('~', '!'):
            self.take()
            return ('not', self.boolean(self.unary()))
        if op in ('|', '&'):
            self.take()
            vector = self.term()
            if vector[0] != 'vec':
                raise SpecError('reduction needs a port or slice: ' + self.text)
            return ('any' if op == '|' else 'all', vector[1])
        node = self.term()
        compare = self.peek('==', '!=')
        if compare:
            self.take()
            kind, value = self.take()
            if kind not in ('int', 'const'):
                raise SpecError('comparison needs a constant: ' + self.text)
            size, number = _constant(value)
            if node[0] != 'vec':
                raise SpecError('comparison needs a port or slice: ' + self.text)
            width = len(node[1])
            if size is not None and size != width or number >> width:
                raise SpecError('comparison constant does not fit %d bits: %s' % (width, self.text))
            bits = [(number >> (width - 1 - i)) & 1 for i in range(width)]
            node = ('eq', node[1], bits)
            if compare == '!=':
                node = ('not', node)
        return node

    def term(self):
        if self.peek('('):
            self.take('(')
            node = self.expr()
            self.take(')')
            return node
        kind, name = self.take()
        if kind != 'name':
            raise SpecError('port name expected in qualifier: ' + self.text)
        positions = self.layout.select(name, self.slice())
        self.refs.update(positions)
        return ('vec', positions)

    def slice(self):
        if not self.peek('['):
            return None
        self.take('[')
        kind, high = self.take()
        if kind != 'int':
            raise SpecError('integer bit index required: ' + self.text)
        low = high
        if self.peek(':'):
            self.take(':')
            kind, low = self.take()
            if kind != 'int':
                raise SpecError('integer bit index required: ' + self.text)
        self.take(']')
        return int(high), int(low)


class Layout:
    def __init__(self, outputs):
        self.ports, offset = {}, 0
        for name, width in outputs:
            if type(name) is not str or not name or name in self.ports or type(width) is not int or width <= 0:
                raise SpecError('invalid output layout entry: %r' % ((name, width),))
            self.ports[name] = (offset, width)
            offset += width
        self.width = offset

    def select(self, name, bits):
        """Row character positions, MSB first, for PORT / PORT[i] / PORT[msb:lsb]."""
        if name not in self.ports:
            raise SpecError('unknown output port: ' + name)
        offset, width = self.ports[name]
        high, low = (width - 1, 0) if bits is None else bits
        if not 0 <= low <= high < width:
            raise SpecError('bit range [%d:%d] outside %s[%d:0]' % (high, low, name, width - 1))
        return [offset + width - 1 - bit for bit in range(high, low - 1, -1)]

    def target(self, text):
        match = re.fullmatch(r'\s*([A-Za-z_][A-Za-z0-9_$]*)\s*(?:\[\s*(\d+)\s*(?::\s*(\d+)\s*)?\])?\s*', text)
        if not match:
            raise SpecError('data target must be PORT, PORT[i] or PORT[msb:lsb]: ' + text)
        name, high, low = match.groups()
        bits = None if high is None else (int(high), int(high if low is None else low))
        return self.select(name, bits)


def _compile(node):
    kind = node[0]
    if kind == 'bit':
        position = node[1]
        def bit(row):
            c = row[position]
            return 1 if c == ONE else 0 if c == ZERO else None
        return bit
    if kind == 'not':
        inner = _compile(node[1])
        def negate(row):
            v = inner(row)
            return None if v is None else 1 - v
        return negate
    if kind in ('and', 'or'):
        left, right = _compile(node[1]), _compile(node[2])
        if kind == 'and':
            def conj(row):
                a, b = left(row), right(row)
                if a == 0 or b == 0:
                    return 0
                return 1 if a == 1 and b == 1 else None
            return conj
        def disj(row):
            a, b = left(row), right(row)
            if a == 1 or b == 1:
                return 1
            return 0 if a == 0 and b == 0 else None
        return disj
    if kind in ('any', 'all'):
        positions = tuple(node[1])
        strong, weak = (ONE, ZERO) if kind == 'any' else (ZERO, ONE)
        def reduce(row):
            unknown = False
            for p in positions:
                c = row[p]
                if c == strong:
                    return 1 if kind == 'any' else 0
                if c != weak:
                    unknown = True
            if unknown:
                return None
            return 0 if kind == 'any' else 1
        return reduce
    if kind == 'eq':
        pairs = tuple(zip(node[1], (ONE if b else ZERO for b in node[2])))
        def equal(row):
            unknown = False
            for p, want in pairs:
                c = row[p]
                if c != want:
                    if c == ZERO or c == ONE:
                        return 0
                    unknown = True
            return None if unknown else 1
        return equal
    raise SpecError('internal: unknown qualifier node ' + kind)


def _ranges(positions):
    out = []
    for p in sorted(positions):
        if out and out[-1][1] == p:
            out[-1][1] = p + 1
        else:
            out.append([p, p + 1])
    return [tuple(r) for r in out]


class Qualification:
    """Compiled spec: apply() masks one packed output row (bytes, no LF)."""

    def __init__(self, spec, outputs=None):
        if type(spec) is not dict or spec.get('format') != FORMAT:
            raise SpecError('qualification spec format %s required' % FORMAT)
        declared = [tuple(x) for x in spec.get('outputs', [])]
        if outputs is not None:
            actual = [(str(n), int(w)) for n, w in outputs]
            if declared != actual:
                raise SpecError('qualification spec output layout differs from the interface')
        self.layout = Layout(declared)
        self.width = self.layout.width
        groups = spec.get('groups')
        if type(groups) is not list or not groups:
            raise SpecError('at least one qualification group required')
        self.groups, owner, qualifier_bits = [], {}, set()
        for group in groups:
            gid = group.get('id')
            if type(gid) is not str or not gid or any(gid == g['id'] for g in self.groups):
                raise SpecError('unique nonempty group id required')
            data = group.get('data')
            if type(data) is not list or not data or any(type(t) is not str for t in data):
                raise SpecError('group %s needs a list of data targets' % gid)
            positions = []
            for target in data:
                positions.extend(self.layout.target(target))
            for p in positions:
                if p in owner:
                    raise SpecError('data bit claimed twice (%s, %s)' % (owner[p], gid))
                owner[p] = gid
            text = group.get('qualifier')
            if type(text) is not str or not text.strip():
                raise SpecError('group %s needs a qualifier expression' % gid)
            parser = _Parser(text, self.layout)
            tree = parser.parse()
            qualifier_bits |= parser.refs
            self.groups.append({'id': gid, 'data': list(data), 'qualifier': text.strip(),
                                'positions': sorted(positions), 'ranges': _ranges(positions),
                                'test': _compile(tree), 'tree': tree, 'refs': sorted(parser.refs)})
        by_id = {group['id']: group for group in self.groups}
        dependencies = {group['id']: sorted({owner[p] for p in group['refs'] if p in owner})
                        for group in self.groups}
        visiting, finished = set(), set()

        def visit(gid):
            if gid in visiting:
                raise SpecError('qualifier dependency cycle or self-dependency: ' + gid)
            if gid in finished:
                return
            visiting.add(gid)
            for parent in dependencies[gid]:
                visit(parent)
            visiting.remove(gid)
            finished.add(gid)

        for gid in sorted(by_id):
            visit(gid)

        def positive_bit_factors(node):
            if node[0] == 'bit':
                return {node[1]}
            if node[0] == 'and':
                return positive_bit_factors(node[1]) | positive_bit_factors(node[2])
            raise SpecError('masked qualifier requires a complete positive AND of raw bit guards')

        for group in self.groups:
            parents = dependencies[group['id']]
            if not parents:
                continue
            child_factors = positive_bit_factors(group['tree'])
            masked_refs = {p for p in group['refs'] if p in owner}
            required = set(masked_refs)
            for parent in parents:
                outer = positive_bit_factors(by_id[parent]['tree'])
                if not outer <= child_factors:
                    raise SpecError('masked qualifier omits complete outer guard: ' + parent)
                required |= outer
            if child_factors != required:
                raise SpecError('masked qualifier has extra or missing guard factors')
        self.dependency_graph = dependencies
        self.masked_qualifier_positions = sorted(qualifier_bits & set(owner))
        self.condition_source = 'same_immutable_raw_reference_output'
        self.masked_positions = sorted(owner)
        self.spec = spec

    def apply(self, row):
        """Return packed bytes; mask a group only for a known-zero qualifier."""
        row = bytes(row)
        if len(row) != self.width:
            raise SpecError('output row width %d differs from %d' % (len(row), self.width))
        buffer = None
        for group in self.groups:
            if group['test'](row) == 0:
                if buffer is None:
                    buffer = bytearray(row)
                for start, end in group['ranges']:
                    buffer[start:end] = b'x' * (end - start)
        return row if buffer is None else bytes(buffer)

    def rows(self, rows):
        return [self.apply(row) for row in rows]

    def lines(self, lines):
        out = []
        for line in lines:
            if line[-1:] != b'\n':
                raise SpecError('LF-terminated output line required')
            out.append(self.apply(line[:-1]) + b'\n')
        return out

    def count(self, row):
        """(masked row, newly undefined bits per group, unqualified flag per group).

        Newly undefined bits are bits that were not 'x' and become 'x' (z counts as defined,
        as in the whole-pin comparator)."""
        row = bytes(row)
        if len(row) != self.width:
            raise SpecError('output row width differs from spec')
        masked, per, flags = None, [], []
        for group in self.groups:
            if group['test'](row) != 0:
                per.append(0)
                flags.append(False)
                continue
            flags.append(True)
            if masked is None:
                masked = bytearray(row)
            n = 0
            for start, end in group['ranges']:
                n += (end - start) - row.count(b'x', start, end)
                masked[start:end] = b'x' * (end - start)
            per.append(n)
        return (row if masked is None else bytes(masked)), per, flags


# ---------------------------------------------------------------- reference
_CACHE = {}


def for_config(config):
    """Reference service hook: the pinned spec/engine from a service config, verified per call."""
    entry = config.get('output_qualify')
    if entry is None:
        return None
    if type(entry) is not dict:
        raise SpecError('invalid output_qualify service configuration')
    spec_path, spec_sha = entry.get('spec_path'), entry.get('spec_sha256')
    engine_sha = entry.get('engine_sha256')
    with open(__file__, 'rb') as stream:
        if hashlib.sha256(stream.read()).hexdigest() != engine_sha:
            raise SpecError('output qualification engine integrity failure')
    with open(spec_path, 'rb') as stream:
        data = stream.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != spec_sha:
        raise SpecError('output qualification spec integrity failure')
    key = (spec_path, digest, config.get('interface_path'))
    if key not in _CACHE:
        with open(config['interface_path'], 'rb') as stream:
            ports = json.loads(stream.read())['ports']
        _CACHE[key] = Qualification(loads(data.decode('utf-8')), outputs_from_ports(ports))
    return _CACHE[key]


# ---------------------------------------------------------------- documents
def _code(text):
    return '`' + text + '`'


def _names(items):
    items = [_code(x) for x in items]
    if len(items) == 1:
        return items[0]
    return ', '.join(items[:-1]) + ' and ' + items[-1]


def observe_lines(spec, probe_phrase='`probe run`'):
    """Mechanical public sentences, one per group."""
    lines = ['## Output qualification', '',
             'Each item below names output bits and a qualifier that is evaluated on the reference '
             'outputs of the same sample with four-state Verilog operators. At a sample where the '
             'qualifier is known `0`, those bits are not compared and %s reports them as `x`. '
             'Qualifiers 1, x and z leave the data unchanged. Every condition reads the original reference '
             'outputs before any masking. A byte enable is itself omitted only when its outer word enable '
             'is known 0; each byte condition includes that complete outer enable.' % probe_phrase, '']
    for group in spec['groups']:
        verb = 'is' if len(group['data']) == 1 else 'are'
        lines.append('- %s %s not compared at samples where %s is known `0`; %s outputs `x` in these positions.'
                     % (_names(group['data']), verb, _code(group['qualifier'].strip()), probe_phrase))
    return lines
