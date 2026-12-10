"""Private shared pin/time dispatcher; no simulator selector in socket requests."""


def dispatch_native(sim, request, sample_sink=None, cancelled=None):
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
    snapshots = []
    for event in events:
        if cancelled is not None and cancelled.is_set():
            raise RuntimeError('operation cancelled')
        if event['op'] == 'drive':
            sample = sim.drive(event['pins'])
        elif event['op'] == 'advance':
            sample = sim.advance_fs(event['fs'])
        else:
            sample = sim.read()
        if sample_sink is not None:
            sample_sink(sample)
        else:
            snapshots.append(sample)
    if request['op'] == 'events':
        result = {'time_fs': sim.time_fs, 'outputs': sim.snapshot['outputs']}
        if sample_sink is None:
            result['samples'] = snapshots
        return result
    return snapshots[0]
