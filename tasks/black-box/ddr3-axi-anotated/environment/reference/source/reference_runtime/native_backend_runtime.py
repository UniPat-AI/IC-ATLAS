"""Private installer-selected engine behind the one public pin/time service."""
import hashlib
import json
from pathlib import Path
from native_pin_protocol import dispatch_native


def EventSimulation(sources, initial_pins=None):
    runtime = Path(__file__).resolve().parent
    config = json.loads((runtime/'native_backend-runtime.json').read_text())
    reference = Path(config['reference_directory'])
    expected_sources = [(reference/name).resolve() for name in config['ordered_sources']]
    supplied = [Path(s['path'] if isinstance(s, dict) else s).resolve() for s in sources]
    if supplied != expected_sources:
        raise ValueError('live sources differ from pinned native compiler manifest')
    for name, expected in config['original_files'].items():
        path = reference/name
        if (path.is_symlink() or not path.resolve().is_relative_to(reference.resolve())
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected):
            raise ValueError('pinned original native source changed')
    for relative, expected in config['runtime_files'].items():
        if hashlib.sha256((runtime/relative).read_bytes()).hexdigest() != expected:
            raise ValueError('qualified native runtime changed')
    for path, expected in config['tool_files'].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise ValueError('qualified native toolchain changed')
    if config['backend'] == 'ghdl-vpi':
        from ghdl_native_sim import EventSimulation as Engine
    elif config['backend'] in ('icarus', 'preserved'):
        from native_sim import EventSimulation as Engine
    else:
        raise ValueError('unsupported private native backend')
    if config['backend'] == 'icarus':
        if config['include_dirs'] or config['defines']!=['TETRAMAX']:
            raise ValueError('official model requires the fixed functional compiler profile')
        profile=json.loads((runtime/'simulation.json').read_text())
        if (profile['defines']!=['TETRAMAX']or profile['undefined_macros']!=['NTC','RECREM']or profile['specify_enabled']is not False or profile['sdf_annotation']is not False):
            raise ValueError('official functional compiler profile changed')
        sources = expected_sources
    simulation = Engine(sources, initial_pins=initial_pins)
    simulation.MAX_TIME_FS = config['max_time_fs']
    return simulation
