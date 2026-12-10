"""Reproduce an already measured same-manager metric; outer entry owns reward.

No P/A/D result after a complete functional pass (power unavailable) fails this stage: F is kept by the
outer entry and no final reward is produced."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import metric_composer as c
sys.path.insert(0,'/tests')
import ppa_scoring as score
def pinned_file(q,name):
 cfg=json.loads((q/'power-config.json').read_text());path=q/name
 pins=[x for x in cfg['pinned_files'] if Path(x['path'])==path]
 if len(pins)!=1 or c.sha(path)!=pins[0]['sha256']:raise SystemExit('pinned power-only rule file required: '+name)
 return path
def pinned_rule(q,name='power_init.py'):
 path=pinned_file(q,name)
 spec=importlib.util.spec_from_file_location('pinned_'+name.replace('.','_'),path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
 a=argparse.ArgumentParser();a.add_argument('--output',required=True);args=a.parse_args();q=Path('/opt/chip/ppa_private');work=Path('/logs/verifier/work')
 if not (work/'ppa-result.json').is_file():
  report=json.loads(Path('/logs/verifier/report.json').read_text())
  reason=report.get('ppa_unavailable') or {'error':'no P/A/D measurement result'}
  print(json.dumps({'status':'power_unavailable','reason':reason.get('error'),'candidate_attributable':reason.get('candidate_attributable')}),file=sys.stderr)
  raise SystemExit(2)
 raw=json.loads((work/'ppa-result.json').read_text());plan=json.loads((q/'power-plan.json').read_text());registry=json.loads((q/'functional-workload-evidence.json').read_text())
 result=c.compose(raw,plan=plan,registry=registry,score=score,ad_config={'path':'/opt/chip/netlist-private/ad-config.json','sha256':c.sha('/opt/chip/netlist-private/ad-config.json')},ad_engine={'path':'/opt/chip/netlist-private/direct_ad.py','sha256':c.sha('/opt/chip/netlist-private/direct_ad.py')},driver_sha256=c.sha(Path(__file__).with_name('driver.v')),power_rule=pinned_rule(q),cells='/opt/chip/netlist/cells.v',stimulus_rule=pinned_rule(q,'power_stimulus.py'),stimulus_roles=pinned_file(q,'power-stimulus-storage.json'),hidden=Path('/opt/grader/hidden'))
 with Path(args.output).open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
if __name__=='__main__':main()
