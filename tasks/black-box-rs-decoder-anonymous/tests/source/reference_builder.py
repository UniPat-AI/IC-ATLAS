"""Read-only retained-native-P + expanded actual-F reference builder; never measures."""
import argparse
import json
from pathlib import Path
import tempfile

import functional_expansion as api


def ref(path):
    path = Path(path).absolute()
    return {'path': str(path), 'sha256': api.source_sha(path)}


def validate_trace_projection(source_composer, reader, full_ref, binding_ref, registry_ref,
        raw_ref, witness_ref, expected):
    """Use the unchanged 7ada trace checker; do not edit either actual F report."""
    full, raw = reader.doc(full_ref), reader.doc(raw_ref)
    api.require(reader.path(full['source_functional_component']) == reader.path(raw_ref),
        'new full F must retain its exact original functional component')
    raw_rows = raw.get('cases')
    api.require(type(raw_rows) is list and len(raw_rows) == len(expected)
        and len({row['name'] for row in raw_rows}) == len(expected),
        'complete original trace component rows required')
    # The old checker predates the now-existing samples-only full-F projection.
    # Its shadow views the raw rows it was designed to validate; original refs
    # still resolve and hash the actual immutable full/raw files first.
    shadow = dict(full, original_full_f=raw_ref,
        case_results={row['name']: row for row in raw_rows})
    full_path = reader.path(full_ref)
    class TraceReader:
        def __getattr__(self, name): return getattr(reader, name)
        def doc(self, value):
            path = reader.path(value)
            return shadow if path == full_path else reader.doc(value)
    _, registry, counted = source_composer._trace_sample_rows(TraceReader(), full_ref,
        binding_ref, registry_ref, witness_ref, expected)
    api.require(full.get('cases') == counted
        and full.get('case_results') == {row['name']: row for row in counted},
        'actual new full-F samples projection differs from source trace re-count')
    return full, raw, registry, counted


