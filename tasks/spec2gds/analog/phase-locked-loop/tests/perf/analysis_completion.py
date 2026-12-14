"""Read-only analysis witnesses; completion is separate from circuit function."""
import math
import re

NUMBER = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'


def normalized(command):
    return ' '.join(command.lower().split())


def instrument(source, contract):
    """Insert only echo/print commands after the exact contracted analyses."""
    result, index, inside = [], 0, False
    analyses = contract['analyses']
    codes = contract.get('codes')
    actual_codes = re.findall(r'^\s*foreach\s+code\s+(.+)$', source, re.M | re.I)
    if codes is not None and actual_codes != [' '.join(map(str, codes))]:
        raise ValueError('OP scan codes differ from completion contract')
    for line in source.splitlines():
        clean = line.strip().lower()
        if clean == '.control':
            inside = True
        if clean == '.endc':
            inside = False
        result.append(line)
        if not inside or not re.match(r'^(?:tran|ac|dc|op|run)\b', clean):
            continue
        if index >= len(analyses) or normalized(line) != normalized(analyses[index]['command']):
            raise ValueError('Actual analysis command differs from completion contract: ' + line)
        item = analyses[index]
        result.append(f'echo PERF_ANALYSIS_BEGIN {index} $curplot')
        if codes is not None:
            result.append('echo PERF_ANALYSIS_CODE $code')
        vector = item['vector']
        result.append(f'print length({vector})')
        if item['kind'] == 'op':
            result.append(f'print {vector}')
        else:
            result += [f'print {vector}[0]', f'print {vector}[length({vector})-1]']
        result.append(f'echo PERF_ANALYSIS_END {index}')
        index += 1
    if index != len(analyses):
        raise ValueError('Required analysis is missing from deck')
    return '\n'.join(result) + '\n'


def metrics(log):
    result, seen = {}, {}
    skip = ('stack', 'total elapsed', 'total dram', 'current', 'maximum', 'cpu')
    witness = False
    for line in log.splitlines():
        if line.startswith('PERF_ANALYSIS_BEGIN '):
            witness = True
        if witness:
            if line.startswith('PERF_ANALYSIS_END '):
                witness = False
            continue
        match = re.match(r'\s*([A-Za-z_][A-Za-z_0-9()]*) *[=:] *(' + NUMBER + r')(?:\s|$)', line)
        if not match or match[1].lower().startswith(skip):
            continue
        key, value = match.groups()
        number = seen.get(key, 0)
        seen[key] = number + 1
        result[key if number == 0 else f'{key}[{number}]'] = value
    for index, value in enumerate(re.findall(r'THD: *(' + NUMBER + ')', log)):
        result['thd' if index == 0 else f'thd[{index}]'] = value
    return result


