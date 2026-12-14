"""Declared SAR macro stimuli and boundary predicates, without ENOB inference."""
import math
import re


def code_grid(low, high, step, direction):
    if not (isinstance(low, int) and isinstance(high, int) and 0 <= low < high <= 4095):
        raise ValueError('Invalid search interval')
    if step not in (256, 16, 1) or direction not in ('up', 'down'):
        raise ValueError('Invalid scan stage')
    codes = sorted(set(range(low, high + 1, step)) | {high})
    return codes if direction == 'up' else codes[::-1]


def refine_interval(bracket, previous_step):
    # Reacquisition makes code measurements independent; one next-stage step
    # on either side also observes the local neighborhood of the bracket.
    lo, hi = bracket
    padding = max(1, previous_step // 16)
    return max(0, lo - padding), min(4095, hi + padding)


NOMINAL_DIGITAL_V = 1.8
# Digital-domain supply corners (nominal 1.8 V +/-10%). The code, reset and
# hold drivers are logic outputs of the external controller, so their high
# level follows the same digital supply as vccd/adc_ena in every case.
DIGITAL_LEVELS_V = (NOMINAL_DIGITAL_V, 1.62, 1.98)
NOMINAL_LIB_SECTION = 'tt'
# Global FET corners (nominal resistor/capacitor parameters) and global R/C
# corners (typical FET parameters) of the pinned combined model library. A
# process-corner case changes only the section name on the template's single
# model-library line.
PROCESS_SECTIONS = ('ss', 'ff', 'sf', 'fs', 'll', 'hh')
_MODEL_LIBRARY_LINE = re.compile(r'^(\.lib \S+/libs\.tech/combined/sky130\.lib\.spice) tt$', re.M)


def make_deck(template, codes, vin, time_step_ns=1, digital_v=NOMINAL_DIGITAL_V,
              lib_section=NOMINAL_LIB_SECTION, inputs=None, input_step=None):
    if len(codes) < 2 or (inputs is None and len(set(codes)) != len(codes)):
        raise ValueError('Scan must have distinct codes')
    if not all(isinstance(c, int) and 0 <= c <= 4095 for c in codes):
        raise ValueError('Code outside the 12-bit range')
    levels = [vin] * len(codes) if inputs is None else list(inputs)
    if len(levels) != len(codes) or not all(math.isfinite(v) and 0 < v < 3.3 for v in levels):
        raise ValueError('Input outside reference range')
    if time_step_ns not in (1, 0.5):
        raise ValueError('Only nominal and qualification half-step are supported')
    if digital_v not in DIGITAL_LEVELS_V:
        raise ValueError('Unsupported digital-domain level')
    if lib_section != NOMINAL_LIB_SECTION and lib_section not in PROCESS_SECTIONS:
        raise ValueError('Unsupported model-library section')
    high = format(digital_v, 'g')
    sources = []
    for bit in range(12):
        points = ['0 0']
        for index, code in enumerate(codes):
            base = 500 * index
            # The supplied SAR control sequence preloads the MSB during
            # acquisition, before reset releases the sampled top plate.
            # A zero-code preload instead drives high inputs above the rail.
            preset = digital_v if bit == 11 else 0
            value = digital_v if code & (1 << bit) else 0
            points += [f'{base + 100}n 0', f'{base + 105}n {preset:g}',
                       f'{base + 305}n {preset:g}', f'{base + 310}n {value:g}',
                       f'{base + 450}n {value:g}', f'{base + 455}n 0']
        sources.append(f'Vbit{bit} d{bit} GND PWL(' + ' '.join(points) + ')')
    reset, hold = ['0 0'], ['0 0']
    for index, _ in enumerate(codes):
        base = 500 * index
        reset += [f'{base + 50}n 0', f'{base + 55}n {high}',
                  f'{base + 200}n {high}', f'{base + 205}n 0']
        hold += [f'{base + 150}n 0', f'{base + 155}n {high}',
                 f'{base + 450}n {high}', f'{base + 455}n 0']
    stop_ns = 500 * len(codes)
    analysis = f'tran {time_step_ns:g}n {stop_ns}n 0 {time_step_ns:g}n'
    control = ['.control', 'set numdgt=15', analysis, 'let sample_index = 0']
    samples = []
    for index, _ in enumerate(codes):
        key = f'cmp_s{index:04d}'
        samples.append(key)
        target = f'{400 + 500 * index}n'
        # ngspice 42's control-mode meas copies its result into a vector via
        # a "%e" string (six fractional digits). Interpolate the saved vector
        # directly so a value near 0.9 V is not rounded across the threshold.
        control += [f'while (sample_index < length(time)-1) & (time[sample_index] < {target})',
                    '  let sample_index = sample_index + 1', 'end',
                    f'if (sample_index > 0) & (time[sample_index] >= {target})',
                    f'  let {key} = v(vout)[sample_index-1] + '
                    f'(v(vout)[sample_index]-v(vout)[sample_index-1]) * '
                    f'(({target}-time[sample_index-1])/'
                    '(time[sample_index]-time[sample_index-1]))',
                    f'  print {key}', 'end']
    control += ['meas tran i_vdda_avg avg i(V2) from=0 to=' + str(stop_ns) + 'n',
                'meas tran i_vccd_avg avg i(V3) from=0 to=' + str(stop_ns) + 'n', '.endc']
    stage = {'analyses': [{'command': analysis, 'kind': 'tran', 'vector': 'time',
                          'start': 0, 'stop': stop_ns * 1e-9}],
             'required_samples': samples}
    for marker in ('__VIN__', '__VCCD__', '__BIT_SOURCES__', '__RESET_SOURCE__', '__HOLD_SOURCE__',
                   '__CONTROL__'):
        if template.count(marker) != 1:
            raise ValueError('Missing or duplicate template marker: ' + marker)
    if inputs is None:
        level = format(vin, '.16g')
    else:
        # One adc_in level per acquisition cycle; it moves 2..7 ns after the
        # cycle starts, with reset and hold low. An optional per-cycle step moves
        # it again while hold is high and returns before hold falls.
        points = ['0 ' + format(levels[0], '.16g')]
        on_ns, off_ns, steps = input_step if input_step else (0, 0, [0] * len(levels))
        for index in range(len(levels)):
            base = 500 * index
            if index:
                points += [f'{base + 2}n ' + format(levels[index - 1], '.16g'),
                           f'{base + 7}n ' + format(levels[index], '.16g')]
            if steps[index]:
                moved = levels[index] + steps[index]
                if not 0 < moved < 3.3:
                    raise ValueError('Input step outside reference range')
                points += [f'{base + on_ns}n ' + format(levels[index], '.16g'),
                           f'{base + on_ns + 5}n ' + format(moved, '.16g'),
                           f'{base + off_ns}n ' + format(moved, '.16g'),
                           f'{base + off_ns + 5}n ' + format(levels[index], '.16g')]
        level = 'PWL(' + ' '.join(points) + ')'
    result = template.replace('__VIN__', level)
    result = result.replace('__VCCD__', high)
    result = result.replace('__BIT_SOURCES__', '\n'.join(sources))
    result = result.replace('__RESET_SOURCE__', 'V6 rst GND PWL(' + ' '.join(reset) + ')')
    result = result.replace('__HOLD_SOURCE__', 'V9 hold GND PWL(' + ' '.join(hold) + ')')
    result = result.replace('__CONTROL__', '\n'.join(control))
    if len(_MODEL_LIBRARY_LINE.findall(result)) != 1:
        raise ValueError('Template must contain exactly one tt model-library line')
    if lib_section != NOMINAL_LIB_SECTION:
        result = _MODEL_LIBRARY_LINE.sub(lambda m: m.group(1) + ' ' + lib_section, result)
    return result, stage


def evaluate(codes, values, qualify_endpoints):
    """Data validity is an error; a completed nonfunctional circuit is a fail."""
    if len(codes) != len(values) or len(set(codes)) != len(codes):
        raise ValueError('Incomplete or duplicate scan schedule')
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Nonfinite comparator sample')
    pairs = sorted(zip(codes, values))
    states = [voltage > 0.9 for _, voltage in pairs]
    issues = []
    if any(not -0.5 <= voltage <= 2.5 for _, voltage in pairs):
        issues.append('comparator sample outside [-0.5,2.5] V')
    if qualify_endpoints:
        if pairs[0][0] != 0 or pairs[-1][0] != 4095:
            raise ValueError('Coarse scan must include both full-scale endpoints')
        if not 1.26 <= pairs[0][1] <= 2.5:
            issues.append('code 0 is not a qualified high')
        if not -0.5 <= pairs[-1][1] <= 0.54:
            issues.append('code 4095 is not a qualified low')
    inversions = sum(not a and b for a, b in zip(states, states[1:]))
    if inversions:
        issues.append('logical low-to-high backtracking in ascending code order')
    if not states[0] or states[-1]:
        issues.append('decision boundary not bracketed by this stage')
    bracket = None
    if not issues:
        first_low = states.index(False)
        bracket = [pairs[first_low - 1][0], pairs[first_low][0]]
    return {'passed': not issues, 'issues': issues, 'bracket': bracket,
            'inversions': inversions, 'codes': list(codes), 'samples_v': list(values)}


def summarize(cases, fractions):
    required = {(i, d) for i in range(len(fractions)) for d in ('up', 'down')}
    actual = [(x['input_index'], x['direction']) for x in cases]
    if len(actual) != len(set(actual)) or set(actual) != required:
        raise ValueError('Missing or duplicate input/direction result')
    passed = all(c['functional_passed'] for c in cases)
    boundaries = {}
    errors = []
    for case in cases:
        if not case['functional_passed']:
            continue
        lo, hi = case['bracket']
        if hi - lo != 1:
            raise ValueError('Final boundary was not measured at 1 LSB resolution')
        i = case['input_index']
        midpoint = (lo + hi) / 2
        boundaries[i, case['direction']] = midpoint
        errors.append(abs(midpoint - 4096 * fractions[i]))
    ordered = True
    if passed:
        ordered = all(max(boundaries[i, d] for d in ('up', 'down')) <
                      min(boundaries[i + 1, d] for d in ('up', 'down'))
                      for i in range(len(fractions) - 1))
    output = {'adc_multi_boundary.function_pass': int(passed and ordered),
              'adc_multi_boundary.cross_input_order_pass': int(passed and ordered),
              'adc_multi_boundary.case_count': len(cases)}
    if passed:
        output['adc_multi_boundary.boundary_error_max_lsb'] = max(errors)
        output['adc_multi_boundary.direction_spread_max_lsb'] = max(
            abs(boundaries[i, 'up'] - boundaries[i, 'down']) for i in range(len(fractions)))
        for i in range(len(fractions)):
            for direction in ('up', 'down'):
                output[f'adc_multi_boundary.p{i}_{direction}_boundary_lsb'] = boundaries[i, direction]
    return output


def summarize_digital_supply(corners, nominal, spec):
    """Digital-supply rejection: corner boundaries must track the nominal ones.

    `corners` are completed corner case records, `nominal` the summarize()
    output for the 22 nominal cases and `spec` the frozen contract entry.
    A corner functional failure, or a corner boundary farther than the frozen
    shift limit from the same input/direction nominal boundary, is a completed
    functional failure of this gate; it is never converted into a metric.
    """
    expected = [(c['name'], c['input_index'], c['direction'], c['digital_v']) for c in spec['cases']]
    actual = [(x['corner'], x['input_index'], x['direction'], x['digital_supply_v']) for x in corners]
    if sorted(actual) != sorted(expected) or len(set(actual)) != len(actual):
        raise ValueError('Missing or duplicate digital-supply corner result')
    limit = spec['max_shift_lsb']
    prefix = 'adc_multi_boundary.'
    output = {prefix + 'digital_supply_case_count': len(corners)}
    ok = nominal[prefix + 'function_pass'] == 1
    shifts = []
    for case in sorted(corners, key=lambda x: x['corner']):
        if not case['functional_passed']:
            ok = False
            continue
        lo, hi = case['bracket']
        if hi - lo != 1:
            raise ValueError('Corner boundary was not measured at 1 LSB resolution')
        midpoint = (lo + hi) / 2
        output[f"{prefix}{case['corner']}_boundary_lsb"] = midpoint
        key = f"{prefix}p{case['input_index']}_{case['direction']}_boundary_lsb"
        if key in nominal:
            shift = abs(midpoint - nominal[key])
            shifts.append(shift)
            ok = ok and shift <= limit
    if shifts and len(shifts) == len(corners):
        output[prefix + 'digital_supply_shift_max_lsb'] = max(shifts)
    output[prefix + 'digital_supply_pass'] = int(ok and len(shifts) == len(corners))
    return output


def estimated_level(code, fractions, nominal):
    """adc_in level (LSB) interpolated from the nominal increasing-code boundaries."""
    prefix = 'adc_multi_boundary.'
    points = [(0.0, 0.0)] + [(nominal[f'{prefix}p{i}_up_boundary_lsb'], 4096 * f)
                             for i, f in enumerate(fractions)] + [(4095.0, 4095.0)]
    for (b0, v0), (b1, v1) in zip(points, points[1:]):
        if b0 <= code <= b1:
            return v0 + (v1 - v0) * (code - b0) / (b1 - b0)
    raise ValueError('Carry code outside the measured boundary span')


def next_carry_stage(state, rounds, number):
    """Return (codes, levels_lsb) of one chain stage; state maps carry -> search record."""
    if number < rounds:
        rows = [(carry - 1, 0.5 * (item['low'] + item['high'])) for carry, item in state.items()]
    else:
        rows = [row for carry, item in state.items()
                for row in ((carry - 1, item['low']), (carry, item['low']))]
    rows.sort()
    return [row[0] for row in rows], [row[1] for row in rows]


def update_carry_stage(state, rounds, number, codes, levels, values):
    """Apply one completed stage: a bisection round, or the same-level final check."""
    observed = dict(zip(codes, zip(levels, values)))
    for carry, item in state.items():
        level, value = observed[carry - 1]
        if number < rounds:
            if value > 0.9:
                item['high'], item['seen_high'] = level, True
            else:
                item['low'], item['seen_low'] = level, True
        else:
            item['previous_code_v'], item['carry_code_v'] = value, observed[carry][1]
            item['inverted'] = value <= 0.9 and observed[carry][1] > 0.9
            item['bracketed'] = item['seen_low'] and item['seen_high']


def summarize_carries(records, nominal, spec):
    """Monotonic forced-code response across the private carries of each bit level.

    For one carry c, a bisection on adc_in finds where code c-1 turns high, starting
    from the level interpolated between this candidate's own nominal boundaries.
    One final deck then applies codes c-1 and c at the highest level where code c-1
    was seen low; code c-1 low with code c high at one input is the same backtracking
    the boundary search rejects. A level the bisection never brackets also fails.
    Bit weights superpose in a charge DAC, so each level's carries represent the rest.
    Code 2048 is not probed: it equals the preload, so its cycle has no tested-code
    edge, and the live oracle family itself inverts there (preload memory, 3-7 LSB).
    """
    prefix = 'adc_multi_boundary.'
    declared = sorted(carry for chain in spec['chains'] for carry in chain)
    output = {prefix + 'code_monotonic_case_count': len(declared)}
    if nominal[prefix + 'function_pass'] != 1:
        output[prefix + 'code_monotonic_pass'] = 0
        return output
    state = {int(carry): item for record in records for carry, item in record['carries'].items()}
    if sorted(state) != declared or any('inverted' not in item for item in state.values()):
        raise ValueError('Missing or duplicate carry-monotonicity result')
    inverted = sorted(carry for carry, item in state.items() if item['inverted'])
    unbracketed = sorted(carry for carry, item in state.items() if not item['bracketed'])
    output[prefix + 'code_monotonic_inversion_count'] = len(inverted)
    output[prefix + 'code_monotonic_unbracketed_count'] = len(unbracketed)
    output[prefix + 'code_monotonic_pass'] = int(not inverted and not unbracketed)
    return output


def hold_cycles(fractions, nominal, spec):
    """Return (step index, code, adc_in level, step) of every cycle of the hold deck.

    adc_in moves after adc_hold has risen and before reset falls, and returns before
    the hold falls again, so a sampled input must not see it. Each private step
    repeats the codes around this candidate's own nominal boundary of that input.
    """
    rows = []
    for index, step in sorted(enumerate(spec['steps']), key=lambda item: (item[1]['input_index'], item[0])):
        i = step['input_index']
        last_high = int(nominal[f'adc_multi_boundary.p{i}_up_boundary_lsb'] - 0.5)
        for code in range(max(0, last_high - spec['codes_below']), min(4095, last_high + spec['codes_above']) + 1):
            rows.append((index, code, 3.3 * fractions[i], step['dv']))
    return rows


def summarize_hold(rows, values, nominal, spec):
    """Largest boundary movement caused by the input step; a boundary outside the deck's
    code window is reported as the declared out-of-window value, a functional failure."""
    prefix = 'adc_multi_boundary.'
    outside = spec['out_of_window_shift_lsb']
    if nominal[prefix + 'function_pass'] != 1:
        return {prefix + 'hold_shift_lsb': outside}
    worst = 0.0
    for index, step in enumerate(spec['steps']):
        states = sorted((row[1], value > 0.9) for row, value in zip(rows, values) if row[0] == index)
        flags = [state for _, state in states]
        if not flags or not flags[0] or flags[-1] or sum(a != b for a, b in zip(flags, flags[1:])) != 1:
            worst = max(worst, outside)
            continue
        first_low = flags.index(False)
        moved = (states[first_low - 1][0] + states[first_low][0]) / 2
        worst = max(worst, abs(moved - nominal[f"{prefix}p{step['input_index']}_up_boundary_lsb"]))
    return {prefix + 'hold_shift_lsb': worst}


def summarize_process_corners(corners, nominal, spec):
    """Process-corner robustness at the declared global FET and R/C corners.

    `corners` are completed process-corner case records, `nominal` the
    summarize() output for the 22 nominal cases and `spec` the frozen contract
    entry. Every corner case must pass its stage predicates and reach a 1 LSB
    bracket, the corner boundaries of one library section must increase
    strictly with input, and each must stay within the frozen limit of the same
    input's nominal increasing-direction boundary. A corner functional failure
    or a finite out-of-window shift is a completed functional failure of this
    gate; missing or incomplete corner data are acquisition errors.
    """
    expected = [(c['name'], c['input_index'], c['direction'], c['lib_section']) for c in spec['cases']]
    actual = [(x['corner'], x['input_index'], x['direction'], x['lib_section']) for x in corners]
    if sorted(actual) != sorted(expected) or len(set(actual)) != len(actual):
        raise ValueError('Missing or duplicate process-corner result')
    limit = spec['max_shift_lsb']
    prefix = 'adc_multi_boundary.'
    output = {prefix + 'process_corner_case_count': len(corners)}
    ok = nominal[prefix + 'function_pass'] == 1
    shifts = []
    sections = {}
    for case in sorted(corners, key=lambda x: x['corner']):
        if not case['functional_passed']:
            ok = False
            continue
        lo, hi = case['bracket']
        if hi - lo != 1:
            raise ValueError('Process-corner boundary was not measured at 1 LSB resolution')
        midpoint = (lo + hi) / 2
        output[f"{prefix}{case['corner']}_boundary_lsb"] = midpoint
        sections.setdefault(case['lib_section'], []).append((case['input_index'], midpoint))
        key = f"{prefix}p{case['input_index']}_{case['direction']}_boundary_lsb"
        if key in nominal:
            shift = abs(midpoint - nominal[key])
            shifts.append(shift)
            ok = ok and shift <= limit
    for points in sections.values():
        points.sort()
        ok = ok and all(a[1] < b[1] for a, b in zip(points, points[1:]))
    if shifts and len(shifts) == len(corners):
        output[prefix + 'process_corner_shift_max_lsb'] = max(shifts)
    output[prefix + 'process_corner_pass'] = int(ok and len(shifts) == len(corners))
    return output
