#!/usr/bin/env python3
"""Shared native-VCD power engine. Public CLI measures caller-owned experiments."""
import argparse
import copy
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import HERE,dump,identity,load,pinned,run,sha


def validate_clock_policy(config):
    c=config['constraints'];relation=c.get('clock_relation')
    if relation is not None and relation not in ('single_clock','explicit_same_frequency'):raise ValueError('unsupported declared clock_relation: '+str(relation))
    if relation=='single_clock' and len(c['clocks'])>1:raise ValueError('single_clock declaration has multiple root clocks')
    if relation=='explicit_same_frequency' and len({x['period_ns'] for x in c['clocks']})>1:raise ValueError('same-frequency declaration has unequal clock periods')


def measure(args,original_mapped_json=None,binding_path=None,mode='local'):
    cfg=json.loads(Path(args.config).read_text());core=load(HERE/'power_core.py','native_power_core')
    validate_clock_policy(cfg)
    timing_path=pinned(Path(args.config).parent,cfg['timing_engine']);timing=load(timing_path,'native_power_timing')
    timing.validate(cfg)
    execution=copy.deepcopy(cfg);alias_map={};module=None
    if original_mapped_json:
        module=json.loads(Path(original_mapped_json).read_text())['modules'][cfg['top']]
        if hasattr(timing,'resolve_toggle_dividers'):
            timing.resolve_toggle_dividers(execution,module,timing.liberty_metadata(Path(cfg['liberty']['path']).read_text()))
        names={old:'c_'+str(i) for i,(old,_) in enumerate(sorted(module['cells'].items()))}
        for clock in execution['constraints'].get('generated_clocks',[]):
            target=clock['target']
            if target['kind']=='resolved_mapped_pin':
                cell,pin=target['name'].rsplit('/',1)
                if cell not in names:raise ValueError('generated clock mapped-cell alias absent')
                renamed=names[cell]+'/'+pin;alias_map[target['name']]=renamed;target['name']=renamed
            elif target['kind']=='net':
                bits=module['netnames'][target['name']]['bits']
                if len(bits)!=1 or not isinstance(bits[0],int):raise ValueError('generated net target not one physical bit')
                renamed='n_'+str(bits[0]);alias_map[target['name']]=renamed;target['name']=renamed
    root=Path(args.work).parent/(Path(args.work).name+'-timing-header');root.mkdir(exist_ok=False)
    timing.scripts(execution,root,Path(args.netlist).resolve())
    text=(root/'measure.tcl').read_text();prefix='if {[catch {\n'
    if not text.startswith(prefix) or '\nset f [open sta.tsv w]' not in text:raise ValueError('unrecognized trusted timing header ABI')
    header=text[len(prefix):].split('\nset f [open sta.tsv w]',1)[0]
    if header.count('read_verilog mapped.v')!=1:raise ValueError('timing netlist read is not unique')
    header=header.replace('read_verilog mapped.v','read_verilog '+core.tq(Path(args.netlist).resolve()))+'\n';(root/'header.tcl').write_text(header)
    core.sta_header=lambda config,netlist:header
    def launch(sta,script,work,stem,timeout):
        path=work/(stem+'.tcl');path.write_text(script);limits=dict(cfg['limits']);limits['timeout_sec']=min(timeout,limits['timeout_sec'])
        run([sta,'-no_init','-exit',str(path)],work,work/(stem+'.log'),limits);log=(work/(stem+'.log')).read_text(errors='replace')
        if re.search(r'(?m)^\s*(?:Error(?:\s+\d+|:)|POWER_ERROR:)',log):raise core.Unavailable('OpenSTA error, see '+stem+'.log')
        return log
    core.run=launch
    result=core.measure(args)
    result.update(method='native-own-mapped-vcd-consumed-activity-v4',experiment_kind=mode,official_optimization_score=None,official_workload_equivalence='attested_by_private_framework_only' if mode=='official_case' else 'not_attested')
    result['engine_bindings']={'power_engine_sha256':sha(__file__),'core_sha256':sha(HERE/'power_core.py'),'timing_engine_sha256':sha(timing_path),'executed_header_sha256':sha(root/'header.tcl'),'constraint_name_aliases':alias_map,'original_mapped_json_sha256':sha(original_mapped_json) if original_mapped_json else None,'graph_init_binding_sha256':sha(binding_path) if binding_path else None}
    result['measurement_id']=identity(result);dump(args.output,result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('config','manifest','netlist','vcd','scope','work','output'):p.add_argument('--'+name,required=True)
    p.add_argument('--start-ns',required=True,type=float);p.add_argument('--end-ns',required=True,type=float);p.add_argument('--original-mapped-json');p.add_argument('--binding')
    a=p.parse_args();result=measure(a,a.original_mapped_json,a.binding);print(json.dumps({'status':result['status'],'power':result['power'],'official_optimization_score':None,'reason':result.get('reason')}));return 0 if result['status']=='ok' else 2

if __name__=='__main__':raise SystemExit(main())
