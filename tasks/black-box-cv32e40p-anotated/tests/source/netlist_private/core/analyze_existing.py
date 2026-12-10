#!/usr/bin/env python3
"""Private analysis-only entry: exact own replay ancestry, actual new native P."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure_official import measure_official


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('workload','configuration-id','ad-metrics','binding','mapped-netlist','mapped-json','work','output','ancestors','ancestors-sha256','role','submission-id'):p.add_argument('--'+key,required=True)
    p.add_argument('--ad-config');p.add_argument('--ad-engine');p.add_argument('--functional-score',type=float,default=1)
    a=p.parse_args()
    if not 0<=a.functional_score<=1:p.error('functional score must be finite within [0,1]')
    r=measure_official(a)
    print(json.dumps({'status':r['status'],'power_status':r['power_status'],'power':r.get('power'),'error':r.get('error')}))
    return 0 if r['status'] in ('measured','skipped') else 2

if __name__=='__main__':raise SystemExit(main())
