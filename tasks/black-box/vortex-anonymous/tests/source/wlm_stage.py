"""wlm_stage.py: post-grading stage for the 2026-11-25 PPA rule (wire load + hold gate). Runs inside the verifier
container after the original grader has written /logs/verifier, using the grader's own artifacts and OpenSTA.

Rule (owner, 2026-11-25): timing and power use the Liberty wire-load model (set_wire_load_model) on top of the original
constraints; the hold check uses ideal clocks with the same wire load and constraints; any endpoint with negative hold
slack sets the PPA score to 0, so a fully functional design gets 0.5. Otherwise reward = 0.5 + 0.5 / prod(c/r) over
power, area and delay, against the wire-load metrics of the (hold-clean) oracle in /tests/wlm-stage.json.

F < 1: the original reward (0.5 F, PPA skipped) is kept. F = 1: before any new number is used, the stage checks that the
original reward follows from the original metrics, that the unchanged timing script reproduces the stored setup result
and that every unchanged power script reproduces its stored window power. A failed check removes reward.txt and exits 1.
"""
import argparse, gzip, json, math, os, re, shutil, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KEYS = ('power', 'area', 'delay')
RESULT_NAMES = ('native-power.json', 'power.json', 'power-result.json')
SKIP = ('/header/', '/sensitivity/', '/cases/', '/cache/', '/snapshot/', '/wlm-stage/')
TAIL = '} err]} {puts stderr "PPA_ERROR: $err"; exit 2}'
HOLD = r'''set hold_paths [find_timing_paths -path_delay min -group_path_count 100000000 -endpoint_path_count 1 -slack_max 0.0]
set hf [open hold.tsv w]
foreach hp $hold_paths {
 set ep [get_property $hp endpoint]
 set cell port
 if {![catch {set inst [get_cells -quiet -of_objects $ep]}] && [llength $inst]} {
  if {[catch {set cell [get_property [lindex $inst 0] ref_name]}]} {set cell ?}
 }
 puts $hf "hold_violation\t[get_property $hp slack]\t[get_full_name $ep]\t$cell\t[get_full_name [get_property $hp startpoint]]"
}
foreach hp [find_timing_paths -path_delay min -group_path_count 1 -endpoint_path_count 1] {
 puts $hf "hold_group_worst\t[get_property $hp slack]\t[get_full_name [get_property $hp endpoint]]"
}
close $hf
'''


class StageError(Exception):
    pass


def close(a, b, tol):
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-300)


def with_wlm(text, model):
    lines = text.splitlines(keepends=True)
    hits = [i for i, l in enumerate(lines) if re.match(r'\s*link_design\s', l)]
    if len(hits) != 1:
        raise StageError('expected exactly one link_design')
    lines.insert(hits[0] + 1, f'set_wire_load_model -name "{model}"\n')
    return ''.join(lines)


def max_q(tsv):
    worst = {}
    for row in tsv.splitlines():
        f = row.split('\t')
        if f[0] == 'timed_path':
            name, period, slack = f[1], float(f[2]), float(f[3])
            prev = worst.get(name)
            worst[name] = (min(prev[0], slack) if prev else slack), period
    return max((max(0.0, 1 - s / p) for s, p in worst.values()), default=0.0)


def report_total(text):
    if 'POWER_REPORT_BEGIN' not in text:
        raise StageError('power report missing')
    body = text.split('POWER_REPORT_BEGIN', 1)[1].split('POWER_REPORT_END', 1)[0]
    rows = [l.split() for l in body.splitlines() if l.strip().startswith('Total')]
    return float(rows[0][4])


def original(logs, family, tests):
    """(F, candidate metrics, reference metrics, original reward) as consumed by the original scorer."""
    reward = float((logs / 'reward.txt').read_text())
    if family == 'harbor_entry':
        h = json.loads((logs / 'harbor-entry.json').read_text())
        f = h.get('functional_score')
        si = h.get('scoring_inputs') or {}
        if f != 1:
            return f, None, None, reward
        return f, {k: si['candidate_metrics'][k] for k in KEYS}, {k: si['reference_metrics'][k] for k in KEYS}, reward
    rep = json.loads((logs / 'report.json').read_text())
    f = rep.get('functional_score')
    if f != 1:
        return f, None, None, reward
    ref = json.loads((tests / 'compute/reference-metrics.json').read_text())
    return f, {k: rep['metrics'][k] for k in KEYS}, {k: ref[k] for k in KEYS}, reward


