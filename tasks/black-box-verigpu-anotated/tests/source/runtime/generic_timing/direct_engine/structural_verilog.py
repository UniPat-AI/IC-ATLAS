"""Parse the explicit structural submission grammar, before invoking a tool.

This is a positive grammar, not a search for forbidden words. Comments and
escaped identifiers cannot introduce behavioral constructs. Yosys performs
constant parameter/width elaboration; a separate graph audit validates leaves.
"""
import re


class NetlistSyntaxError(ValueError):
    pass


TOKEN = re.compile(r'''(?P<directive>`(?:timescale|default_nettype|celldefine|endcelldefine)(?![A-Za-z0-9_$])[^\r\n]*)|(?P<space>\s+)|(?P<comment>//[^\n]*|/\*.*?\*/)|(?P<string>"(?:\\.|[^"\\])*" )|(?P<escape>\\[^\s]+)|(?P<number>(?:[0-9][0-9_]*)?'[sS]?[bBoOdDhH][0-9a-fA-F_xXzZ?]+|'[01xXzZ]|[0-9][0-9_]*)|(?P<id>[A-Za-z_$][A-Za-z0-9_$]*)|(?P<op>\(\*|\*\)|===|!==|>>>|<<<|<<|>>|<=|>=|==|!=|&&|\|\||\+:|-:|[()\[\]{}.,;:#=+*/%&|^~!<>?-])'''.replace('*" )', '*")'), re.S | re.X)
NAME = re.compile(r'(?:[A-Za-z_$][A-Za-z0-9_$]*|\\[^\s]+)\Z')
PREC = {'||': 1, '&&': 2, '|': 3, '^': 4, '&': 5, '==': 6, '!=': 6,
        '===': 6, '!==': 6, '<': 7, '>': 7, '<=': 7, '>=': 7,
        '<<': 8, '>>': 8, '<<<': 8, '>>>': 8, '+': 9, '-': 9,
        '*': 10, '/': 10, '%': 10}


def lex(text, source):
    result, offset = [], 0
    while offset < len(text):
        if text.startswith('/*', offset):
            end = text.find('*/', offset+2)
            if end < 0: raise NetlistSyntaxError(str(source)+': unterminated block comment')
            offset = end+2
            continue
        match = TOKEN.match(text, offset)
        if not match:
            line = text.count('\n', 0, offset) + 1
            raise NetlistSyntaxError(f'{source}:{line}: unsupported token {text[offset:offset+24]!r}')
        if match.lastgroup not in ('space', 'comment', 'directive'):
            result.append(match.group())
        offset = match.end()
    return result


def ident(token):
    return token[1:] if token.startswith('\\') else token


