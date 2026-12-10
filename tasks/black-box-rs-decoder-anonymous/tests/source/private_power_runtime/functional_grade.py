"""Run the fixed-netlist functional component and attach its private registry."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
import traceback

sys.dont_write_bytecode = True
sys.path[:0] = ['/F-inputs/runtime']
import netlist_verify
import verify
import rs_auxiliary
from safe_snapshot import CandidateError


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path)}


def save(path, value):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--submission', default='/app/submission')
    parser.add_argument('--work', default='/logs/verifier/functional')
    parser.add_argument('--output', default='/logs/verifier/functional-report.json')
    args = parser.parse_args()
    work, output = Path(args.work), Path(args.output)
    try:
        if work.exists() or output.exists():
            raise RuntimeError('fresh functional work and report required')
        verify.GRADER = Path('/corpus')
        profile = json.loads(Path('/opt/grader/configs/netlist-profile.json').read_text())
        registry = json.loads(Path('/metadata/functional-workload-evidence.json').read_text())
        entry = json.loads(Path('/tests/entry.json').read_text())
        corpus = json.loads((verify.GRADER / 'cases.json').read_text())
        fixed_ids = entry['case_ids']
        if (entry['expected_cases'] != len(fixed_ids) or len(fixed_ids) != len(set(fixed_ids))
                or registry['case_count'] != len(fixed_ids)
                or registry['expected_case_ids'] != fixed_ids
                or [row['id'] for row in corpus['cases']] + [rs_auxiliary.CASE_ID] != fixed_ids):
            raise RuntimeError('trusted functional denominator differs across entry/registry/corpus')
        # Only the fixed count changes; pinned comparison and replay code remain exact.
        verify.EXPECTED_CASES = len(corpus['cases'])
        cases = verify.load_cases()
        expected = [case['id'] for case in cases]
        try:
            report = netlist_verify.grade(Path(args.submission), work, profile)
        except CandidateError as error:
            report = verify.rejected(cases, str(error))
            report['F'] = 0.0
        if report.get('status') == 'graded':
            rows = report['cases']
            if (len(rows) != len(expected) or {row['name'] for row in rows} != set(expected)
                    or any(row.get('evaluated') is not True for row in rows)):
                raise RuntimeError('functional runtime did not evaluate the complete fixed denominator')
        auxiliary = rs_auxiliary.run(report, work/'asynchronous-reset', profile)
        report['cases'].append(auxiliary)
        report['passed'] = sum(row['passed'] for row in report['cases'])
        report['total'] = len(fixed_ids)
        report['F'] = report['score'] = report['passed']/len(fixed_ids)
        output.parent.mkdir(parents=True, exist_ok=True)
        raw_path = output.with_name('functional-component-raw.json')
        save(raw_path, report)
        report['source_functional_component'] = ref(raw_path)
        if report.get('F') == 1:
            case_by_id = {case['id']: case for case in cases}
            case_by_id[rs_auxiliary.CASE_ID] = {'cycles':rs_auxiliary.metadata()['rows']}
            enriched = []
            for row in report['cases']:
                trace = Path(row['output_trace_path'])
                if sha(trace) != row['output_trace_sha256']:
                    raise RuntimeError('actual output trace changed after comparison')
                with trace.open('rb') as stream:
                    samples = sum(1 for _ in stream)
                if samples != case_by_id[row['name']]['cycles']:
                    raise RuntimeError('actual output sample count differs from compared input')
                enriched.append(dict(row, samples=samples))
            report['cases'] = enriched
            report.update(report['ppa_fields'])
            report['ppa_functional_workload_evidence_sha256'] = sha('/metadata/functional-workload-evidence.json')
            full = {
                'format': 'chip-direct-netlist-full-functional-v1',
                'binding_sha256': sha(report['functional_binding_path']),
                'F': 1.0,
                'case_results': {row['name']: row for row in enriched},
                'cases': enriched,
                'source_functional_component': ref(raw_path),
                'ppa_functional_workload_evidence_sha256': report['ppa_functional_workload_evidence_sha256'],
            }
            save(work / 'full-functional.json', full)
        save(output, report)
        return 0
    except Exception as error:
        output.parent.mkdir(parents=True, exist_ok=True)
        failure = {'status': 'infrastructure_error', 'reward': None,
                   'error': repr(error), 'traceback': traceback.format_exc()}
        if not output.exists():
            save(output, failure)
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
