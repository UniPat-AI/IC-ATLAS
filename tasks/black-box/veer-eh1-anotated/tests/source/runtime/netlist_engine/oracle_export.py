"""Migrate an actual completed fixed-cell JSON graph to a declared-INIT netlist.

No RTL synthesis/remapping or new physical initialization is introduced. Only
explicit known mapped Q/QN attributes are transported; other state stays X.
"""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('fixedlib_intake', HERE/'netlist_intake.py')
core = importlib.util.module_from_spec(spec); spec.loader.exec_module(core)


def export_mapped_oracle(config_path, mapped_json, work, result_path):
    if json.loads(Path(config_path).read_text()).get('hierarchy_policy')=='preserve_dag':
        return core.load(HERE/'dag_intake.py','fixedlib_oracle_dag').export_mapped_oracle(config_path,mapped_json,work,result_path)
    work = Path(work); result_path = Path(result_path)
    result = {'format':'chip-mapped-oracle-netlist-export-v1','status':'infrastructure_error','mapping_executed':False}
    try:
        config = json.loads(Path(config_path).read_text()); timing = core.trusted(config)
        contract = json.loads(Path(config['model_contract']['path']).read_text())
        config['init_cells'] = contract['INIT_Q_supported_cell_types']
        original = json.loads(Path(mapped_json).read_text()); source_sha = core.sha(mapped_json)
        top = config.get('top','dut'); module = copy.deepcopy(original['modules'][top])
        metadata = core.external_metadata(config, timing.liberty_metadata(Path(config['liberty']['path']).read_text()))
        supported = set(contract['supported_cell_types']); known = {}
        for name, net in module.get('netnames',{}).items():
            value = net.get('attributes',{}).get('init')
            if value is not None:
                if not isinstance(value,str) or any(ch in '01' for ch in value): raise RuntimeError('known mapped initialization is not accepted; real pin reset required')
                if not isinstance(value,str) or len(value)!=len(net['bits']):raise RuntimeError('malformed original mapped init')
                for bit,ch in zip(net['bits'],value[::-1]):
                    if ch not in '01':continue
                    if bit in known and known[bit]!=ch:raise RuntimeError('original mapped init aliases conflict')
                    known[bit]=ch
            net['attributes']={}
        state_transport=[]
        for name, cell in module.get('cells',{}).items():
            typ=cell['type']
            if typ not in supported:raise RuntimeError('oracle source is not a flat supported fixed-cell graph: '+typ)
            if cell.get('parameters'):raise RuntimeError('migration source parameters need explicit separate review')
            meta=metadata[typ]; state=meta.get('ff',meta.get('latch'))
            if state is None:continue
            candidates=[]; evidence=[]; variable=state['variables'][0]
            for pin,bits in cell['connections'].items():
                if meta['pins'][pin]['direction']!='output' or not bits or bits[0] not in known:continue
                function=meta['pins'][pin].get('function')
                if not function:continue
                def evaluate(value):
                    def lookup(name):
                        if name==variable:return value
                        if len(state['variables'])>1 and name==state['variables'][1]:return not value
                        raise ValueError('output not a pure storage alias')
                    return timing.bool_function(function,lookup)
                try:low,high=evaluate(False),evaluate(True)
                except ValueError:continue
                if low==high:continue
                observed=known[bits[0]];value=observed if high else str(1-int(observed))
                candidates.append(value);evidence.append({'pin':pin,'bit':bits[0],'declared_output_init':observed,'effective_Q_init':value})
            if len(set(candidates))>1:raise RuntimeError('original Q/QN startup values conflict')
            value=candidates[0] if candidates else 'x'
            if value!='x' and typ not in config['init_cells']:raise RuntimeError('known oracle state type lacks qualified INIT_Q model: '+typ)
            if typ in config['init_cells']:cell['parameters']={'INIT_Q':value}
            state_transport.append({'original_cell':name,'type':typ,'INIT_Q':value,'source_evidence':evidence,'no_default_zero_fill':True})
        flat={'modules':{top:module}}
        graph,initial,origin=core.normalize_flat(flat,config,metadata,timing)
        if work.exists():raise RuntimeError('new oracle export directory required')
        work.mkdir(parents=True,mode=0o700)
        (work/'oracle.v').write_text(core.render(graph,initial,True))
        core.dump(work/'migration-hardware.json',graph);core.dump(work/'migration-initial-state.json',initial)
        core.dump(work/'source-init-transport.json',state_transport);core.dump(work/'cell-origin.json',origin)
        if core.sha(mapped_json)!=source_sha:raise RuntimeError('original mapped source changed')
        result.update(status='exported_not_F_qualified',source_mapped_json=core.artifact(mapped_json),
                      oracle_netlist=core.artifact(work/'oracle.v'),source_model_contract=core.artifact(config['model_contract']['path']),
                      exporter_sha256=core.sha(__file__),cell_count=len(module['cells']),state_count=len(state_transport),
                      known_state_count=sum(row['INIT_Q']!='x' for row in state_transport),
                      source_init_transport=core.artifact(work/'source-init-transport.json'),
                      projection='Same flat fixed-cell types/pins/constants/ports. Instance aliases renamed, known Q/QN init metadata explicitly declared as INIT_Q; missing/unknown remains X. No logical synthesis/optimization/mapping executed.',
                      next='Run this oracle.v through the same submitted-netlist intake, then actual complete original F with the fixed INIT_Q model. Old generic F or selected P cases are not full new F.')
        code=0
    except Exception as exc:
        result.update(error_type=type(exc).__name__,error=str(exc));code=3
    core.dump(result_path,result);return code


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--mapped-json',required=True);p.add_argument('--work',required=True);p.add_argument('--result',required=True)
    a=p.parse_args();sys.exit(export_mapped_oracle(a.config,a.mapped_json,a.work,a.result))
