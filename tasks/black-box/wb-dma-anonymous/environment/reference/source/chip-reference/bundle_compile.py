"""Bounded implementation-directory compilation shared by all execution roles.

sources.f is declarative: one source path, +incdir+DIR[+DIR...], or
+define+NAME[=VALUE][+NAME[=VALUE]...] per line. Blank lines and whole-line
# or // comments are ignored. No shell syntax or compiler directives are run.
"""
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import stat

MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 1024
ENTRIES = {'verilog': 'submit.v', 'systemverilog': 'submit.sv', 'vhdl': 'submit.vhd'}
UNITS = {'verilog': {'.v'}, 'systemverilog': {'.v', '.sv'}, 'vhdl': {'.vhd', '.vhdl'}}
HDL = {'.v', '.sv', '.vh', '.svh', '.vhd', '.vhdl'}
NAME = re.compile(r'[A-Za-z0-9_.-]+')
DEFINE = re.compile(r"([A-Za-z_][A-Za-z_0-9]*)(?:=([A-Za-z0-9_'./,:?~!%&|^*(){}\[\]<>+-]+))?")


def _relative(value, *, directory=False):
    if directory and value == '.':
        return value
    if (not isinstance(value, str) or not value or value.startswith('/')
            or any(p in ('', '.', '..') or NAME.fullmatch(p) is None for p in value.split('/'))):
        raise ValueError('paths must be literal relative bundle paths: '+str(value))
    return value


def _inventory(files, entry, language):
    if language not in ENTRIES:
        raise ValueError('unsupported source language')
    _relative(entry)
    if entry not in files:
        raise ValueError('compilation entry missing from bundle: '+entry)
    if PurePosixPath(entry).suffix.lower() not in UNITS[language]:
        raise ValueError('entry does not match source language')
    if not files or len(files) > MAX_FILES or sum(len(data) for data in files.values()) > MAX_BYTES:
        raise ValueError('submission exceeds 1024 files or 32 MiB')
    directories = {'.'}
    for name in files:
        _relative(name)
        path = PurePosixPath(name)
        directories.update(str(p) for p in path.parents)
        if path.suffix.lower() in HDL and path.suffix.lower() not in (
                UNITS[language] | ({'.vh', '.svh'} if language == 'systemverilog'
                                   else {'.vh'} if language == 'verilog' else set())):
            raise ValueError('bundle mixes unsupported source languages: '+name)
    if any(name in directories for name in files):
        raise ValueError('bundle path is both a file and a directory')
    return directories


def included_files(files, include_dirs, budget=None):
    # The HDL frontend interprets directives. Never lex untrusted HDL here.
    return set()


