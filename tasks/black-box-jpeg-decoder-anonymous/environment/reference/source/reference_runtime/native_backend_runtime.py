"""Private installer-selected engine behind the one public pin/time service."""
import hashlib
import json
from pathlib import Path
from native_pin_protocol import dispatch_native


def file_sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def EventSimulation(sources, initial_pins=None, on_construct=None):
    from pin_alias import AliasSimulation
    initial_pins = AliasSimulation.validate_initial(initial_pins)
    runtime = Path(__file__).resolve().parent
    config = json.loads((runtime/'native_backend-runtime.json').read_text())
    reference = Path(config['reference_directory'])
    expected_sources = [(reference/name).resolve() for name in config['ordered_sources']]
    supplied = [Path(s['path'] if isinstance(s, dict) else s).resolve() for s in sources]
    if supplied != expected_sources:
        raise RuntimeError('live sources differ from pinned native compiler manifest')
    for name, expected in config['original_files'].items():
        path = reference/name
        if (path.is_symlink() or not path.resolve().is_relative_to(reference.resolve())
                or file_sha(path) != expected):
            raise RuntimeError('pinned original native source changed')
    for relative, expected in config['runtime_files'].items():
        if file_sha(runtime/relative) != expected:
            raise RuntimeError('qualified native runtime changed')
    for path, expected in config['tool_files'].items():
        if file_sha(path) != expected:
            raise RuntimeError('qualified native toolchain changed')
    if config['backend'] == 'ghdl-vpi':
        from ghdl_native_sim import EventSimulation as Engine
    elif config['backend'] in ('icarus', 'preserved'):
        from native_sim import EventSimulation as Engine
    else:
        raise RuntimeError('unsupported private native backend')
    # This exact preserved engine uses the shared Icarus bundle compiler.
    # Its sources have already passed all manifest, source, runtime and tool
    # hash checks above; preserve that internal plan instead of staging it as
    # an agent implementation directory a second time.
    if config['backend'] in ('icarus', 'preserved'):
        from bundle_compile import CompilationSources
        sources = CompilationSources(expected_sources,
                                     [reference/name for name in config['include_dirs']],
                                     config['defines'], [reference/name for name in config['original_files']])
    def registered(engine):
        if on_construct is not None:
            on_construct(AliasSimulation(engine))
    simulation = Engine(sources, initial_pins=initial_pins, on_construct=registered)
    simulation.MAX_TIME_FS = config['max_time_fs']
    return AliasSimulation(simulation)
