"""Validate a complete control request before executing its ordered events."""


def validated_events(sim, request):
    bulk = request['op'] in ('events', 'events_stream')
    events = request.get('events') if bulk else [request]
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
        if not bulk:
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
    return events


def iter_snapshots(sim, events):
    for event in events:
        if event['op'] == 'drive':
            yield sim.drive(event['pins'])
        elif event['op'] == 'advance':
            yield sim.advance_fs(event['fs'])
        else:
            yield sim.read()


def dispatch_native(sim, request):
    samples = iter_snapshots(sim, validated_events(sim, request))
    if request['op'] in ('events', 'events_stream'):
        return samples
    return next(samples)
