"""Private native-TB functional adapter; actual tools use one shared manager."""
from pathlib import Path
import gzip, hashlib, importlib.util, json, os, re, shutil

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('external_fullwidth_comparison', HERE/'external_compare.py')
comparison = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparison)

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def artifact(path):
    return {'path': str(Path(path).absolute()), 'sha256': sha(path)}

def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')

def compile_model(intake_path, config_path, work, manager, uid=1000):
    work = Path(work)
    work.mkdir()
    os.chown(work, uid, uid)
    intake = json.loads(Path(intake_path).read_text())
    cfg = json.loads(Path(config_path).read_text())
    assert intake['status'] == 'accepted' and intake['mapping_executed'] is False
    accepted = intake['artifacts']['functional.v']
    assert sha(accepted['path']) == accepted['sha256']
    functional = work/'functional.v'
    shutil.copyfile(accepted['path'], functional)
    functional.chmod(0o444)
    inputs = [functional, Path(cfg['functional_model']['path']), HERE/'original_tb.sv']
    before = [sha(p) for p in inputs]
    compiler = Path('/opt/ppa-cad/bin/iverilog')
    runtime = Path('/opt/ppa-cad/bin/vvp')
    model = work/'model.vvp'
    flags = cfg['functional_iverilog_flags']
    assert flags == ['-g2012', '-gno-specify', '-DTETRAMAX']
    argv = [str(compiler), *flags, '-s', 'jpeg_ext_tb', '-o', str(model), *map(str, inputs)]
    actual = manager.run_process(argv, work, 600, uid=uid, stem='compile')
    assert actual['exit_code'] == 0 and not actual['timed_out'] and actual['cleanup_errors'] == []
    after = [sha(p) for p in inputs]
    assert before == after and sha(functional) == accepted['sha256']
    receipt = dict(actual, format='chip-direct-netlist-functional-compile-v1',
        inputs_unchanged=True,
        inputs=[{'path':str(p), 'argv_path':str(p), 'sha256_before':a, 'sha256_after':b}
                for p,a,b in zip(inputs,before,after)],
        tools=[artifact(compiler), artifact(runtime)],
        runtime_dependencies=[x for x in cfg['pinned_files']
                              if x['path'].startswith('/opt/ppa-cad/')],
        model=dict(artifact(model), argv_path=str(model)))
    save(work/'compile-receipt.json', receipt)
    return model, work/'compile-receipt.json'

