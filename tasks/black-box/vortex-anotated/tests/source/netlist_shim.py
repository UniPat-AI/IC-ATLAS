"""Submission normalisation run by /tests/test.sh before the sealed verifier (ChiprogramBench, 2026-11-10).

1. Directives. `timescale, `default_nettype, `celldefine and `endcelldefine are overwritten with spaces of the same
   length. The directive-accepting reader (directive_lexer.py, sha256 f6787052...) drops these tokens exactly as it
   drops whitespace, so the token stream, line numbers and reader projection are unchanged.
2. Implicit nets. Standard Verilog (IEEE 1364-2005 6.5) implicitly declares a scalar wire for an undeclared plain
   identifier used in a module-instance port connection or as the target of a continuous assignment. The sealed reader
   runs Yosys with -noautowire, which rejects such netlists, although the task documents never required explicit
   declarations. For every module, each such identifier that is not declared anywhere in that module gets an explicit
   `wire` declaration. It is appended to the line that ends the module header, so later line numbers do not move.
   Bit- or part-selects of undeclared names are left as they are and stay errors. A file with its own
   `default_nettype none is not given implicit declarations.

Files without directives or implicit nets are not touched. A file the lexer itself rejects is left as is, so the
sealed verifier rejects it exactly as before. Any failure here leaves the submission unchanged.
"""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from directive_lexer import TOKEN

DECL = {'input', 'output', 'inout', 'wire', 'reg', 'tri', 'tri0', 'tri1', 'wand', 'wor', 'triand', 'trior', 'supply0',
        'supply1', 'logic', 'integer', 'genvar', 'parameter', 'localparam', 'uwire', 'trireg', 'real', 'time', 'bit'}
KEYWORDS = DECL | {'module', 'endmodule', 'assign', 'signed', 'unsigned', 'begin', 'end', 'generate', 'endgenerate',
                   'for', 'if', 'else', 'always', 'initial', 'posedge', 'negedge', 'or', 'and', 'not', 'buf', 'nand',
                   'nor', 'xor', 'xnor', 'defparam', 'function', 'endfunction', 'task', 'endtask', 'case', 'endcase',
                   'default', 'specify', 'endspecify', 'primitive', 'endprimitive', 'macromodule'}

def tokens(text):
    """[(kind, value, start, end)] with comments, spaces and directives dropped; None if the lexer rejects the text."""
    out, offset = [], 0
    while offset < len(text):
        if text.startswith('/*', offset):
            end = text.find('*/', offset + 2)
            if end < 0: return None
            offset = end + 2; continue
        m = TOKEN.match(text, offset)
        if not m: return None
        if m.lastgroup not in ('space', 'comment'): out.append((m.lastgroup, m.group(), m.start(), m.end()))
        offset = m.end()
    return out

def name(tok):
    k, v = tok[0], tok[1]
    if k == 'escape': return v
    if k == 'id' and v not in KEYWORDS: return v
    return None

def implicit_declarations(toks):
    """{insert offset: [names]} for each module whose body uses undeclared plain identifiers as connections/targets."""
    inserts, i, n = {}, 0, len(toks)
    while i < n:
        if toks[i][1] not in ('module', 'macromodule'): i += 1; continue
        j = i + 1; declared = set()
        while j < n and toks[j][1] != ';':                       # header: every name in it counts as declared
            nm = name(toks[j]);  declared.add(nm) if nm else None; j += 1
        if j >= n: return inserts
        header_end = toks[j][3]; body = []; j += 1
        while j < n and toks[j][1] != 'endmodule': body.append(toks[j]); j += 1
        i = j + 1
        used, k, m = [], 0, len(body)
        while k < m:                                             # statement by statement
            s = k
            while k < m and body[k][1] != ';': k += 1
            st = body[s:k]; k += 1
            if not st: continue
            head = st[0][1]
            if head in DECL:
                for t in st:
                    nm = name(t)
                    if nm: declared.add(nm)
                continue
            if head == 'assign':                                 # targets of continuous assignments
                depth = 0
                for q, t in enumerate(st[1:], 1):
                    if t[1] in ('(', '[', '{'): depth += 1
                    elif t[1] in (')', ']', '}'): depth -= 1
                    elif t[1] == '=' and depth == 0:
                        for p in range(1, q):
                            nm = name(st[p])
                            if nm and (p + 1 >= q or st[p + 1][1] != '['): used.append(nm)
                        break
                continue
            # module instance: TYPE [#(...)] INST [range] ( connections )
            if name(st[0]) is None: continue
            p = 1
            if p < len(st) and st[p][1] == '#':
                depth = 0
                while p < len(st):
                    p += 1
                    if p >= len(st): break
                    if st[p][1] == '(': depth += 1
                    elif st[p][1] == ')':
                        depth -= 1
                        if depth == 0: p += 1; break
            if p >= len(st) or name(st[p]) is None: continue
            p += 1
            if p < len(st) and st[p][1] == '[':
                while p < len(st) and st[p][1] != ']': p += 1
                p += 1
            if p >= len(st) or st[p][1] != '(': continue
            for q in range(p + 1, len(st)):
                nm = name(st[q])
                if not nm or st[q - 1][1] == '.': continue           # skip .PIN names
                if q + 1 < len(st) and st[q + 1][1] in ('[', '('): continue
                used.append(nm)
        missing = []
        for nm in used:
            if nm not in declared and nm not in missing: missing.append(nm)
        if missing: inserts[header_end] = missing
    return inserts

def normalise(text):
    toks = tokens(text)
    if toks is None: return text, 0, 0
    directives = [(a, b) for k, v, a, b in toks if k == 'directive']
    strict = any(v.split()[0] == '`default_nettype' and len(v.split()) > 1 and v.split()[1] == 'none' for k, v, a, b in toks if k == 'directive')
    rest = [t for t in toks if t[0] != 'directive']
    inserts = {} if strict else implicit_declarations(rest)
    chars = list(text)
    for a, b in directives: chars[a:b] = ' ' * (b - a)
    out = ''.join(chars)
    for at in sorted(inserts, reverse=True):
        decl = ' wire ' + ', '.join(nm + (' ' if nm.startswith('\\') else '') for nm in inserts[at]) + ';'
        out = out[:at] + decl + out[at:]
    return out, len(directives), sum(len(v) for v in inserts.values())

def main(root, receipt):
    records = []
    for p in sorted(Path(root).rglob('*')):
        if p.is_symlink() or not p.is_file() or p.suffix not in ('.v', '.sv'): continue
        raw = p.read_bytes()
        try: text = raw.decode('utf-8')
        except UnicodeDecodeError: continue
        new, nd, ni = normalise(text)
        if new == text: continue
        b = new.encode('utf-8'); p.write_bytes(b)
        records.append(dict(file=str(p.relative_to(root)), directives_blanked=nd, implicit_nets_declared=ni,
                            before_sha256=hashlib.sha256(raw).hexdigest(), after_sha256=hashlib.sha256(b).hexdigest()))
    lexer = Path(__file__).resolve().parent / 'directive_lexer.py'
    Path(receipt).write_text(json.dumps(dict(format='chip-netlist-normalise-v2', lexer_sha256=hashlib.sha256(lexer.read_bytes()).hexdigest(),
                                             rewritten=records), indent=1) + '\n')

if __name__ == '__main__':
    try: main(sys.argv[1], sys.argv[2])
    except Exception as e: print('netlist normalisation skipped:', repr(e), file=sys.stderr)