def build(job_path, output_path, binding_output_path=None):
    output = Path(output_path).absolute()
    binding_output = Path(binding_output_path).absolute() if binding_output_path else output.with_name(output.name + '.functional-binding.json')
    registered_output = output.with_name(output.name + '.registered-functional.json')
    api.require(not output.exists() and not binding_output.exists() and not registered_output.exists()
        and output != binding_output,
        'fresh expanded-reference and binding outputs required')
    job = json.loads(Path(job_path).read_text())
    api.require(job.get('format') == 'chip-native-functional-expansion-build-v1', 'explicit trusted expansion job required')
    api.require(job['source_composer']['sha256'] == api.SOURCE_COMPOSER_SHA,
        'only the frozen original native composer is admitted')
    # Load only after verifying the complete original source bytes.
    path = Path(job['source_composer']['path'])
    api.require(api.source_sha(path) == api.SOURCE_COMPOSER_SHA, 'original native composer changed')
    spec = api.importlib.util.spec_from_file_location('_original_native_expansion_source', path)
    source_composer = api.importlib.util.module_from_spec(spec)
    spec.loader.exec_module(source_composer)
    reader = source_composer.Reader()
    api.require(reader.doc(ref(job_path)) == job, 'expansion job changed during load')
    reader.path(ref(api.__file__))
    reader.path(ref(__file__))
    reader.path(job['source_composer'])
    manifest = reader.doc(job['source_composition'])
    original_metrics = reader.doc(job['source_metrics'])
    binder = reader.module(manifest['binding_validator'], '_expanded_F_actual_binder', source_composer.BINDER_SHA)
    helpers = reader.module(manifest['baseline_helpers'], '_expanded_F_original_helpers', source_composer.BASELINE_SHA)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.native-expanded-reference-') as tmp:
        recomposed = source_composer.compose(reader.path(job['source_composition']),
            Path(tmp) / 'original-native-metrics.json', reference=True)
        api.require(recomposed == original_metrics, 'strict original native re-composition changed retained P/AD evidence')
        target_refs = dict(job['target'])
        target = {key: reader.doc(target_refs[key]) for key in
            ('intake', 'binding', 'full_functional_result', 'raw_functional_component',
             'registry', 'power_config', 'power_plan')}
        api.require(reader.path(target['binding']['intake_receipt']) == reader.path(target_refs['intake']),
            'expanded F compilation binds another intake')
        rebound = binder.bind(reader.path(target_refs['intake']), reader.path(target['binding']['compiler_receipt']),
            Path(tmp) / 'expanded-functional-binding.json')
        api.require(rebound['binding_sha256'] == target_refs['binding']['sha256'],
            'expanded F actual compiler/netlist binding does not reproduce')
        target_refs['trace_sample_witness'] = job['target_trace_sample_witness']
        full, raw, _, rows = validate_trace_projection(source_composer, reader,
            target_refs['full_functional_result'], target_refs['binding'], target_refs['registry'],
            target_refs['raw_functional_component'], target_refs['trace_sample_witness'],
            job['target_expected_case_ids'])
        fields = api.binding_fields(target['binding'], target_refs['binding'])
        registered = dict(full, source_full_functional_result=target_refs['full_functional_result'],
            source_raw_functional_component=target_refs['raw_functional_component'],
            trace_sample_witness=target_refs['trace_sample_witness'],
            trace_source_composer_sha256=api.SOURCE_COMPOSER_SHA)
        registered.update({'ppa_' + key:value for key,value in fields.items() if key != 'format'})
        registered_output.parent.mkdir(parents=True, exist_ok=True)
        with registered_output.open('x') as stream:
            stream.write(json.dumps(registered, indent=2, sort_keys=True, allow_nan=False) + '\n')
        target_refs['registered_functional_result'] = ref(registered_output)
        target['registered_functional_result'] = registered
        target['trace_sample_witness'] = reader.doc(target_refs['trace_sample_witness'])
        fmanifest = dict(functional_binding=target_refs['binding'],
            full_functional_result=target_refs['full_functional_result'],
            registered_functional_result=target_refs['registered_functional_result'],
            functional_workload_evidence=target_refs['registry'],
            expected_functional_case_ids=job['target_expected_case_ids'])
        helpers._full_functional(reader, fmanifest, target['binding'], target_refs['binding'], api.core)
        runtime_document = reader.doc(job['target_runtime_parameters'])
        target['actual_runtime_parameters'] = runtime_document.get('actual_configured_runtime_parameters', runtime_document)
        target_refs['actual_runtime_parameters'] = job['target_runtime_parameters']
        for key in ('production_wrapper', 'unchanged_comparer'):
            reader.path(target['actual_runtime_parameters'][key])
        source_refs = dict(metrics=job['source_metrics'], intake=manifest['intake'], binding=manifest['functional_binding'],
            registry=manifest['functional_workload_evidence'], full_functional_result=manifest['full_functional_result'],
            registered_functional_result=manifest.get('registered_functional_result', manifest['full_functional_result']),
            power_config=manifest['power_config'], power_plan=manifest['power_plan'])
        source = {key: reader.doc(value) for key, value in source_refs.items()}
        source['refs'] = source_refs
        source['expected_case_ids'] = manifest['expected_functional_case_ids']
        target['refs'] = target_refs
        target['expected_case_ids'] = job['target_expected_case_ids']
        for side in (source, target):
            for key in ('hardware_graph', 'physical_netlist', 'functional_simulation', 'initial_state'):
                reader.path(side['binding'][key])
            source_plan = reader.doc(side['power_plan']['source_plan'])
            api.require(all(side['power_plan'].get(k) == v for k,v in source_plan.items() if k != 'power_context_id'),
                'sealed P plan changed its retained source plan')
        packet = dict(format='chip-native-functional-expansion-reference-v1', reference_only=True,
            reference_family='rs-native-trace-v1',
            implementation=ref(api.__file__), builder=ref(__file__), source_composer=job['source_composer'],
            source_composition=job['source_composition'], source=source, target=target,
            source_recomposition=recomposed,
            scope='Original native P/AD/context retained; expanded actual F on byte-identical graph/INIT; no new P/AD execution.')
        packet['reference_id'] = api.core.canonical_sha256(packet)
        api.validate_reference(packet)
        reader.unchanged()
        binding_output.parent.mkdir(parents=True, exist_ok=True)
        with binding_output.open('x') as stream:
            stream.write(json.dumps(api.binding_fields(target['binding'], target_refs['binding']),
                indent=2, sort_keys=True, allow_nan=False) + '\n')
        with output.open('x') as stream:
            stream.write(json.dumps(packet, indent=2, sort_keys=True, allow_nan=False) + '\n')
        return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--binding-output')
    args = parser.parse_args()
    try:
        result = build(args.job, args.output, args.binding_output)
    except Exception as error:
        print(json.dumps({'status': 'infrastructure_error', 'reward': None,
            'error': type(error).__name__ + ': ' + str(error)}))
        return 3
    print(json.dumps({'status': 'qualified_reference_only', 'reference_id': result['reference_id'],
        'output': ref(args.output), 'new_power_or_AD_executed': False}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
