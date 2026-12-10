"""Current actual-gate gold replay; hardware compilation uses the qualified provider."""
from pathlib import Path
import gzip
import hashlib
import importlib.util
import json
import os
import re

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('_qualified_native_functional_provider', HERE/'native_functional.py')
qualified = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qualified)
sha, artifact, save = qualified.sha, qualified.artifact, qualified.save
comparison = qualified.comparison

def replay_case(case, source_gold, model, compilation, work, manager, timeout=7200, uid=1000):
    source_gold, work = Path(source_gold), Path(work)
    work.mkdir()
    os.chown(work, uid, uid)
    ports = json.loads((HERE/'ports.json').read_text())
    outputs = ports['output_order']
    responses = ports['response_order']
    widths = {p: ports['interface']['outputs'][p] for p in outputs}
    origin = source_gold/'cases'/hashlib.sha256(case['name'].encode()).hexdigest()[:16]
    stimulus = origin/'external.cycles'
    assert sha(stimulus) == case['input']['sha256']
    producer = json.loads((source_gold/'release-gold.json').read_text())
    assert producer['format'] == 'chip-final-qualified-native-gold-release-v1'
    current = next(row for row in producer['cases'] if row['name'] == case['name'])
    gold = source_gold/current['gold']['path']
    assert sha(gold) == current['gold']['sha256']
    assert current['input']['sha256'] == case['input']['sha256']
    argv = ['/opt/ppa-cad/bin/vvp', '-n', str(model), '+INPUT='+str(stimulus)]
    actual = manager.run_process(argv, work, timeout, uid=uid, stem='native')
    assert actual['exit_code'] == 0 and actual['timed_out'] is False and actual['cleanup_errors'] == []
    count = 0
    defined = 0
    first = None
    input_difference = None
    driven = None
    with (work/'native.stdout').open() as observed, gzip.open(gold, 'rt') as reference, stimulus.open() as inputs:
        for line in observed:
            if not line.startswith('J '):
                assert not line.strip() or re.fullmatch(r'[^\s:]+:[0-9]+: \$finish called at [0-9]+ \([0-9]+[munpf]?s\)\s*', line), 'unexpected trusted TB stdout'
                continue
            fields = line.split()
            cycle, phase = int(fields[1]), fields[2]
            assert cycle == count//2 and phase == ('L' if count%2 == 0 else 'H')
            assert len(fields) == 3+len(responses)+len(outputs)
            if phase == 'L':
                driven = inputs.readline().split()
                assert len(driven) == 1+len(responses)
            wanted = driven[1:1+len(responses)]
            if fields[3:3+len(responses)] != wanted and input_difference is None:
                input_difference = {'cycle':cycle, 'phase':phase}
            expected = reference.readline().split()
            assert len(expected) == 2+len(outputs) and expected[:2] == [str(cycle), phase]
            values = dict(zip(outputs, fields[3+len(responses):]))
            targets = dict(zip(outputs, expected[2:]))
            difference = comparison.compare_sample(values, targets, widths)
            defined += comparison.defined_bits(targets, widths)
            if difference is not None and first is None:
                first = dict(difference, cycle=cycle, phase=phase)
            count += 1
        assert not reference.read(1) and not inputs.read(1)
    assert count == case['cycles']*2
    result = {'name':case['name'], 'passed':first is None and input_difference is None,
              'cycles':case['cycles'], 'samples':count, 'defined_bits':defined,
              'first_difference':first, 'first_input_difference':input_difference,
              'comparator':artifact(HERE/'external_compare.py'),
              'original_testbench':artifact(HERE/'original_tb.sv'),
              'input':artifact(stimulus),
              'reference':artifact(gold), 'current_reference':artifact(gold),
              'current_gold_producer':artifact(source_gold/'release-gold.json'),
              'actual_stdout':artifact(work/'native.stdout'),
              'compiled_model':artifact(model), 'compile_receipt':artifact(compilation),
              'actual_execution':actual}
    save(work/'case-result.json', result)
    return result