def audit(log, contract, exit_code, timed_out=False):
    issues, observations, plots = [], [], {}
    if exit_code != 0:
        issues.append(f'simulator exit code {exit_code}')
    if timed_out:
        issues.append('simulator deadline exceeded')
    # Missing edge crossings and conditional metrics are circuit outcomes. Only
    # solver/analysis failures are errors here; the witnesses also reject stale
    # plots after failed analyses even when ngspice subsequently exits zero.
    fatal = re.findall(r'(?im)^.*(?:timestep too small|doAnalyses:|simulation(?:\(s\))? aborted|'
                       r'analysis aborted|fatal error|fatal:|run simulation\(s\) aborted).*$' , log)
    if fatal:
        issues.append('native analysis failure: ' + '; '.join(fatal[:8]))
    blocks = re.findall(r'^PERF_ANALYSIS_BEGIN (\d+) (\S+)\s*\n(.*?)^PERF_ANALYSIS_END (\d+)\s*$', log, re.M | re.S)
    expected = []
    for index, item in enumerate(contract['analyses']):
        for code in contract.get('codes', [None]):
            expected.append((index, item, code))
    if len(blocks) != len(expected):
        issues.append(f'analysis witness count {len(blocks)} != {len(expected)}')
    for block, (index, item, code) in zip(blocks, expected):
        begin, plot, body, end = block
        kind = item['kind']
        # These shipped control decks have no dot-analysis statements. Their
        # `run` rechecks the existing plot and does not execute a new analysis.
        if not item.get('reuse_previous_plot'):
            plots[kind] = plots.get(kind, 0) + 1
        good = begin == end == str(index) and plot.lower() == f'{kind}{plots[kind]}'
        found_codes = re.findall(r'^PERF_ANALYSIS_CODE (\S+)\s*$', body, re.M)
        if code is not None:
            good = good and found_codes == [str(code)]
        values = []
        for line in body.splitlines():
            if '=' not in line:
                continue
            value = line.split('=', 1)[1].strip()
            match = re.fullmatch('(' + NUMBER + r')(?:,\s*(' + NUMBER + '))?', value)
            if not match:
                good = False
                continue
            real = float(match[1])
            if not math.isfinite(real) or (match[2] is not None and float(match[2]) != 0):
                good = False
            values.append(real)
        good = good and len(values) == (2 if kind == 'op' else 3)
        if len(values) == (2 if kind == 'op' else 3):
            good = good and values[0] == int(values[0]) and values[0] >= (1 if kind == 'op' else 2)
            if 'rows' in item:
                good = good and values[0] == item['rows']
            if kind != 'op':
                tolerance = max(abs(item['stop']) * 2e-6, 1e-14)
                good = good and abs(values[2] - item['stop']) <= tolerance
                good = good and item['start'] - tolerance <= values[1] <= item.get('first_max', item['start']) + tolerance
        observations.append({'index': index, 'plot': plot, 'code': code, 'values': values, 'complete': bool(good)})
        if not good:
            issues.append(f'incomplete/wrong analysis witness {index}, plot {plot}, code {code}')
    vals = metrics(log)
    for key in contract.get('required_samples', []):
        if key not in vals or key + '[1]' in vals or not math.isfinite(float(vals[key])):
            issues.append('missing, duplicate or nonfinite required sample: ' + key)
    return {'complete': not issues, 'issues': issues, 'observations': observations}


def validate_snapshot(path, stop):
    """The coarse handoff must be a complete finite ASCII transient snapshot."""
    text = path.read_text()
    header, payload = text.split('Values:', 1)
    if not re.search(r'^Plotname:\s*Transient Analysis\s*$', header, re.M | re.I):
        raise ValueError('hot-start snapshot is not a transient')
    variables = re.search(r'^No\. Variables:\s*(\d+)\s*$', header, re.M)
    points = re.search(r'^No\. Points:\s*(\d+)\s*$', header, re.M)
    if variables is None or points is None or 'Variables:' not in header:
        raise ValueError('hot-start snapshot header is incomplete')
    nvars, npts = int(variables[1]), int(points[1])
    names = re.findall(r'^\s*(\d+)\s+(\S+)\s+(\S+)\s*$', header.split('Variables:', 1)[1], re.M)
    if nvars < 2 or npts < 2 or len(names) != nvars or names[0][1:] != ('time', 'time'):
        raise ValueError('hot-start snapshot has invalid dimensions or time axis')
    tokens = payload.split()
    if len(tokens) != (nvars + 1) * npts:
        raise ValueError('hot-start snapshot payload is truncated')
    last_time = None
    for i in range(npts):
        row = tokens[i * (nvars + 1):(i + 1) * (nvars + 1)]
        values = list(map(float, row[1:]))
        if row[0] != str(i) or not all(math.isfinite(v) for v in values):
            raise ValueError('hot-start snapshot framing or finite-state check failed')
        if last_time is not None and values[0] <= last_time:
            raise ValueError('hot-start snapshot time is not increasing')
        last_time = values[0]
    if abs(last_time - stop) > max(abs(stop) * 2e-6, 1e-14):
        raise ValueError('hot-start snapshot did not reach required endpoint')
    return {'points': npts, 'variables': nvars, 'last_time': last_time}
