"""Private P-only real-pin warm-workload admission.

F scoring keeps the exact original163 registry. This reader constructs a
separate P validation portfolio containing those parents and five actual
startup children, so the unchanged numerical validator can retain its strict
parent/input/gold relationship. It never computes a functional score.

The frozen author manifest is created only after full actual official F runs,
raw-to-known0 gold derivation, readback/transaction and saved-Q checks. The
runtime checks final dependencies and every row/sample/known-bit fact; raw
authoring evidence remains external, as required by package policy v53.
"""
from copy import deepcopy
import gzip
import hashlib


FORMAT='vortex-real-pin-P-warm-targets-v1'
PARENTS=[
    'integrated-integer-4-threads-seed-3',
    'integrated-floating-4-threads-seed-3',
    'integrated-global-memory-4-threads-seed-3',
    'integrated-local-memory-4-threads-seed-3',
    'integrated-simt-control-4-threads-seed-3',
]
PREFIX_ROWS=18685
PREFIX_PROGRAM='598b9675ff06e4c7f7f8c111d787020b3e29f0624b653f6052177e0d61435ba5'
DRIVER='b79054f14cd53bec265be9c48b4dff22f3a8e2ace6e35eb113d35b5c39933159'
MODEL='7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
FMODEL='a44fa1f7d31c418c92191cbeb20ebacdb73a3997f9951037eee48350e7f9e654'
FCOMPILE='b0a4d9c98d6a4aac8f8cbe3bf00492bb6bd3daaa0a41dd72a4d168ad7a6e4d01'
FUNCTIONAL='df719a5dcd353271c8ff148182b72cc88c3fc90cb85d5c1a49c668501dea6714'
GRAPH='802abbb8782810f04007b72a3765ffff7c1d7a2566655bf3b50215b6a1c42496'
ENGINE='61714e486c8c40b812c00ccff65d1625be6734fe0edd3799c66d47fe2ae9b90f'
SPEC='ff747a72fda4c6c98bc77e4b8b0d78afe7745de74e1fdf682cdb18e03b5552bf'
ARRAY_INPUTS={'sram0_rdata','sram1_rdata','sram2_rdata','sram3_rdata','sram4_rdata','sram5_rdata','sram6_rdata','sram7_rdata','sram8_rdata','sram9_rdata','sram10_rdata','sram11_rdata','sram12_rdata','sram13_rdata','sram14_rdata','sram15_rdata','sram16_rdata','sram17_rdata','sram18_rdata','sram19_rdata'}
INPUTS=[('clk', 1), ('rst', 1), ('input0', 1), ('input1', 1024), ('input2', 2), ('input3', 106), ('input4', 2), ('input5', 1), ('input6', 32), ('input7', 12), ('input8', 1), ('sram0_rdata', 32), ('sram1_rdata', 32), ('sram2_rdata', 32), ('sram3_rdata', 32), ('sram4_rdata', 32), ('sram5_rdata', 32), ('sram6_rdata', 32), ('sram7_rdata', 32), ('sram8_rdata', 32), ('sram9_rdata', 32), ('sram10_rdata', 32), ('sram11_rdata', 32), ('sram12_rdata', 32), ('sram13_rdata', 32), ('sram14_rdata', 32), ('sram15_rdata', 32), ('sram16_rdata', 32), ('sram17_rdata', 32), ('sram18_rdata', 32), ('sram19_rdata', 32)]


def need(value,reason):
    if not value:raise ValueError(reason)


def _integer(value,label,minimum=0):
    need(type(value)is int and value>=minimum,'invalid '+label)
    return value


def _rows(path,width,expected,binary=False):
    opening=gzip.open if path.suffix=='.gz' else open
    count=known=0;digest=hashlib.sha256()
    with opening(path,'rb')as f:
        for line in f:
            need(len(line)==width+1 and line[-1:]==b'\n' and
                 set(line[:-1])<=set(b'01' if binary else b'01xz'),'invalid complete warm row')
            count+=1;known+=width-line[:-1].count(b'x');digest.update(line)
    need(count==expected,'warm exact EOF/sample count differs')
    return digest.hexdigest(),known


def _body_relation(warm_input,parent_input,prefix_rows,parent_samples,prefix_sha):
    main=[];offset=0
    for name,width in INPUTS:
        if name not in ARRAY_INPUTS:main.append((offset,width))
        offset+=width
    need(offset==1823,'fixed packed input layout differs')
    digest=hashlib.sha256()
    with warm_input.open('rb')as full,parent_input.open('rb')as parent:
        for _ in range(prefix_rows):
            line=full.readline()
            need(len(line)==1824 and line[-1:]==b'\n' and set(line[:-1])<=set(b'01xz'),
                 'complete four-state real-pin prefix required')
            digest.update(line)
        need(digest.hexdigest()==prefix_sha,'warm prefix differs between fixed workloads')
        for _ in range(parent_samples):
            a,b=full.readline(),parent.readline()
            need(len(a)==len(b)==1824 and a[-1:]==b[-1:]==b'\n','warm parent row count/width differs')
            need(set(a[:-1])<=set(b'01xz') and set(b[:-1])<=set(b'01xz'),'warm complete four-state input required')
            need(all(set(a[s:s+w])<=set(b'01') and set(b[s:s+w])<=set(b'01')for s,w in main),
                 'functional inputs remain literally binary; only the replayed SRAM read data may be unknown')
            need(all(a[s:s+w]==b[s:s+w]for s,w in main),
                 'warm body changed a main input, including original DRAM data or clock/reset')
        need(not full.read(1) and not parent.read(1),'extra warm/parent rows after exact EOF')


