"""Private dispatch to the frozen common stage; no per-task measurement code."""
import importlib.util,json,sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path[:0]=['/opt/chip/netlist','/opt/chip','/opt/chip/ppa_private','/tests']
from netlist_f_driver import checked

def main():
    report=json.loads(Path('/logs/verifier/report.json').read_text());entry=json.loads(Path('/tests/entry.json').read_text())
    from harbor_entry import evaluate
    if evaluate(report,entry)<1:return 0
    flow=json.loads(Path('/opt/chip/netlist/flow.json').read_text())
    if flow.get('official_scoring_ready')is not True:raise RuntimeError('official direct baseline is not active')
    module=checked(flow['official_runtime']['runner']);spec=importlib.util.spec_from_file_location('shared_official_direct_PPA',module);shared=importlib.util.module_from_spec(spec);spec.loader.exec_module(shared)
    job=Path('/logs/verifier/direct-ppa-job.json')
    if report.get('ppa_direct_netlist_job_path')!=str(job):raise RuntimeError('trusted F job locator differs')
    shared.run(job,'/logs/verifier/netlist-cost','/logs/verifier/ppa-metrics-v3.json')
    return 0
if __name__=='__main__':raise SystemExit(main())
