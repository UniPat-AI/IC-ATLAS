"""Parse, preprocess and rewrite HDL through the Slang concrete syntax tree.

This is not a text scanner. SystemNameSyntax distinguishes builtins from escaped
user identifiers. Only complete parsed statements are replaced. Macro and include
expansion is performed by Slang before traversal. CLI receives one JSON request.
Run in the same bounded, filesystem-confined child used for synthesis.
"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / 'pylib'))
import pyslang
from pyslang import syntax as syn

SIM_TASKS = frozenset(
    ['$'+base+radix for base in ('display','write','strobe','monitor') for radix in ('','b','h','o')]
    + ['$'+n for n in ('monitoron','monitoroff','info','warning','error','fatal','finish','stop',
                      'timeformat','printtimescale','asserton','assertoff','assertkill','assertcontrol',
                      'assertpasson','assertpassoff','assertfailon','assertfailoff','assertnonvacuouson','assertvacuousoff')])
# One file/system/foreign-I/O family list, inspected before any ignored statement is removed.
FORBIDDEN = frozenset(
    ['$readmemh','$readmemb','$writememh','$writememb']
    + ['$f'+base+radix for base in ('display','write','strobe','monitor') for radix in ('','b','h','o')]
    + ['$'+name for name in ('fopen','fclose','fread','fscanf','fgets','fgetc','ungetc','fseek','ftell',
        'frewind','getenv','input','key','nokey','log','nolog','save','restart','incsave','cpure','sreadmemh','sreadmemb','swritememh','swritememb','rewind','fflush','feof','ferror','system','sdf_annotate','test$plusargs','value$plusargs','c','c32','c64')])

ASSERT_STATEMENTS = frozenset(getattr(syn.SyntaxKind,k) for k in (
    'ImmediateAssertStatement','ImmediateAssumeStatement','ImmediateCoverStatement',
    'AssertPropertyStatement','AssumePropertyStatement','CoverPropertyStatement','CoverSequenceStatement',
    'RestrictPropertyStatement') if hasattr(syn.SyntaxKind,k))
ASSERT_MEMBERS = frozenset(getattr(syn.SyntaxKind,k) for k in (
    'ConcurrentAssertionMember','ImmediateAssertionMember','PropertyDeclaration','SequenceDeclaration'))

class Rejected(ValueError): pass


def sanitize(sources, output, *, include_dirs=(), defines=(), allow_readmem=False, package_root=None, automatic=False, assertions_only=False, single_unit=True):
    if not single_unit and len(sources)>1:
        raise Rejected('independent compilation units must be normalized separately')
    sm = pyslang.SourceManager()
    pp = pyslang.parsing.PreprocessorOptions()
    pp.predefines = list(defines)
    pp.additionalIncludePaths = list(include_dirs)
    pp.maxIncludeDepth = 32
    opts = pyslang.Bag(); opts.preprocessorOptions = pp
    lexer=pyslang.parsing.LexerOptions()
    handlers={vendor:{'translate_off':syn.CommentHandler(
        syn.CommentHandler.Kind.TranslateOff,'translate_on')} for vendor in ('synopsys','synthesis')}
    lexer.commentHandlers=handlers
    opts.lexerOptions=lexer
    parser = pyslang.parsing.ParserOptions(); parser.maxRecursionDepth=512
    opts.parserOptions=parser
    tree = syn.SyntaxTree.fromFiles(list(map(str,sources)), sm, opts)
    if automatic:
        included={sm.getFullPath(x.buffer.id).resolve() for x in tree.getIncludeDirectives()}
        kept=[x for x in sources if Path(x).resolve() not in included]
        if kept!=sources:
            tree=syn.SyntaxTree.fromFiles(list(map(str,kept)),sm,opts)
    if assertions_only and any(d.isError() for d in tree.diagnostics):
        # Native Verilog permits hardware identifiers that SV reserves.
        # Retry through Slang's real Verilog2005 grammar, under the same process budget.
        pp.languageVersion=pyslang.LanguageVersion.v1364_2005
        parser.languageVersion=pyslang.LanguageVersion.v1364_2005
        opts.preprocessorOptions=pp;opts.parserOptions=parser
        tree=syn.SyntaxTree.fromFiles(list(map(str,kept if automatic else sources)),sm,opts)
    if package_root is not None:
        root=Path(package_root).resolve()
        for buf in sm.getAllBuffers():
            path=sm.getFullPath(buf)
            if sm.getBufferKind(buf) in (pyslang.BufferKind.Macro,pyslang.BufferKind.MacroArg):continue
            if str(path).startswith('<unnamed_buffer'):continue
            if not path.resolve().is_relative_to(root):
                raise Rejected('preprocessor input lies outside package')
    errors=[d for d in tree.diagnostics if d.isError()]
    if errors:
        raise Rejected('HDL preprocessing/parsing failed: '+str(errors[0].code))
    # Inspect the original parsed tree before discarding statements, including
    # their argument lists and assertion actions. No source I/O can hide there.
    removed=[]
    # Escaped identifiers are ordinary IdentifierNameSyntax, not SystemNameSyntax. A declared user task or
    # function keeps its hardware meaning; an undeclared escaped builtin call must not disappear with an assert.
    # Declaration lookup follows actual syntax ancestors. A same-named task in another module or an unrelated
    # generate block does not exempt a builtin call here.
    declarations={}
    def scope_key(node):
        r=node.sourceRange
        return (node.kind.name,r.start.buffer.id,r.start.offset,r.end.buffer.id,r.end.offset)
    def collect_declaration(node):
        if node.kind in (syn.SyntaxKind.TaskDeclaration,syn.SyntaxKind.FunctionDeclaration):
            name=node.prototype.name
            if isinstance(name,syn.IdentifierNameSyntax) and node.parent is not None:
                declarations.setdefault(scope_key(node.parent),set()).add(name.identifier.valueText)
    tree.root.visit(collect_declaration)
    def is_declared(node,name):
        parent=node.parent
        while parent is not None:
            if name in declarations.get(scope_key(parent),()): return True
            parent=parent.parent
        return False
    def inspect(node):
        if node.kind in (syn.SyntaxKind.DPIImport, syn.SyntaxKind.DPIExport):
            raise Rejected('foreign bindings are unsupported')
        escaped=False
        if isinstance(node,syn.SystemNameSyntax):
            name=node.systemIdentifier.valueText
        elif isinstance(node,syn.IdentifierNameSyntax):
            name=node.identifier.valueText
            parent=node.parent
            call=(isinstance(parent,syn.InvocationExpressionSyntax) and node.isEquivalentTo(parent.left)) or \
                 (isinstance(parent,syn.ExpressionStatementSyntax) and node.isEquivalentTo(parent.expr))
            if not call or is_declared(node,name): return
            escaped=True
        else:
            return
        if name not in FORBIDDEN and not (name.startswith('$c') and name[2:].isdigit()): return
        if allow_readmem and name in ('$readmemh','$readmemb'):
            call=node.parent
            # These are hardware initialization tasks, not expression-valued functions. A call hidden in an
            # ignored assertion action can only read a literal package-local file; otherwise erasing the
            # assertion would hide the read from the native frontend's filesystem/dependency checks.
            if not isinstance(call,syn.InvocationExpressionSyntax) or not isinstance(call.parent,syn.ExpressionStatementSyntax):
                raise Rejected('memory initialization tasks cannot be used as expressions')
            parent=call.parent
            ignored=False
            while parent is not None:
                if parent.kind in ASSERT_STATEMENTS or parent.kind in ASSERT_MEMBERS: ignored=True
                parent=parent.parent
            if ignored:
                args=[x.expr for x in call.arguments.parameters if isinstance(x,syn.OrderedArgumentSyntax)]
                argument=args[0] if args else None
                while isinstance(argument,(syn.SimplePropertyExprSyntax,syn.SimpleSequenceExprSyntax)):
                    if isinstance(argument,syn.SimpleSequenceExprSyntax) and argument.repetition is not None: break
                    argument=argument.expr
                if argument is None or argument.kind!=syn.SyntaxKind.StringLiteralExpression:
                    raise Rejected('memory initialization in an ignored assertion requires a literal package-local file')
                path=(Path(package_root)/argument.literal.valueText).resolve()
                if not path.is_relative_to(Path(package_root).resolve()) or not path.is_file():
                    raise Rejected('memory initialization in an ignored assertion reads outside the package or a missing file')
            return
        raise Rejected('external file/system I/O and foreign bindings are unsupported: '+name)
    tree.root.visit(inspect)
    empty_tree=syn.SyntaxTree.fromText('module empty; initial ; endmodule')
    empty=empty_tree.root.members[0].statement
    empty_member=syn.SyntaxTree.fromText('module empty;;endmodule').root.members[0]
    def rewrite(node, writer):
        if node.kind == syn.SyntaxKind.ElabSystemTask and node.name.valueText in SIM_TASKS:
            writer.replace(node,empty_member,preserveTrivia=True); removed.append(node.name.valueText)
        elif node.kind in ASSERT_MEMBERS:
            writer.replace(node,empty_member,preserveTrivia=True); removed.append(node.kind.name)
        elif node.kind in ASSERT_STATEMENTS:
            writer.replace(node,empty,preserveTrivia=True); removed.append(node.kind.name)
        elif not assertions_only and isinstance(node,syn.ExpressionStatementSyntax):
            expr=node.expr
            if isinstance(expr,syn.InvocationExpressionSyntax): expr=expr.left
            if isinstance(expr,syn.SystemNameSyntax):
                name=expr.systemIdentifier.valueText
                if name in SIM_TASKS or name.startswith('$dump'):
                    writer.replace(node,empty,preserveTrivia=True); removed.append(name)
    cleaned=syn.rewrite(tree,rewrite)
    # Print Slang's expanded token stream. Preserve semantic directives, while
    # macro definitions/conditionals/includes and disabled source remain gone.
    # All identification is through native directive node kinds.
    printer=syn.SyntaxPrinter(sm)
    printer.setExpandMacros(True).setExpandIncludes(True).setIncludeDirectives(False).setIncludeComments(True)
    semantic_directives={getattr(syn.SyntaxKind,k) for k in (
        'DefaultNetTypeDirective','UnconnectedDriveDirective','NoUnconnectedDriveDirective',
        'TimeScaleDirective','ResetAllDirective','BeginKeywordsDirective','EndKeywordsDirective',
        'CellDefineDirective','EndCellDefineDirective') if hasattr(syn.SyntaxKind,k)}
    if assertions_only:
        # These lexical directives have already been applied by the real parser.
        # The native Verilog2005 backend has no implementation of the directives.
        semantic_directives -= {getattr(syn.SyntaxKind,k) for k in
            ('BeginKeywordsDirective','EndKeywordsDirective') if hasattr(syn.SyntaxKind,k)}
    stack=[iter([cleaned.root])]
    while stack:
        obj=next(stack[-1],None)
        if obj is None:
            stack.pop();continue
        if isinstance(obj,pyslang.parsing.Token):
            for trivia in obj.trivia:
                if trivia.kind==pyslang.parsing.TriviaKind.Directive:
                    directive=trivia.syntax()
                    if directive.kind in semantic_directives:
                        printer.append('\n'+str(directive)+'\n')
            printer.print(obj)
        elif hasattr(obj,'__iter__'):
            stack.append(iter(obj))
    text=printer.str()
    if len(text.encode())>64*1024*1024: raise Rejected('preprocessed HDL exceeds 64 MiB')
    Path(output).write_text(text)
    return {'format':'slang-syntax-sanitize-v1','sources':list(map(str,sources)),
            'removed_count':len(removed),'removed_kinds':sorted(set(removed)),
            'output_bytes':len(text.encode()),'slang_version':pyslang.__version__}



def restrict_filesystem(paths):
    """Unprivileged Landlock boundary, inherited by every later tool child."""
    import ctypes,os
    libc=ctypes.CDLL(None,use_errno=True)
    class Ruleset(ctypes.Structure): _fields_=[('handled_access_fs',ctypes.c_uint64)]
    class Rule(ctypes.Structure):
        _pack_=1
        _fields_=[('allowed_access',ctypes.c_uint64),('parent_fd',ctypes.c_int32)]
    def call(n,*args):
        value=libc.syscall(n,*args)
        if value<0: raise OSError(ctypes.get_errno(),'frontend filesystem sandbox failed')
        return value
    mask=1|4|8
    desc=call(444,ctypes.byref(Ruleset(mask)),ctypes.sizeof(Ruleset),0)
    try:
        for name in paths:
            if not os.path.exists(name):continue
            fd=os.open(name,os.O_PATH|os.O_CLOEXEC)
            try:call(445,desc,1,ctypes.byref(Rule(mask if os.path.isdir(name) else 5,fd)),0)
            finally:os.close(fd)
        if libc.prctl(38,1,0,0,0):raise OSError(ctypes.get_errno(),'no_new_privs failed')
        call(446,desc,0)
    finally:os.close(desc)

def discover(sources, package_root, include_dirs=(), defines=()):
    """Ask the real preprocessor which package files were textually included.

    This step does not judge source syntax: native Verilog permits identifiers
    that SystemVerilog reserves. The native front end is the language authority.
    """
    root=Path(package_root).resolve()
    sm=pyslang.SourceManager(); pp=pyslang.parsing.PreprocessorOptions()
    pp.predefines=list(defines);pp.additionalIncludePaths=list(map(str,include_dirs));pp.maxIncludeDepth=32
    options=pyslang.Bag();options.preprocessorOptions=pp
    parser=pyslang.parsing.ParserOptions();parser.maxRecursionDepth=512;options.parserOptions=parser
    tree=syn.SyntaxTree.fromFiles(list(map(str,sources)),sm,options)
    for buf in sm.getAllBuffers():
        path=sm.getFullPath(buf)
        if path.is_absolute() and not path.resolve().is_relative_to(root):
            raise Rejected('preprocessor input lies outside package')
    return {'included': sorted({str(sm.getFullPath(x.buffer.id).resolve()) for x in tree.getIncludeDirectives()})}

def main():
    req=json.load(sys.stdin)
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3))
    resource.setrlimit(resource.RLIMIT_FSIZE,(64*1024**2,64*1024**2))
    if req.get('package_root'):
        restrict_filesystem([req['package_root'], str(Path(__file__).resolve().parent),
                             '/usr','/lib','/lib64','/bin','/dev/null'])
    try:
        result=discover(**req) if req.pop('discover_only',False) else sanitize(**req)
    except (ValueError,RuntimeError,RecursionError,MemoryError,OSError) as error:
        print(json.dumps({'rejected':str(error)}));return 42
    print(json.dumps(result));return 0

if __name__=='__main__': sys.exit(main())
