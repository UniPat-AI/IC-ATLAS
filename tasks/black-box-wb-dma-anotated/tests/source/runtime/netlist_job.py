"""Private task data plumbing for the one shared direct-netlist PPA stage."""
import json
from pathlib import Path
from netlist_f_driver import sha,ref,save,checked

def write_job(report_path,job_path,*,baseline=False):
    report_path=Path(report_path);report=json.loads(report_path.read_text())
    if report['score']!=1:return
    cfgpath=Path('/opt/chip/netlist/config.json');cfg=json.loads(cfgpath.read_text());support=cfg['direct_netlist_runtime']
    flow=json.loads(Path('/opt/chip/netlist/flow.json').read_text());deployment=flow['official_runtime']
    for item in deployment.values():checked(item)
    entry=json.loads(Path('/tests/entry.json').read_text());suite=json.loads(Path('/opt/grader/cases.json').read_text());by_id={c['name']:c for c in suite}
    cases=[]
    for cid,record_ref in sorted(report['fixed_power_case_captures'].items()):
        record=json.loads(checked(record_ref).read_text());case=by_id[record['functional_case_id']]
        cases.append({'id':cid,'case_record':record_ref,'input_provenance':{'interface':ref('/opt/chip/netlist/cycle-interface.json'),'decoder':cfg['functional_runtime']['trace_decoder'],'gold':ref(Path('/opt/grader')/case['trace']['file']),'trace_format':case['trace']['format'],'cycle_runtime':cfg['functional_runtime']['cycle_replay'],'clock_port':'clk'}})
    job={'format':'chip-direct-netlist-production-ppa-job-v1','composer':deployment['composer'],'scorer':support['scorer'],'binding_validator':support['functional_binding'],'power_core':support['power_core'],'input_validator':deployment['input_validator'],'intake':ref(report['ppa_direct_netlist_intake_path']),'functional_binding':ref(report['binding_path']),'full_functional_result':ref(report_path),'functional_workload_evidence':ref('/opt/chip/ppa_private/functional-workload-evidence.json'),'expected_functional_case_ids':entry['case_ids'],'ad_config':ref('/opt/chip/netlist/config.json'),'ad_engine':support['direct_ad'],'power_config':ref(cfgpath),'power_adapter':ref('/opt/chip/netlist/direct_power.py'),'power_cases':cases,'source_power_plan':ref('/opt/chip/ppa_private/power-plan.json'),'plan_sealer':ref('/opt/chip/netlist/direct_plan.py'),'policy':entry['ppa']['policy']}
    if not baseline:job['power_plan']=ref('/opt/chip/ppa_private/direct-power-plan.json')
    if Path(job_path).exists():raise RuntimeError('fresh private PPA job required')
    save(job_path,job)
