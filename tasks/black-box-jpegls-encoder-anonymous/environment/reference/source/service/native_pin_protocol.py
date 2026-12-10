"""Private shared pin/time dispatcher; no simulator selector in socket requests."""


def dispatch_native(sim, request, sample_sink=None):
    events = request.get('events') if request['op'] == 'events' else [request]
    if not isinstance(events, list):
        raise ValueError('events must be a list')
    total_fs = sim.time_fs
    limit = getattr(sim, 'MAX_TIME_FS', (1 << 64)-1)
    for event in events:
        if not isinstance(event, dict):
            raise ValueError('event must be an object')
        op = event.get('op')
        allowed = {'drive': {'op', 'pins'}, 'advance': {'op', 'fs'}, 'read': {'op'}}
        if not isinstance(op, str) or op not in allowed:
            raise ValueError('event operation must be drive, advance or read')
        extra = set(event)-allowed[op]
        if request['op'] != 'events':
            extra.discard('session')
        if extra:
            raise ValueError('unexpected event field')
        if op == 'drive':
            sim.validate_pins(event.get('pins'))
        elif op == 'advance':
            fs = event.get('fs')
            if type(fs) is not int or fs < 0:
                raise ValueError('delay must be a nonnegative integer fs')
            total_fs += fs
            if total_fs > limit:
                raise ValueError('time exceeds native simulator representation')
    snapshots = [] if sample_sink is None else None
    for event in events:
        if event['op'] == 'drive':
            snapshot = sim.drive(event['pins'])
        elif event['op'] == 'advance':
            snapshot = sim.advance_fs(event['fs'])
        else:
            snapshot = sim.read()
        if sample_sink is None:
            snapshots.append(snapshot)
        else:
            sample_sink(snapshot)
    if request['op'] == 'events':
        return {'samples': snapshots, 'time_fs': sim.time_fs,
                'outputs': sim.snapshot['outputs']}
    return snapshots[0]
