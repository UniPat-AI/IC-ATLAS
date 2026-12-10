#!/usr/bin/env python3
"""Public graph/init preparation only. No testbench, stimulus or simulation."""
import argparse
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import HERE,dump,load,pinned,run,sha


def parameterize_netlist(text,sidecar_text):
    """Inject each proven init once, in one pass over canonical instances."""
    values={}
    for line in sidecar_text.splitlines():
        if not line:continue
        m=re.fullmatch(r"defparam u\.(c_[0-9]+)\._POWER_INIT_Q = 1'b([01]);",line)
        if not m:raise ValueError('invalid declared-init sidecar')
        if m[1] in values:raise ValueError('duplicate declared-init cell')
        values[m[1]]=m[2]
    seen=set()
    def inject(match):
        cell=match[2]
        if cell not in values:return match[0]
        if cell in seen:raise ValueError('declared-init cell absent/ambiguous')
        seen.add(cell)
        return match[1]+" #(._POWER_INIT_Q(1'b"+values[cell]+')) '+cell+' ('
    simulation=re.sub(r'(?m)^([A-Za-z_][A-Za-z0-9_$]*) (c_[0-9]+) \(',inject,text)
    if seen!=values.keys():raise ValueError('declared-init cell absent/ambiguous')
    stripped=re.sub(r" #\(\._POWER_INIT_Q\(1'b[01]\)\)", '', simulation)
    if stripped!=text:raise ValueError('simulation view changed physical hardware')
    return simulation


def prepare_artifacts(config,mapped_netlist,mapped_json,work):
    work=Path(work);work.mkdir(parents=True,exist_ok=False)
    base=pinned(HERE,config.get('power_base_model',{'path':str(HERE/'base-cells.v'),'sha256':sha(HERE/'base-cells.v')}))
    fixed=pinned(HERE,config['simulation_model'])
    helper=load(HERE/'mapped_init.py','power_mapped_init');receipts=[]
    def launch(label,argv,cwd,stdin=None,timeout=180):
        limits=dict(config['limits']);limits['timeout_sec']=min(timeout,limits['timeout_sec']);r=run(argv,cwd,Path(cwd)/(label+'.log'),limits);receipts.append(r);return r
    spec={'implementations':['design'],'cell_model':str(base),'netlists':{'design':str(Path(mapped_netlist).resolve())},'mapped_json':{'design':str(Path(mapped_json).resolve())},'yosys':config['yosys']['path'],'liberty':config['liberty']['path']}
    prepared=helper.prepare(spec,work,launch)
    if sha(prepared['cell_model'])!=sha(fixed):raise ValueError('generated model differs from fixed model policy')
    graph=load(HERE/'graph_proof.py','power_graph_proof').proof(spec,work,'design')
    physical=Path(prepared['netlists']['design']);sidecar=Path(prepared['init_sidecars']['design']);text=physical.read_text();simulation=parameterize_netlist(text,sidecar.read_text())
    sim=work/'simulation.v';sim.write_text(simulation)
    binding={'format':'chip-power-mapped-simulation-binding-v3','original_mapped_netlist_sha256':sha(mapped_netlist),'original_mapped_json_sha256':sha(mapped_json),'power_netlist_sha256':sha(physical),'simulation_netlist_sha256':sha(sim),'simulation_model_sha256':sha(fixed),'init_sidecar_sha256':sha(sidecar),'graph_init_hashes':graph,'transformation_sha256':sha(HERE/'mapped_init.py'),'preparer_sha256':sha(__file__),'simulation_parameter_only_difference_proven':True,'unknown_init_policy':'preserve_x','physical_power_on_state_claimed':False}
    path=work/'binding.json';dump(path,binding);dump(work/'commands.json',receipts)
    return {'netlist_path':str(sim),'netlist_sha256':sha(sim),'power_netlist_path':str(physical),'power_netlist_sha256':sha(physical),'model_path':str(fixed),'model_sha256':sha(fixed),'init_sidecar_path':str(sidecar),'init_sidecar_sha256':sha(sidecar),'init_mode':'parameterized_netlist','binding_path':str(path),'binding_sha256':sha(path)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('config','mapped-json','mapped-verilog','mapping-metrics','work'):p.add_argument('--'+n,required=True)
    a=p.parse_args();cfg=json.loads(Path(a.config).read_text());metric=json.loads(Path(a.mapping_metrics).read_text())
    if metric.get('status')!='measured' or metric.get('mapped_netlist_sha256')!=sha(a.mapped_verilog) or metric.get('artifacts',{}).get('mapped.json')!=sha(a.mapped_json):raise ValueError('mapping artifact binding differs')
    for key in ('yosys','liberty'):pinned(HERE,cfg[key])
    result=prepare_artifacts(cfg,a.mapped_verilog,a.mapped_json,a.work);dump(Path(a.work)/'prepared.json',result);print(json.dumps(result))

if __name__=='__main__':main()
