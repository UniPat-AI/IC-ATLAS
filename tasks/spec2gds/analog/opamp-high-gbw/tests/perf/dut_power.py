"""Positive input power through every actual DUT port group, referenced to 0 V."""
import math
from pathlib import Path
from port_energy import positive_area


def power_summary(path, binding, observation):
    channels=binding['channels'];covered=[p for c in channels for p in c.get('covered_ports',[c['port']])]
    if sorted(covered)!=sorted(binding['public_port_order']) or len(covered)!=len(set(covered)):
        raise ValueError('DUT power channels do not cover the physical interface exactly once')
    if observation['kind']=='transient':
        begin,end=observation['window_s'];duration=end-begin
        positive=[[] for _ in channels];signed=[[] for _ in channels]
        previous=None;first=None
        for line in Path(path).read_text().splitlines():
            row=list(map(float,line.split()))
            if len(row)!=1+2*len(channels) or not all(math.isfinite(x) for x in row):raise ValueError('Invalid transient power row')
            time=row[0];values=[row[1+2*i]*row[2+2*i]*c.get('current_scale',1) for i,c in enumerate(channels)]
            if first is None:first=time
            if previous is not None:
                before,old=previous
                if time<before:raise ValueError('Decreasing transient power time')
                left,right=max(before,begin),min(time,end)
                if left<right:
                    for i,(a,b) in enumerate(zip(old,values)):
                        pa=a+(b-a)*(left-before)/(time-before)
                        pb=a+(b-a)*(right-before)/(time-before)
                        positive[i].append(positive_area(pa,pb,right-left))
                        signed[i].append((pa+pb)*(right-left)/2)
            previous=time,values
        if previous is None or first>begin or previous[0]<end-1e-15:raise ValueError('DUT power window is not fully observed')
        by_port={c['port']:math.fsum(parts) for c,parts in zip(channels,positive)}
        energy=math.fsum(by_port.values())
        if duration<=0 or not math.isfinite(energy) or energy<0:raise ValueError('Invalid positive port-input energy')
        power=energy/duration
        return {'schema':'spec-gds-all-port-positive-input-power-v2','power_w':power,'positive_energy_j':energy,
            'positive_energy_by_port_j':by_port,'signed_energy_by_port_j':{c['port']:math.fsum(parts) for c,parts in zip(channels,signed)},
            'window_s':[begin,end],'scope':'all submitted DUT port groups, including supply, bias, signal, clock and returning load energy',
            'reference_node':'global 0 V','return_energy_credited':False,'covered_physical_ports':covered,
            'method':'at each saved sample P=Vport*I_into_DUT; linearly interpolate P at fixed window edges and integrate max(P,0) exactly across each linear segment, splitting zero crossings',
            'fixture_source_energy_is_separate':True}
    powers=[]
    for line in Path(path).read_text().splitlines():
        row=list(map(float,line.split()))
        if len(row)!=1+2*len(channels) or not all(math.isfinite(x) for x in row):raise ValueError('Incomplete/nonfinite DC port-power row')
        powers.append(math.fsum(max(row[1+2*i]*row[2+2*i]*c.get('current_scale',1),0) for i,c in enumerate(channels)))
    if not powers:raise ValueError('Missing DC port-power points')
    return {'schema':'spec-gds-all-port-positive-input-power-v2','power_w':max(powers),'minimum_point_power_w':min(powers),
        'arithmetic_mean_point_power_w':math.fsum(powers)/len(powers),'points':len(powers),'maximum_point_index':powers.index(max(powers)),
        'scale_bounds':observation['observed_trace_scale_bounds'],'scope':'all submitted DUT port groups; maximum over the actual DC sweep points',
        'reference_node':'global 0 V','return_energy_credited':False,'covered_physical_ports':covered,
        'method':'at each DC point sum max(Vport*I_into_DUT,0), then take the maximum; no temperature-axis energy integral',
        'fixture_source_energy_is_separate':True}