def parse_filelist(files, entry, language, budget=None):
    """Return relative ordered sources/include_dirs/defines for a byte inventory."""
    directories = _inventory(files, entry, language)
    explicit = 'sources.f' in files
    sources, includes, defines = [], [], []
    source_set, include_set, define_set = set(), set(), set()
    if explicit:
        for line in files['sources.f'].decode('utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith(('#', '//')):
                continue
            if line.startswith('+incdir+'):
                if language == 'vhdl':
                    raise ValueError('VHDL filelists do not support include directories')
                for value in line[len('+incdir+'):].split('+'):
                    _relative(value, directory=True)
                    if value not in directories or value in include_set:
                        raise ValueError('missing or duplicate include directory: '+value)
                    includes.append(value)
                    include_set.add(value)
            elif line.startswith('+define+'):
                if language == 'vhdl':
                    raise ValueError('VHDL filelists do not support defines')
                for value in line[len('+define+'):].split('+'):
                    if DEFINE.fullmatch(value) is None:
                        raise ValueError('invalid filelist define: '+value)
                    if value.split('=', 1)[0] in define_set:
                        raise ValueError('duplicate filelist define: '+value)
                    defines.append(value)
                    define_set.add(value.split('=', 1)[0])
            else:
                _relative(line)
                explicit_suffixes = UNITS[language] | ({'.vh', '.svh'} if language == 'systemverilog'
                                                     else {'.vh'} if language == 'verilog' else set())
                if line not in files or PurePosixPath(line).suffix.lower() not in explicit_suffixes:
                    raise ValueError('filelist source missing or not a compilation unit: '+line)
                if line in source_set:
                    raise ValueError('duplicate filelist compilation unit: '+line)
                sources.append(line)
                source_set.add(line)
        if entry not in sources:
            raise ValueError('sources.f must list the entry exactly once')
        # Explicit manifests specify the complete include path and source order.
        included_files(files, includes, budget)
    else:
        includes = sorted(directories, key=lambda d: (d != '.', d)) if language != 'vhdl' else []
        included = included_files(files, includes, budget)
        if entry in included:
            raise ValueError('entry cannot be textually included by another bundle file')
        sources = sorted(name for name in files if PurePosixPath(name).suffix.lower() in UNITS[language]
                         and name not in included and name != entry)
        # Dependencies precede the wrapper; packages with nonlexical dependencies
        # declare their order explicitly in sources.f.
        sources.append(entry)
    return {'sources': sources, 'include_dirs': includes, 'defines': defines}


def _read_directory(root):
    """Read regular files through no-follow descriptors, with the snapshot caps."""
    files = {}
    used = 0
    def walk(fd, prefix=''):
        nonlocal used
        for item in sorted(os.scandir(fd), key=lambda p: p.name):
            _relative(item.name)
            metadata = os.stat(item.name, dir_fd=fd, follow_symlinks=False)
            name = prefix+item.name
            if stat.S_ISDIR(metadata.st_mode):
                child = os.open(item.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    walk(child, name+'/')
                finally:
                    os.close(child)
            elif stat.S_ISREG(metadata.st_mode):
                if len(files) >= MAX_FILES or used+metadata.st_size > MAX_BYTES:
                    raise ValueError('submission exceeds 1024 files or 32 MiB')
                child = os.open(item.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                try:
                    if not stat.S_ISREG(os.fstat(child).st_mode):
                        raise ValueError('nonregular bundle file')
                    with os.fdopen(child, 'rb', closefd=False) as stream:
                        data = stream.read(MAX_BYTES-used+1)
                finally:
                    os.close(child)
                used += len(data)
                if used > MAX_BYTES:
                    raise ValueError('submission exceeds 32 MiB')
                files[name] = data
            else:
                raise ValueError('symlinks and special bundle files are not allowed')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in Path(root).absolute().parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        walk(fd)
    finally:
        os.close(fd)
    return files


class CompilationSources(list):
    """A normal Path list retaining its validated manifest options/inventory."""
    def __init__(self, sources, include_dirs, defines, files):
        super().__init__(sources)
        self.include_dirs = include_dirs
        self.defines = defines
        self.files = files


def reference_compilation_sources(root, manifest):
    """Retain the trusted original manifest's exact unit order and options."""
    import hashlib
    root = Path(root).absolute()
    files = _read_directory(root)
    units = manifest.get('files')
    includes = manifest.get('native_include_dirs', manifest.get('include_dirs', []))
    defines = manifest.get('defines', [])
    language = manifest.get('source_language')
    if (not isinstance(units, list) or not units
            or not all(isinstance(p, str) for p in units)
            or not isinstance(includes, list) or not all(isinstance(p, str) for p in includes)
            or not isinstance(defines, list) or not all(isinstance(p, str) for p in defines)):
        raise ValueError('invalid trusted reference compiler manifest')
    declared = manifest.get('effective_sha256')
    if not isinstance(declared, dict) or not set(units) <= declared.keys():
        raise ValueError('trusted reference lacks complete original source hashes')
    for name, expected in declared.items():
        _relative(name)
        if name not in files or hashlib.sha256(files[name]).hexdigest() != expected:
            raise ValueError('trusted original source hash differs: '+name)
    filelist = ''.join('+incdir+'+p+'\n' for p in includes)
    filelist += ''.join('+define+'+p+'\n' for p in defines)
    filelist += ''.join(p+'\n' for p in units)
    plan = parse_filelist({**files, 'sources.f': filelist.encode()}, units[-1], language)
    return CompilationSources([root/p for p in plan['sources']],
                              [root/p for p in plan['include_dirs']], plan['defines'],
                              [root/p for p in declared])


def compilation_sources(sources, *, language=None):
    """Expand a standard entry; retain explicit legacy nonentry source lists."""
    if isinstance(sources, CompilationSources):
        return sources
    sources = sources if isinstance(sources, list) else list(sources)
    if any(isinstance(p, dict) for p in sources):
        # Existing native VHDL adapters bind ordered units to their work library.
        # Preserve those records exactly; do not infer a different library.
        return sources
    paths = [Path(p).absolute() for p in sources]
    entries = [p for p in paths if p.name in ENTRIES.values()]
    if entries:
        if len(entries) != 1 or len(paths) != 1:
            raise ValueError('pass only the standard entry for an implementation bundle')
        entry = entries[0]
        files = _read_directory(entry.parent)
        if language is None:
            language = next(k for k, v in ENTRIES.items() if v == entry.name)
            # Historical .v entries used qualified SV readers with .sv helpers.
            # New matching-language staging enforces its explicit language first.
            if language == 'verilog' and any(PurePosixPath(p).suffix.lower() in {'.sv', '.svh'} for p in files):
                language = 'systemverilog'
        plan = parse_filelist(files, entry.name, language)
        from submission_bundle import validate_sources
        validate_sources(files, language=language, entry=entry.name)
        return CompilationSources([entry.parent/p for p in plan['sources']],
                                  [entry.parent/p for p in plan['include_dirs']], plan['defines'],
                                  [entry.parent/p for p in sorted(files)])
    # Pinned reference and synthesized intermediate callers can provide exact
    # source lists without a standard submission entry. They remain exact. The synthesized netlist is one
    # self-contained file: only the directories of the listed files are searched, never their subdirectories
    # (the work directory also holds the package copy).
    directories = {p.parent for p in paths}
    return CompilationSources(paths, sorted(directories), [], paths)


def compilation_options(sources):
    """Return safely quoted -I/-D tokens for shlex-based compiler consumers."""
    plan = compilation_sources(sources)
    return ' '.join(shlex.quote('-I'+str(p)) for p in plan.include_dirs) + (' ' if plan.include_dirs else '') + \
        ' '.join(shlex.quote('-D'+d) for d in plan.defines) + (' ' if plan.defines else '')


def yosys_options(sources):
    """-I<dir> and -D<NAME[=VALUE]> as single unquoted tokens of a Yosys script line.

    Yosys keeps quote characters inside an option value (-I"dir" names a directory called "dir" with the quotes),
    so the tokens are written bare. Package paths and defines are already limited to safe characters
    (parse_filelist); anything a Yosys command line would split or interpret is refused here."""
    plan = compilation_sources(sources)
    def token(option, value):
        if (not value or re.search(r'[\s"\\;#$`]', value) or value.startswith('<<')
                or any(ord(c) < 33 or ord(c) > 126 for c in value)):
            raise ValueError('path/define cannot be represented safely in a Yosys script: '+value)
        return option+value+' '
    return ''.join(token('-I', str(p)) for p in plan.include_dirs) + \
        ''.join(token('-D', d) for d in plan.defines)


def compilation_files(sources):
    """Cache dependencies include headers and sources.f, including unused files."""
    return compilation_sources(sources).files


def compilation_cache_key(sources):
    """Bind successful simulation caches to exact bytes, order and options."""
    import hashlib
    plan = compilation_sources(sources)
    return (tuple(map(str, plan)), tuple(map(str, plan.include_dirs)), tuple(plan.defines),
            tuple((str(p), hashlib.sha256(p.read_bytes()).hexdigest()) for p in plan.files))


def slang_options(sources):
    """read_slang passes literal tokens; quoted filenames are not portable."""
    plan = compilation_sources(sources)
    tokens = ['-I'+str(p) for p in plan.include_dirs]+['-D'+d for d in plan.defines]
    if any(re.search(r'[\s\\";$`]', t) for t in [*tokens, *map(str, plan)]):
        raise ValueError('slang paths/options must be plain tokens without script syntax')
    return ' '.join(tokens)+(' ' if tokens else '')
