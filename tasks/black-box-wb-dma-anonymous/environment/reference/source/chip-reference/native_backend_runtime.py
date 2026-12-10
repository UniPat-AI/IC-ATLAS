"""Private fixed-cell model binding behind the public pin/time service."""
import hashlib,json
from pathlib import Path
from native_pin_protocol import dispatch_native
from port_boundary import PortBoundary, native_inputs
HERE=Path(__file__).resolve().parent

def verify_binding():
    config=json.loads((HERE/'native_backend-runtime.json').read_text())
    root=Path(config['reference_directory'])
    checks={str(root/name):value for name,value in config['original_files'].items()}
    checks.update(config['tool_files'])
    checks.update({str(HERE/name):value for name,value in config['runtime_files'].items()})
    for key in ('batch_model','batch_plugin'):
        checks[config[key]['path']]=config[key]['sha256']
    for path,expected in checks.items():
        with Path(path).open('rb')as stream:
            actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=expected:raise RuntimeError('private reference dependency changed')
    return config

def EventSimulation(sources,initial_pins=None,cancelled=None,on_process=None):
    config=verify_binding()
    root=Path(config['reference_directory'])
    expected=[root/name for name in config['ordered_sources']]
    if [Path(p).resolve()for p in sources]!=[p.resolve()for p in expected]:
        raise ValueError('private reference source binding changed')
    from native_sim import EventSimulation as Engine
    from bundle_compile import CompilationSources
    # Carry the already-verified manifest options into the event compiler.
    checked_sources = CompilationSources(
        expected, [root / name for name in config['include_dirs']],
        list(config['defines']), [root / name for name in config['original_files']])
    simulation=Engine(checked_sources,initial_pins=native_inputs(initial_pins),cancelled=cancelled,on_process=on_process)
    simulation.MAX_TIME_FS=config['max_time_fs']
    return PortBoundary(simulation)
