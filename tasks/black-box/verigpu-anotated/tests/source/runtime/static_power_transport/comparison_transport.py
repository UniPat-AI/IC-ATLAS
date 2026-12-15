"""Derive comparison metadata by rerunning the unchanged raw-event checker.

No HDL, runtime process, numerical measurement, or scoring implementation is
defined here. The original receipt remains unchanged; callers retain this
derived evidence separately.
"""
INPUT_SHA = 'f78d2704141cb8109d5a44be639531312e05ca6b1c18535e2bb97bfae97fcc31'
COMPARATOR_SHA = '67a94a9f1c2a5a4c3cc6e693259be4afc22e4b175cdff798d8b294dc5e1c1f78'


def require(value, message):
    if not value:
        raise ValueError(message)


def derive(reader, *, case_ref, binding_ref, comparison_ref, registry,
           registry_case, registered_case, input_checker):
    """Return transport + evidence after complete actual input/output checking."""
    case = reader.doc(case_ref)
    execution = reader.doc(case['execution'])
    provenance = case['input_provenance']
    require(provenance.get('format') == 'chip-static-firstD-raw-event-provenance-v1',
            'exact static raw-event provenance required')
    require(reader.path({'path': input_checker.__file__, 'sha256': INPUT_SHA}),
            'original complete event checker changed')
    require(provenance['comparator']['sha256'] == COMPARATOR_SHA
            == registry['oracle_comparator_sha256'],
            'independent raw-event comparator changed')
    for item in provenance.values():
        if isinstance(item, dict) and 'path' in item and 'sha256' in item:
            reader.path(item)
    comparison = reader.doc(comparison_ref)
    fid = case['functional_case_id']
    require(registry_case['functional_case_id'] == fid
            and registered_case['name'] == fid, 'comparison case identities differ')
    proof = input_checker.verify_event_input(case['execution'], binding_ref, provenance)
    require(proof.get('format') == 'chip-direct-original-event-input-binding-v1'
            and proof.get('qualified') is True
            and proof.get('functional_only') is False
            and proof.get('same_tick_order_checked') is True
            and proof.get('functional_case_id') == fid,
            'complete original raw-event input/output verification failed')
    verdict = proof['original_case_verdict']
    require(verdict.get('pass') is True and verdict.get('name') == fid,
            'original complete comparator did not pass')
    for key, value in verdict.items():
        require(comparison.get(key) == value,
                'stored actual comparison differs from rechecked original: '+key)
    require(comparison.get('passed') is True
            and comparison['execution'] == case['execution']
            and comparison['vcd'] == execution['vcd'],
            'comparison was not captured with this actual model execution')
    for key in ('execution', 'vcd', 'original_format_samples', 'provenance'):
        reader.path(comparison[key])
    reader.path(execution['output'])
    require(verdict['samples'] == proof['samples'] == registry_case['samples']
            == execution['original_complete_sample_count']
            and verdict['compared_output_bits'] == proof['oracle_defined_bits']
            == registry_case['oracle_defined_bits'], 'complete comparison counts differ')
    require(verdict['expected_samples_sha256'] == verdict['reference_sha256']
            == provenance['gold']['sha256'] == registry_case['oracle_gold_sha256'],
            'trusted qualified reference bytes differ')
    require(verdict['actual_samples_sha256'] == comparison['original_format_samples']['sha256'],
            'complete actual observation bytes differ')
    require(registered_case.get('samples') == verdict['samples']
            and registered_case.get('passed') is True
            and registered_case.get('compared_output_bits') == verdict['compared_output_bits']
            and registered_case.get('reference_sha256') == verdict['reference_sha256'],
            'registered original full-F case differs from actual complete comparison')
    transport = {'cycle_exact': proof['same_tick_order_checked'],
                 'original_function_executed_unmodified': proof['qualified'],
                 'comparator_sha256': provenance['comparator']['sha256'],
                 'samples': verdict['samples'],
                 'oracle_defined_bits': verdict['compared_output_bits'],
                 'defined_bits_compared': proof['oracle_defined_bits']}
    evidence = {'format': 'chip-static-raw-comparison-transport-proof-v1',
                'functional_case_id': fid, 'case_record': case_ref,
                'original_comparison': comparison_ref,
                'original_binding': binding_ref,
                'original_comparator': provenance['comparator'],
                'original_checker_sha256': INPUT_SHA,
                'rechecked_original_verdict': verdict,
                'complete_original_event_proof': proof,
                'derived_transport': transport,
                'original_missing_transport_fields': sorted(set(transport)-set(registered_case)),
                'derivation': 'Pinned native-model checker reconstructs the complete static-event input and reruns the unchanged comparator on stored actual output; exact verdict, reference-defined bits and rendered bytes equal the retained capture comparison.',
                'original_receipts_modified': False}
    return transport, evidence