def run_sta(sta, workdir, script, timeout):
    p = subprocess.run([sta, '-no_init', '-exit', script], cwd=workdir, capture_output=True, text=True, timeout=timeout)
    (Path(workdir) / 'stage-run.log').write_text(p.stdout + '\n--- stderr ---\n' + p.stderr)
    if p.returncode != 0 or 'PPA_ERROR' in p.stderr:
        raise StageError(f'{workdir}: sta exit {p.returncode}: {p.stderr[-300:]}')
    return p.stdout


def stage(logs, tests, out, cfg):
    family, model, sta = cfg['family'], cfg['wire_load_model'], cfg['sta']
    f, c, r_old, reward_old = original(logs, family, tests)
    rep = {'format': 'chip-wlm-hold-stage-v1', 'rule': cfg['rule'], 'functional_score': f, 'original_reward': reward_old}
    if f != 1:
        rep.update(status='functional_incomplete_kept', reward=reward_old)
        return rep, reward_old
    if not close(0.5 + 0.5 / math.prod(c[k] / r_old[k] for k in KEYS), reward_old, 1e-12):
        raise StageError('original reward does not follow from the original metrics')
    tcls = [p for p in logs.rglob('measure.tcl') if not any(s in str(p) for s in SKIP)]
    timing = [p for p in tcls if 'timed_path' in p.read_text(errors='replace')]
    power = sorted(p for p in tcls if 'report_power' in p.read_text(errors='replace'))
    if len(timing) != 1 or not power:
        raise StageError(f'artifact layout: {len(timing)} timing scripts, {len(power)} power scripts')
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    jobs, windows = {}, []
    tdir, ttext = timing[0].parent, timing[0].read_text()
    if ttext.count(TAIL) != 1:
        raise StageError('unexpected timing script tail')
    hold_text = re.sub(r'^\s*set_propagated_clock\b.*$', '', with_wlm(ttext, model), flags=re.M).replace(TAIL, HOLD + TAIL)
    for name, text in (('timing-base', ttext), ('timing-wlm', with_wlm(ttext, model)), ('hold', hold_text)):
        shutil.copytree(tdir, out / name, ignore=shutil.ignore_patterns('*.log', 'sta.tsv', 'constraints.sdc', 'hold.tsv', '*.json'))
        (out / name / 'measure.tcl').write_text(text); jobs[name] = out / name
    for i, tcl in enumerate(power):
        res = next((q for d in (tcl.parent, tcl.parent.parent, tcl.parent.parent.parent) for q in (d / n for n in RESULT_NAMES) if q.exists()), None)
        if res is None:
            raise StageError(f'no window result next to {tcl}')
        stored = json.loads(res.read_text()); text = tcl.read_text()
        vcd = re.search(r'read_vcd\s.*?"([^"]+)"\s*$', text, re.M).group(1)
        for name in (f'power-{i}-base', f'power-{i}-wlm'):
            (out / name).mkdir()
            t = text
            if not Path(vcd).exists() and Path(vcd + '.gz').exists():
                local = out / name / 'window.vcd'
                with gzip.open(vcd + '.gz', 'rb') as src, local.open('wb') as dst: shutil.copyfileobj(src, dst)
                t = t.replace(f'"{vcd}"', f'"{local}"')
            (out / name / 'measure.tcl').write_text(with_wlm(t, model) if name.endswith('wlm') else t); jobs[name] = out / name
        windows.append({'script': str(tcl.relative_to(logs)), 'duration_ns': stored['vcd']['duration_ns'], 'stored_total_w': stored['power']['total_w']})
    workers = max(1, min(len(jobs), cfg.get('max_parallel', 8), os.cpu_count() or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = dict(zip(jobs, pool.map(lambda n: run_sta(sta, jobs[n], 'measure.tcl', cfg['sta_timeout_sec']), jobs)))
    q_orig, q_base, q_wlm = max_q((tdir / 'sta.tsv').read_text()), max_q((out / 'timing-base/sta.tsv').read_text()), max_q((out / 'timing-wlm/sta.tsv').read_text())
    if q_base != q_orig:
        raise StageError(f'timing control {q_base} differs from the stored setup result {q_orig}')
    for i, w in enumerate(windows):
        w['base_total_w'], w['wlm_total_w'] = report_total(outputs[f'power-{i}-base']), report_total(outputs[f'power-{i}-wlm'])
        if not close(w['base_total_w'], w['stored_total_w'], 1e-12):
            raise StageError(f"power control {w['base_total_w']} differs from stored {w['stored_total_w']} ({w['script']})")
    T = sum(w['duration_ns'] for w in windows)
    p_orig = sum(w['stored_total_w'] * w['duration_ns'] for w in windows) / T
    if not close(p_orig, c['power'], 1e-9):
        raise StageError(f'rebuilt power {p_orig} differs from the scored power {c["power"]}')
    p_wlm = sum(w['wlm_total_w'] * w['duration_ns'] for w in windows) / T
    rows = [l.split('\t') for l in (out / 'hold/hold.tsv').read_text().splitlines()]
    viol = sorted(([float(x[1]), x[2], x[3], x[4]] for x in rows if x[0] == 'hold_violation' and float(x[1]) < 0), key=lambda v: v[0])
    worst = min((float(x[1]) for x in rows if x[0] == 'hold_group_worst'), default=None)
    cw = {'area': c['area'], 'delay': c['delay'] * q_wlm / q_base if q_base > 0 else c['delay'], 'power': p_wlm}
    r = cfg['reference_metrics']
    cost = math.prod(cw[k] / r[k] for k in KEYS)
    if viol:
        reward, ppa = 0.5, 'hold_violation_ppa_zero'
    else:
        reward, ppa = 0.5 + 0.5 / cost, 'measured'
    rep.update(status='graded', ppa_status=ppa, reward=reward, candidate_metrics_wlm=cw, reference_metrics_wlm=r, cost_ratio=cost,
               candidate_metrics_original=c, max_q={'stored': q_orig, 'control': q_base, 'wire_load': q_wlm}, windows=windows,
               hold={'violating_endpoints': len(viol), 'worst_slack_ns': worst, 'first_violations': viol[:50]},
               wire_load_model=model, controls_reproduced=True)
    return rep, reward


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--logs', default='/logs/verifier'); ap.add_argument('--tests', default='/tests')
    ap.add_argument('--out', default=None); ap.add_argument('--no-write-reward', action='store_true')
    a = ap.parse_args()
    logs, tests = Path(a.logs), Path(a.tests); out = Path(a.out) if a.out else logs / 'wlm-stage'
    cfg = json.loads((tests / 'wlm-stage.json').read_text()); started = time.monotonic()
    report_path = (out.parent if a.out else logs) / 'wlm-stage.json'
    try:
        rep, reward = stage(logs, tests, out, cfg)
    except Exception as e:
        report_path.write_text(json.dumps({'format': 'chip-wlm-hold-stage-v1', 'status': 'stage_error', 'error': f'{type(e).__name__}: {e}'}, indent=1) + '\n')
        if not a.no_write_reward:
            (logs / 'reward.txt').unlink(missing_ok=True)
        print(f'WLM_STAGE_ERROR {type(e).__name__}: {e}', flush=True)
        return 1
    rep['seconds'] = round(time.monotonic() - started, 1)
    report_path.write_text(json.dumps(rep, indent=1) + '\n')
    if not a.no_write_reward:
        (logs / 'reward.txt').write_text(f'{reward}\n')
    print(json.dumps({k: rep.get(k) for k in ('status', 'ppa_status', 'original_reward', 'reward')}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