def admit(reader,manifest_ref,cold_registry_ref,cold_check):
    """Read final warm targets and return a distinct P-only validation portfolio.

    Caller must first run the original163 full-F and current-gold admission.
    Its cold objects are compared and retained intact, never edited in place.
    """
    manifest=reader.doc(manifest_ref);cold=reader.doc(cold_registry_ref)
    need(manifest.get('format')==FORMAT,'explicit real-pin warm manifest required')
    need(manifest.get('original_F_registry')==cold_registry_ref and
         manifest.get('F_scoring_case_count')==163 and
         manifest.get('changes_F_scoring_inputs_gold_or_denominator')is False,
         'P warm targets must preserve the original163 F scoring identity')
    ids=cold.get('expected_case_ids')
    need(type(ids)is list and len(ids)==len(set(ids))==cold.get('case_count')==163,
         'exact original163 F denominator required')
    need(cold_check.get('passed')is True and cold_check.get('case_ids')==ids and
         cold_check.get('all_complete_gate_payloads_checked')is True,
         'actual original163 final-gold guard required')
    need(cold.get('oracle_origin')=='verified_oracle_netlist' and
         cold.get('oracle_netlist_sha256')==FUNCTIONAL and
         cold_check['producer_binding']['functional_netlist_sha256']==FUNCTIONAL,
         'same actual noinit official producer required')
    producer=manifest.get('actual_producer')
    need(type(producer)is dict and producer.get('functional_netlist_sha256')==FUNCTIONAL and
         producer.get('hardware_graph_sha256')==GRAPH and producer.get('functional_model_sha256')==FMODEL and
         producer.get('functional_compile_receipt_sha256')==FCOMPILE and
         producer.get('driver_sha256')==DRIVER and producer.get('official_model_sha256')==MODEL and
         producer.get('physical_state_initialization')=='official_unknown_until_real_pin_transactions' and
         producer.get('actual_uid')==1002 and producer.get('complete_actual_cases')==5,
         'all five actual ordinary unknown-state official F producers required')
    need(type(producer.get('actual_uid'))is int and type(producer.get('complete_actual_cases'))is int,
         'producer counts and UID must be actual integers')
    need(manifest.get('prefix_rows')==PREFIX_ROWS and
         manifest.get('prefix_program_sha256')==PREFIX_PROGRAM and
         manifest.get('row_step_ns')==25 and manifest.get('initial_settle_ns')==1 and
         manifest.get('time_translation_ns')==25*PREFIX_ROWS and
         manifest.get('external_arrays_persist_across_original_body_reset')is True and
         manifest.get('recomputed_body_inputs')==['sram0_rdata', 'sram1_rdata', 'sram2_rdata', 'sram3_rdata', 'sram4_rdata', 'sram5_rdata', 'sram6_rdata', 'sram7_rdata', 'sram8_rdata', 'sram9_rdata', 'sram10_rdata', 'sram11_rdata', 'sram12_rdata', 'sram13_rdata', 'sram14_rdata', 'sram15_rdata', 'sram16_rdata', 'sram17_rdata', 'sram18_rdata', 'sram19_rdata'],
         'fixed actual real-pin prefix/clock/array policy required')
    need(manifest.get('qualifier_engine_sha256')==ENGINE and manifest.get('qualifier_spec_sha256')==SPEC and
         manifest.get('condition_source')=='same_immutable_raw_oracle_output' and
         manifest.get('candidate_values_select_mask')is False,
         'unchanged strict known0 qualification required')
    rows=manifest.get('cases')
    need(type(rows)is list and [x.get('parent_functional_case_id')for x in rows]==PARENTS,
         'five fixed representative warm classes in their frozen order required')
    old={r['functional_case_id']:r for r in cold['cases']}
    children=[];checks=[];facts={}
    for item in rows:
        parent_id=item['parent_functional_case_id'];parent=old[parent_id]
        child='power-real-warm-'+parent_id
        need(item.get('id')==child and child not in ids,'unique explicit warm child identity required')
        need(item.get('parent_samples')==parent['samples'] and
             item.get('samples')==PREFIX_ROWS+parent['samples'] and
             item.get('old_known_body_defined_bits')==parent['oracle_defined_bits'] and
             item.get('old_known_body_difference_count')==0 and item.get('old_known_body_all_rows_compared')is True,
             'actual full original known-body equivalence required')
        witness=item.get('actual_prefix_witness')
        need(type(witness)is dict and witness.get('passed')is True and
             witness.get('actual_enabled_literal_words')==360 and witness.get('actual_hart_ids')==list(range(4)) and
             witness.get('literal_words_per_hart')==[90]*4 and
             witness.get('peak_distinct_live_pressure_reads_per_bank')==[8,8] and
             witness.get('distinct_pressure_read_blocks_per_bank')==[16,16] and
             witness.get('matched_reads')==witness.get('accepted_reads')==306 and
             witness.get('final_live_reads')==0 and witness.get('final_backpressured_requests')==0 and
             witness.get('real_clocked_reset_edges')==40 and
             witness.get('coalescer_scalar_read_upper_bound')==8 and
             witness.get('physical_MSHR_entries_per_bank')==16 and
             witness.get('whole16physicalMSHRslot_write_coverage_claimed')is False and
             witness.get('Icache_independent_read_path_excluded_from_scalar_bound')is True,
             'real writes/readbacks/data-coalescer8 scalar per-bank peak and final drain required')
        q=item.get('actual_F_Q_audit')
        need(type(q)is dict and q.get('complete')is True and q.get('DFF_Q_declarations')==118973 and
             type(q.get('known_at_end'))is int and type(q.get('unknown_at_end'))is int and
             q['known_at_end']+q['unknown_at_end']==118973 and
             q.get('unknown_values_preserved')is True,
             'actual complete F Q inventory with remaining X preserved required')
        _integer(q['known_at_end'],'known F Q count')
        _integer(q['unknown_at_end'],'unknown F Q count')
        need(item.get('cold_first_two_input_controlled_known_bits')==[1,1],
             'one actual valid/tag-controlled state-independent cold bit retained per sample')
        need(item.get('cold_known_proof_sha256')=='23bab64fabb63ed5ee37e86ea210a8cf07490cd29cf32784011c6dcff57ab876',
             'exact currentgraph all163 input-row-bound cold constant/control proof required')
        need(item.get('cold_first_two_literal_known_bits')==[1,1],
             'all scored cold setup known bits must retain their actual literal proof')
        stimulus=reader.path(item['stimulus']);gold=reader.path(item['gold'])
        parent_stimulus=reader.path(item['parent_stimulus'],parent['raw_stimulus_sha256'])
        need(item['stimulus']['sha256']==item['canonical_stimulus_sha256'],
             'whole warm canonical source input differs')
        _body_relation(stimulus,parent_stimulus,PREFIX_ROWS,parent['samples'],manifest['prefix_canonical_sha256'])
        plain,known=_rows(gold,2182,item['samples'])
        need(plain==item.get('gold_plain_sha256') and known==item.get('oracle_defined_bits') and known>0,
             'actual final warm target/sample/known-bit identity differs')
        start=10001 if parent_id!=PARENTS[-1] else 20001
        end=30001 if parent_id!=PARENTS[-1] else 40001
        need(item.get('window_start_ns')==start+25*PREFIX_ROWS and
             item.get('window_end_ns')==end+25*PREFIX_ROWS and
             item.get('window_duration_ns')==20000,
             'warm case changed the original active-window interval or weighting')
        fact=dict(functional_case_id=child,configuration_id='default',case_kind='startup_prefixed',
            canonical_stimulus_sha256=item['stimulus']['sha256'],raw_stimulus_sha256=item['stimulus']['sha256'],
            oracle_gold_sha256=item['gold']['sha256'],oracle_defined_bits=known,samples=item['samples'],
            startup_prefix=dict(parent_functional_case_id=parent_id,prefix_canonical_sha256=manifest['prefix_canonical_sha256'],
                                prefix_event_count=PREFIX_ROWS),
            use='P-only validation; excluded from the163-case F score denominator')
        children.append(fact);facts[child]=item
        checks.append(dict(case_id=child,gold=item['gold'],samples=item['samples'],defined_bits=known,
            canonical_stimulus_sha256=item['stimulus']['sha256']))
    combined_ids=ids+[x['functional_case_id']for x in children]
    portfolio={key:deepcopy(cold[key])for key in ['format','oracle_origin','oracle_netlist_sha256',
        'canonical_stimulus_policy_sha256','oracle_comparator_sha256','expected_configuration_ids','retired_case_ids']}
    portfolio.update(expected_case_ids=combined_ids,case_count=168,cases=deepcopy(cold['cases'])+children,
        purpose='P-only validity portfolio: original163 parents plus5 actual complete real-pin warm children',
        F_scoring_registry=cold_registry_ref,F_scoring_case_count=163,warm_target_manifest=manifest_ref)
    combined_check=dict(format='chip-authoritative-gate-gold-check-v1',passed=True,case_ids=combined_ids,
        all_complete_gate_payloads_checked=True,producer_binding=deepcopy(cold_check['producer_binding']),
        producer_manifest=manifest_ref,cases=deepcopy(cold_check['cases'])+checks,
        purpose='P-only portfolio admission; F scoring remains the independent original163')
    return dict(portfolio=portfolio,current_gold_check=combined_check,expected_power_validation_ids=combined_ids,
                warm_facts=facts,original_F_ids=ids,manifest=manifest)
