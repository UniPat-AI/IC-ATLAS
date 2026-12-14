"""Private candidate P stage; shared modules own admission and all arithmetic."""
from pathlib import Path
import argparse
import copy
import hashlib
import importlib.util
import json
import signal
import traceback

HERE = Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path)}


def checked(item):
    path = Path(item['path']).resolve(strict=True)
    if sha(path) != item['sha256']:
        raise ValueError('changed private PPA component: '+str(path))
    return path


def load(item, name):
    spec = importlib.util.spec_from_file_location(name, checked(item))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')


def measure_complete_submission(intake_path, binding_path, full_f_path, manager, root,
                                *, config_path=None, output_path=None):
    root = Path(root)
    config_path = Path(config_path or HERE/'native-cost-config.json')
    configuration = json.loads(config_path.read_text())
    if configuration.get('format') != 'chip-jpeg-native-cost-v1':
        raise ValueError('complete native P stage configuration required')
    inputs = copy.deepcopy(configuration['production_inputs'])
    official = load(configuration['production'], 'candidate_native_production')
    full = json.loads(Path(full_f_path).read_text())
    if official.functional_fraction(full, inputs['expected_functional_case_ids']) != 1:
        raise ValueError('candidate P stage requires every complete functional case')
    capture = load(configuration['capture'], 'candidate_native_capture')
    power_config = checked(inputs['power_config'])
    source_plan = checked(configuration['source_power_plan'])
    cases = capture.capture(power_config, intake_path, binding_path, full_f_path,
                            source_plan, root/'native-capture', manager)
    current_validator = load({'path':str(HERE/'current_power_gold.py'),
                              'sha256':'9846a33b083f8354ce83e904a634ece74a12984ff1f9642b316e1c6e19fb5724'},
                             'same_actual_P_current_gate_gold')
    current_proof = current_validator.validate(cases,Path('/opt/grader/boundary'),full,
                                                root/'current-power-gold-validation')
    inputs.update(format='chip-native-tb-netlist-production-ppa-job-v1',
        intake=ref(intake_path), functional_binding=ref(binding_path),
        full_functional_result=ref(full_f_path), power_cases=cases,
        power_plan=configuration['power_plan'])
    job_path = root/'native-production-job.json'
    save(job_path, inputs)
    output = Path(output_path or root/'ppa/candidate.json')
    result = official.run(job_path, root/'native-measurement', output,
                          baseline=False, run_manager=manager)
    save(root/'native-stage.json', {'format': 'chip-native-tb-cached-stage-v1',
        'status': 'measured', 'job': ref(job_path),
        'completion': ref(root/'native-measurement/completion.json'),
        'current_power_gold_validation': current_proof})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/logs/verifier'))
    parser.add_argument('--config', type=Path, default=HERE/'native-cost-config.json')
    parser.add_argument('--output', type=Path, default=Path('/logs/verifier/ppa/candidate.json'))
    args = parser.parse_args()
    configuration = json.loads(args.config.read_text())
    runtime = load(configuration['bounded_runtime'], 'candidate_P_runtime')
    manager = runtime.RunManager()

    def interrupted(number, frame):
        manager.cancel_owned(wait=False)
        raise InterruptedError('candidate P stage interrupted '+str(number))

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        measure_complete_submission(args.root/'intake.json', args.root/'hardware-sim-binding.json',
            args.root/'full-functional-result.json', manager, args.root,
            config_path=args.config, output_path=args.output)
    except BaseException as error:
        save(args.root/'native-cost-error.json', {'status': 'infrastructure_error', 'reward': None,
            'error': type(error).__name__+': '+str(error), 'traceback': traceback.format_exc()})
        return 3
    finally:
        cleanup = manager.cancel_owned(wait=True)
        save(args.root/'native-cost-lifecycle.json', {'same_P_stage_manager': True, 'cleanup': cleanup})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
