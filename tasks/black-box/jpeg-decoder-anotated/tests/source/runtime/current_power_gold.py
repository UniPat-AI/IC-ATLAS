"""Append current gate-target checks to the same complete actual P captures."""
from pathlib import Path
import hashlib
import importlib.util
import json

HERE=Path(__file__).resolve().parent
CODEC_SHA256='bb1549dee9563fbc15fef8b2dc1cabfc9e7bb78569c37b072724fd4296c9bf2e'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def ref(path):
    return {'path':str(Path(path).resolve()),'sha256':sha(path)}


def checked(item):
    path=Path(item['path'])
    if not path.is_absolute() or path.is_symlink() or sha(path)!=item['sha256']:
        raise ValueError('actual P capture artifact changed')
    return path


def validate(cases,source,full,output):
    source,output=Path(source),Path(output)
    output.mkdir(exist_ok=False)
    manifest_path=source/'release-gold.json'
    manifest=json.loads(manifest_path.read_text())
    assert manifest['format']=='chip-final-qualified-native-gold-release-v1'
    assert full['current_gold_producer']['sha256']==sha(manifest_path)
    current={row['name']:row for row in manifest['cases']}
    codec_path=HERE/'current_gate_gold.py'
    if sha(codec_path)!=CODEC_SHA256:
        raise ValueError('canonical complete current-gold codec changed')
    spec=importlib.util.spec_from_file_location('actual_P_current_gate_target_codec',codec_path)
    codec=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(codec)
    interface=ref(HERE/'ports.json')
    rows=[]
    for case in cases:
        record_path=checked(case['case_record'])
        record=json.loads(record_path.read_text())
        name=record['functional_case_id']
        assert name==case['input_provenance']['functional_case_id']
        execution_path=checked(record['execution'])
        execution=json.loads(execution_path.read_text())
        assert execution['exit_code']==0 and execution['timed_out'] is False and execution['cleanup_errors']==[]
        assert execution['owned_process_tree_reaped'] is True
        observed=execution['output']
        checked(observed)
        fact=current[name]
        target=source/fact['gold']['path']
        assert sha(target)==fact['gold']['sha256']
        assert execution['original_complete_sample_count']==fact['samples']
        proof_path=output/(hashlib.sha256(name.encode()).hexdigest()[:16]+'.json')
        proof=codec.validate_output(functional_case_id=name,observed=observed,current_gold=ref(target),
            samples=fact['samples'],codec='jpeg_native',interface=interface,output=proof_path)
        if proof['passed'] is not True or proof['defined_bits_compared']!=fact['defined_bits']:
            raise RuntimeError('actual P capture disagrees with current gate target after complete F passed: '+name)
        rows.append({'functional_case_id':name,'case_record':ref(record_path),
            'actual_execution':ref(execution_path),'observed':observed,
            'compiled_model':execution['compiled_model'],'compile_receipt':execution['compile_receipt'],
            'current_gold_validation':ref(proof_path),'samples':fact['samples'],
            'current_defined_bits':proof['defined_bits_compared']})
    result={'format':'chip-jpeg-same-actual-P-current-gate-gold-validation-v1','passed':True,
        'current_gold_producer':ref(manifest_path),'cases':rows,'total':len(rows),
        'codec':ref(codec_path),'scope':'Same complete actual P captures used by the unchanged numerical core. Every final qualified gold bit is checked; generation proof remains in the private author seal. No additional simulation.'}
    path=output/'result.json'
    path.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    return ref(path)