class Parser:
    def __init__(self, text, source):
        self.tokens = lex(text, source)
        self.i, self.source = 0, source
        self.module = None
        self.expression_depth = 0

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, expected=None):
        value = self.peek()
        if value is None or expected is not None and value != expected:
            raise NetlistSyntaxError(f'{self.source}: token {self.i}: expected {expected!r}, got {value!r}')
        self.i += 1
        return value

    def name(self):
        value = self.take()
        if not NAME.fullmatch(value) or value.startswith('$'):
            raise NetlistSyntaxError('explicit structural identifier required: ' + value)
        return ident(value)

    def expression(self, minimum=0):
        self.expression_depth += 1
        if self.expression_depth > 128:
            raise NetlistSyntaxError('constant/connection expression nesting exceeds128')
        try:
            return self._expression(minimum)
        finally:
            self.expression_depth -= 1

    def _expression(self, minimum=0):
        token = self.take()
        if token in ('+', '-', '~', '!'):
            node = ('unary', token, self.expression(11))
        elif token == '(':
            node = self.expression()
            self.take(')')
        elif token == '{':
            first = self.expression()
            if self.peek() == '{':
                self.take('{')
                contents = [self.expression()]
                while self.peek() == ',':
                    self.take(','); contents.append(self.expression())
                self.take('}'); self.take('}')
                node = ('repeat', first, ('concat', contents))
            else:
                contents = [first]
                while self.peek() == ',':
                    self.take(','); contents.append(self.expression())
                self.take('}')
                node = ('concat', contents)
        elif token == '$clog2':
            self.take('('); node = ('call', token, self.expression()); self.take(')')
        elif NAME.fullmatch(token) and not token.startswith('$'):
            node = ('name', ident(token))
        elif re.fullmatch(r"(?:[0-9][0-9_]*)?'[sS]?[bBoOdDhH][0-9a-fA-F_xXzZ?]+|'[01xXzZ]|[0-9][0-9_]*", token):
            node = ('number', token)
        else:
            raise NetlistSyntaxError('unsupported structural expression atom: ' + token)
        while self.peek() == '[':
            self.take('['); index = [self.expression()]
            if self.peek() in (':', '+:', '-:'):
                index.append(self.take()); index.append(self.expression())
            self.take(']'); node = ('select', node, index)
        while self.peek() in PREC and PREC[self.peek()] >= minimum:
            operator = self.take()
            node = ('binary', operator, node, self.expression(PREC[operator] + 1))
        if minimum == 0 and self.peek() == '?':
            self.take('?'); yes = self.expression(); self.take(':')
            node = ('ternary', node, yes, self.expression())
        return node

    def constant(self, node, names):
        kind = node[0]
        if kind == 'number': return True
        if kind == 'name': return node[1] in names
        if kind == 'unary': return self.constant(node[2], names)
        if kind == 'binary': return self.constant(node[2], names) and self.constant(node[3], names)
        if kind == 'ternary': return all(self.constant(n, names) for n in node[1:])
        if kind == 'call': return self.constant(node[2], names)
        if kind == 'concat': return all(self.constant(n, names) for n in node[1])
        if kind == 'repeat': return self.constant(node[1], names) and self.constant(node[2], names)
        if kind == 'select': return self.constant(node[1], names) and all(isinstance(n, str) or self.constant(n, names) for n in node[2])
        return False

    def connection(self, node, names, lhs=False):
        if not lhs and self.constant(node, names): return True
        kind = node[0]
        if kind == 'name': return node[1] not in names
        if kind == 'select':
            return self.connection(node[1], names, lhs) and all(isinstance(n, str) or self.constant(n, names) for n in node[2])
        if kind == 'concat': return all(self.connection(n, names, lhs) for n in node[1])
        if not lhs and kind == 'repeat': return self.constant(node[1], names) and self.connection(node[2], names)
        return False

    def attributes(self):
        result = {}
        while self.peek() == '(*':
            self.take('(*')
            while True:
                name = self.name()
                if name not in ('src', 'hdlname', 'keep', 'keep_hierarchy', 'init'):
                    raise NetlistSyntaxError('attribute outside structural contract: ' + name)
                value = ('number', '1')
                if self.peek() == '=':
                    self.take('=')
                    if self.peek() is None:
                        raise NetlistSyntaxError('unterminated attribute value')
                    if self.peek().startswith('"'):
                        value = ('string', self.take())
                    else: value = self.expression()
                result[name] = value
                if self.peek() != ',': break
                self.take(',')
            self.take('*)')
        return result

    def ranges(self):
        result=[]
        while self.peek() == '[':
            self.take('[');start=self.i;left=self.expression();left_tokens=self.tokens[start:self.i]
            self.take(':');start=self.i;right=self.expression();right_tokens=self.tokens[start:self.i];self.take(']')
            self.module['constants'].extend((left,right))
            result.append({'left':left,'right':right,'left_tokens':left_tokens,'right_tokens':right_tokens})
        return result

    def parameter_declaration(self, header=False):
        declaration_start=self.i;kind=self.peek();declared_names=[]
        if kind in ('parameter','localparam'):self.parameter_kind=kind
        elif header:kind=getattr(self,'parameter_kind','parameter')
        if self.peek() in ('parameter', 'localparam'):
            self.take()
        elif not header:
            raise NetlistSyntaxError('parameter declaration required')
        if self.peek() in ('integer', 'int', 'wire'): self.take()
        if self.peek() in ('signed', 'unsigned'): self.take()
        self.ranges()
        while True:
            name = self.name(); self.module['parameters'].add(name);declared_names.append(name)
            self.take('='); self.module['constants'].append(self.expression())
            if self.peek() != ',': break
            if header: break
            self.take(',')
        if not header: self.take(';')
        self.module['parameter_declarations'].append({'header':header,'kind':kind,'names':declared_names,'tokens':self.tokens[declaration_start:self.i]})

    def declaration(self, header=False):
        direction = self.take()
        if self.peek() == 'wire': self.take()
        if self.peek() in ('signed', 'unsigned'): self.take()
        self.ranges()
        while True:
            name = self.name()
            if direction in ('input', 'output', 'inout'):
                self.module['ports'].add(name)
            self.ranges()
            if self.peek() == '=':
                if direction != 'wire': raise NetlistSyntaxError('only wire declaration aliases are permitted')
                self.take('='); self.module['connections'].append((self.expression(), False))
            if self.peek() != ',': break
            if header and self.i+1 < len(self.tokens) and self.tokens[self.i+1] in ('input', 'output', 'inout'): break
            self.take(',')
        if not header: self.take(';')

    def instance(self):
        declaration_start=self.i
        cell_type = self.name()
        parameters = []
        if self.peek() == '#':
            self.take('#'); self.take('(')
            if self.peek() != ')':
                while True:
                    if self.peek() == '.':
                        self.take('.'); parameter_name = self.name(); self.take('(')
                        value = self.expression(); self.take(')')
                    else: parameter_name, value = None, self.expression()
                    parameters.append((parameter_name, value)); self.module['constants'].append(value)
                    if self.peek() != ',': break
                    self.take(',')
            self.take(')')
        parameter_tokens=self.tokens[declaration_start+1:self.i]
        while True:
            instance_name = self.name();array_ranges=self.ranges(); self.take('(')
            named, positional = [], []
            if self.peek() != ')':
                while True:
                    if self.peek() == '.':
                        self.take('.'); pin = self.name(); self.take('(')
                        value = None if self.peek() == ')' else self.expression(); self.take(')')
                        named.append(pin)
                    else:
                        value = self.expression(); positional.append(value)
                    if value is not None: self.module['connections'].append((value, False))
                    if self.peek() != ',': break
                    self.take(',')
            self.take(')')
            if named and positional or len(named) != len(set(named)):
                raise NetlistSyntaxError('mixed or repeated instance ports')
            self.module['instances'].append({'type': cell_type, 'name': instance_name, 'parameters': parameters, 'named_ports': named, 'positional_port_count': len(positional), 'array_ranges':array_ranges,'parameter_tokens':parameter_tokens,'declaration_token_index':declaration_start})
            if self.peek() != ',': break
            self.take(',')
        self.take(';')

    def modules(self):
        result = []
        while self.peek() is not None:
            attrs = self.attributes()
            if 'init' in attrs: raise NetlistSyntaxError('initial-state attributes are not accepted')
            module_token_index=self.i;self.parameter_kind='parameter'
            self.take('module'); name = self.name()
            self.module = {'name': name, 'ports': set(), 'parameters': set(), 'constants': [], 'connections': [], 'instances': [],'parameter_declarations':[],'module_token_index':module_token_index}
            if self.peek() == '#':
                self.take('#'); self.take('(')
                while True:
                    self.parameter_declaration(header=True)
                    if self.peek() != ',': break
                    self.take(',')
                    # Every declaration repeats parameter; this is an explicit
                    # subset of structural Verilog, documented in the contract.
                self.take(')')
            self.take('(')
            if self.peek() != ')':
                while True:
                    if self.peek() in ('input', 'output', 'inout'): self.declaration(header=True)
                    else: self.module['ports'].add(self.name())
                    if self.peek() != ',': break
                    self.take(',')
            self.take(')'); self.take(';')
            while self.peek() != 'endmodule':
                if self.peek() is None: raise NetlistSyntaxError('unterminated module ' + name)
                attrs = self.attributes(); token = self.peek()
                if 'init' in attrs:
                    raise NetlistSyntaxError('initial-state attributes are not accepted')
                if token in ('input', 'output', 'inout', 'wire'): self.declaration()
                elif token in ('parameter', 'localparam'): self.parameter_declaration()
                elif token == 'assign':
                    self.take(); left = self.expression(); self.take('='); right = self.expression(); self.take(';')
                    self.module['connections'].extend(((left, True), (right, False)))
                elif token in ('always', 'always_comb', 'always_ff', 'always_latch', 'initial', 'generate', 'if', 'for', 'begin', 'function', 'task', 'defparam', 'specify', 'reg', 'logic'):
                    raise NetlistSyntaxError('only explicit structural declarations/instances/aliases are permitted; got ' + token)
                else: self.instance()
            self.take('endmodule')
            names = self.module['parameters']
            for expression in self.module['constants']:
                if not self.constant(expression, names): raise NetlistSyntaxError('parameter/range/index expression depends on a signal')
            for expression, lhs in self.module['connections']:
                if not self.connection(expression, names, lhs): raise NetlistSyntaxError('assign/port expression is not a wire alias, select, concatenation or constant')
            result.append(self.module)
        return result


def validate_sources(sources, library_cells, top='dut'):
    modules = {}
    for source_index,(source, text) in enumerate(sources):
        try:
            parsed = Parser(text, str(source)).modules()
        except RecursionError as exc:
            raise NetlistSyntaxError('structural expression nesting exceeds parser limit') from exc
        for module in parsed:
            name = module['name']
            if name in library_cells: raise NetlistSyntaxError('submission redefines a fixed library cell: ' + name)
            if name in modules: raise NetlistSyntaxError('duplicate module: ' + name)
            module['source_file_index']=source_index
            modules[name] = module
    if top not in modules: raise NetlistSyntaxError('required top module missing: ' + top)
    for module in modules.values():
        for instance in module['instances']:
            if instance['type'] not in modules and instance['type'] not in library_cells:
                raise NetlistSyntaxError('unknown module/library cell: ' + instance['type'])
            if instance['type'] in library_cells:
                external = library_cells[instance['type']]['pins']
                if set(instance['named_ports']) - set(external):
                    raise NetlistSyntaxError('unknown fixed-library external pin: ' + instance['type'])
                if instance['positional_port_count'] > len(external):
                    raise NetlistSyntaxError('too many fixed-library external pins: ' + instance['type'])
    return modules
