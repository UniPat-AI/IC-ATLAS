"""Validate a released mechanical transport without retaining authoring source files."""
import hashlib
import importlib.util
import json
from pathlib import Path

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def checked(ref):
    path = Path(ref['path']).resolve(strict=True)
    if sha(path) != ref['sha256']:
        raise ValueError('released transport artifact changed')
    return path

def verify_profile_projection(receipt_ref):
    release = json.loads(checked(receipt_ref).read_text())
    if release.get('format') != 'chip-official-nangate-scoring-release-v1':
        raise ValueError('trusted transport release required')
    root = checked(receipt_ref).parent.parent
    profile_ref, interface_ref = release['transport_profile'], release['interface']
    profile_path, interface_path = root / profile_ref['path'], root / interface_ref['path']
    if sha(profile_path) != profile_ref['sha256'] or sha(interface_path) != interface_ref['sha256']:
        raise ValueError('released profile/interface identity differs')
    profile, interface = json.loads(profile_path.read_text()), json.loads(interface_path.read_text())
    if (profile.get('format') != 'chip-typed-static-cycle-transport-profile-v2'
            or profile['interface']['sha256'] != interface_ref['sha256']
            or profile['input_port_order'] != list(interface['inputs'])
            or profile['output_port_order'] != list(interface['outputs'])
            or profile['input_format_order'] != [n for n in interface['inputs'] if n != profile['clock_port']]):
        raise ValueError('released transport order/schema differs')
    return {'qualified': True, 'profile_semantics_changed': False,
            'compiled_protocol_sha256': release['compiled_protocol_sha256'],
            'authoring_proof_sha256': release['authoring_seal_sha256']}
