"""Collect candidate-port observations separately from fixture-source energy."""
import json
from pathlib import Path
from port_audit import read_audit
from dut_power import power_summary


def collect(metadata, directory):
    metadata = json.loads(Path(metadata).read_text())
    result = []
    for phase in metadata['audit_phases']:
        binding = metadata['bindings'][phase['binding_index']]
        observation = read_audit(Path(directory) / phase['file'], binding, **phase['read_options'])
        power = power_summary(Path(directory) / phase['file'], binding, observation)
        result.append({'phase': phase['name'], 'binding': binding, 'observation': observation, 'DUT_positive_input_power': power})
    return {'schema': 'spec-gds-fixture-port-observation-v1', 'phases': result,
            'audit_scope': 'submitted_DUT_ports', 'loading_or_energy_limit_applied': False,
            'fixture_source_energy_is_separate': True}
