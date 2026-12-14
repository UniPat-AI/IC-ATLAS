"""Bind lossless native X/R/C ordering to immutable extraction evidence.

The historical serializer only accepts one flat native numeric SKY130 X/R/C
subcircuit. It does not simplify a network or change solver settings. Original
PEX, physical-port evidence and their hashes remain unchanged; the derived
interface records the complete original proof and the typed transform.
"""
import copy
import hashlib
import json
from pathlib import Path
import re

from canonical_flat_pex import canonical, parse


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def order_native_pex(source, destination, *, native_ext=None, qualification=None):
    """Order an actual extraction, retaining a hash-bound native proof lineage.

    Explicit evidence paths support offline replay of archived native files;
    production uses the extractor's actual raw-ext path and published guard.
    Physical port spelling is retained in the mapping; SPICE exported symbols
    are case folded exactly as in the historical serialization.
    """
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError('Ordering must not replace the native source')
    proof_path = Path(str(source) + '.interface.json')
    proof_bytes = proof_path.read_bytes()
    proof = json.loads(proof_bytes)
    if (proof.get('schema') != 'ams.spec-gds.native-interface-map.v1'
            or proof.get('circuit_modified') is not False or 'derivation' in proof
            or proof.get('extracted_spice_sha256') != sha(source)):
        raise ValueError('Ordering requires the matching original native interface proof')
    ext = Path(native_ext) if native_ext is not None else Path(proof['native_ext'])
    guard = Path(qualification) if qualification is not None else Path(str(source) + '.physical_ports.json')
    if sha(ext) != proof['native_ext_sha256'] or sha(guard) != proof['qualification_sha256']:
        raise ValueError('Native physical evidence does not match its extraction proof')
    source_bytes = source.read_bytes()
    original = source_bytes.decode('utf-8')
    result, invariants = canonical(original)
    # The historical parser audits elements and headers. Also check the exact
    # end directive here rather than accepting an unknown .ends-prefixed word.
    logical = re.sub(r'\n[ \t]*\+[ \t]*', ' ', original)
    meaningful = [row.strip() for row in logical.splitlines()
                  if row.strip() and not row.lstrip().startswith('*')]
    first, last = meaningful[0].split(), meaningful[-1].split()
    if (first[0].casefold() != '.subckt' or last[0].casefold() != '.ends'
            or len(last) > 2 or len(last) == 2 and last[1].casefold() != first[1].casefold()):
        raise ValueError('Native flat subcircuit end does not match its header')
    declared = list(proof['declared_ports'])
    exported = list(proof['exported_ports'])
    physical_map = dict(proof['physical_to_exported'])
    if (len({p.casefold() for p in exported}) != len(exported)
            or set(first[2:]) != set(exported) or len(first[2:]) != len(exported)
            or set(physical_map) != set(declared)
            or set(physical_map.values()) != set(exported)):
        raise ValueError('Native header and physical interface proof disagree')
    if parse(original) != parse(result):
        raise ValueError('Ordering changed the typed header or X/R/C element multiset')
    if source.read_bytes() != source_bytes or proof_path.read_bytes() != proof_bytes:
        raise ValueError('Native source or proof changed during ordering')
    destination.write_text(result)
    transform = {
        'schema': 'ams.spec-gds.typed-native-order-transform.v1',
        'source_native_pex_sha256': hashlib.sha256(source_bytes).hexdigest(),
        'output_canonical_sha256': sha(destination),
        'helper_sha256': sha(Path(__file__).with_name('canonical_flat_pex.py')),
        'lineage_helper_sha256': sha(__file__),
        'source_native_interface_proof_sha256': hashlib.sha256(proof_bytes).hexdigest(),
        'source_native_ext_sha256': sha(ext),
        'source_native_port_qualification_sha256': sha(guard),
        'typed_invariants': invariants,
        'source_file_unchanged': source.read_bytes() == source_bytes,
        'source_native_interface_proof_unchanged': proof_path.read_bytes() == proof_bytes,
        'exact_parse_header_and_element_counter_equal': True,
        'formal_port_order_preserved_case_insensitively': parse(original)[0] == parse(result)[0],
        'permitted_serialization_changes': [
            'element row order', 'element identifiers', 'numeric parameter order',
            'plain numeric R/C endpoint orientation', 'case-insensitive symbol spelling',
            'inert native FLOATING annotations removed'],
        'connectivity_models_numeric_values_parasitics_or_ordered_X_terminals_changed': False,
        'solver_settings_or_stimuli_changed': False,
    }
    transform_path = Path(str(destination) + '.transform.actual.json')
    write_json(transform_path, transform)
    derived = copy.deepcopy(proof)
    derived['extracted_spice'] = str(destination)
    derived['extracted_spice_sha256'] = sha(destination)
    derived['exported_ports'] = [p.casefold() for p in exported]
    derived['physical_to_exported'] = {p: rep.casefold() for p, rep in physical_map.items()}
    derived['derivation'] = {
        'schema': 'ams.spec-gds.derived-native-interface.v1',
        'source_native_interface_proof': proof,
        'source_native_interface_proof_sha256': hashlib.sha256(proof_bytes).hexdigest(),
        'typed_transform': transform,
        'typed_transform_sha256': sha(transform_path),
    }
    interface_path = Path(str(destination) + '.interface.json')
    write_json(interface_path, derived)
    return {
        'schema': 'ams.spec-gds.native-ordering.v1',
        'purpose': 'deterministic reproducible native PEX serialization',
        'applied_equally_to_candidate_and_live_oracle': True,
        'native_source_sha256': transform['source_native_pex_sha256'],
        'canonical_sha256': sha(destination),
        'transform_sha256': sha(transform_path),
        'derived_interface_sha256': sha(interface_path),
        'typed_transform': transform,
    }
