"""Mechanical row encoding for the public probe port schema.

Input rows carry the functional inputs only. An output row carries, after the literal C, the functional outputs and every SRAM pin sampled 4 ns into the row and the SRAM pins again 9 ns into the row (field names ending in @9); see OUTPUTS for the exact order."""
import re
CONTROL_MAX_BYTES = 16777216
INPUTS = {'rst': 1, 'input4': 1, 'input1': 14, 'input3': 14, 'input0': 1, 'input2': 8}
OUTPUTS = {'output0': 1, 'output1': 1, 'output2': 16, 'sram0_we': 1, 'sram0_waddr': 14, 'sram0_wdata': 8, 'sram0_raddr': 14, 'sram1_we': 1, 'sram1_waddr': 9, 'sram1_wdata': 13, 'sram1_raddr': 9, 'sram0_we@9': 1, 'sram0_waddr@9': 14, 'sram0_wdata@9': 8, 'sram0_raddr@9': 14, 'sram1_we@9': 1, 'sram1_waddr@9': 9, 'sram1_wdata@9': 13, 'sram1_raddr@9': 9, 'sram0_rdata': 8, 'sram1_rdata': 13, 'sram0_rdata@9': 8, 'sram1_rdata@9': 13}
FORMATS = {'rst': 'd', 'input4': 'd', 'input1': 'd', 'input3': 'd', 'input0': 'd', 'input2': 'd'}

def input_token(name,value):
    width=INPUTS[name]
    if FORMATS[name]=='d':
        if type(value)is not int or not 0<=value<(1<<width):raise ValueError(name+' must be an unsigned decimal integer fitting its width')
        return str(value)
    if type(value)is int and 0<=value<(1<<width):return format(value,'0'+str(width)+'b')
    if isinstance(value,str) and len(value)==width and not(set(value)-set('01xz')):return value
    raise ValueError(name+' must fit its width or be a full-width lowercase 01xz word')

def parse_row(text):
    fields=text.split()
    if len(fields)!=len(INPUTS):raise ValueError('expected '+str(len(INPUTS))+' fields in public port order')
    values={}
    for word,(name,width) in zip(fields,INPUTS.items()):
        if FORMATS[name]=='d':
            if not re.fullmatch('[0-9]+',word):raise ValueError(name+' requires decimal digits')
            digits = word.lstrip('0') or '0'
            if len(digits) > len(str((1 << width) - 1)):
                raise ValueError(name+' must fit its public width')
            value=int(digits)
        else:value=word
        input_token(name,value)
        values[name]=value
    return values

def encode_values(values):
    if set(values)!=set(INPUTS):raise ValueError('complete public input row required')
    return ' '.join(input_token(name,values[name]) for name in INPUTS)

def input_bits(name,word):
    if FORMATS[name]=='b':return input_token(name,word)
    return format(int(word),'0'+str(INPUTS[name])+'b')


def parse_native_fragments(first, read_more, *, allow_eof=False):
    """Normalize one native row with memory bounded by its fixed field widths."""
    names = list(INPUTS)
    values, token, active, field = {}, '', False, 0
    fragment = first
    def finish():
        nonlocal token, active, field
        if not active:
            return
        if field >= len(names):
            raise ValueError('too many public input fields')
        name = names[field]
        value = int(token or '0') if FORMATS[name] == 'd' else token
        input_token(name, value)
        values[name] = value
        field += 1
        token, active = '', False
    while True:
        if isinstance(fragment, bytes):
            fragment = fragment.decode('ascii')
        for char in fragment:
            if char == '\n':
                finish()
                if field != len(names):
                    raise ValueError('incomplete public input row')
                return values
            if char in ' \t\r\v\f':
                finish()
                continue
            if field >= len(names):
                raise ValueError('too many public input fields')
            name = names[field]
            active = True
            if FORMATS[name] == 'd':
                if char not in '0123456789':
                    raise ValueError('decimal public input field required')
                if char != '0' or token:
                    token += char
                if len(token) > len(str((1 << INPUTS[name]) - 1)):
                    raise ValueError('public input value exceeds its width')
            else:
                if char not in '01xz':
                    raise ValueError('full-width lowercase public binary word required')
                token += char
                if len(token) > INPUTS[name]:
                    raise ValueError('public binary word exceeds its width')
        fragment = read_more()
        if not fragment:
            if allow_eof:
                finish()
                if field == len(names):
                    return values
            raise ValueError('native row needs a complete newline-terminated record')


def read_native_row(reader):
    first = reader.readline(65536)
    if not first:
        return None
    if first.endswith(b'\n'):
        return parse_row(first.decode('ascii'))
    return parse_native_fragments(first, lambda: reader.readline(65536))
