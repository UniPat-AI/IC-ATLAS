"""Private official UDP P-only initial estimate plus declared response-input determinization."""
import hashlib,json,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
_spec=importlib.util.spec_from_file_location('_official_state_estimate',HERE/'official_power_init.py')
_official=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_official)
RULE=_official.RULE
def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def derive(functional_v,cells_v,*,fill='0',seed=0):
 return _official.derive(functional_v,cells_v,fill=fill,seed=seed,catalog_path=HERE/'private-catalog.json')
def write(functional_v,cells_v,view_path,power_cells_path,receipt_path,*,fill='0',seed=0):
 return _official.write(functional_v,cells_v,view_path,power_cells_path,receipt_path,fill=fill,seed=seed,catalog_path=HERE/'private-catalog.json')
def verify(functional_v,cells_v,view_path,power_cells_path,receipt_path,*,fill='0',seed=0):
 return _official.verify(functional_v,cells_v,view_path,power_cells_path,receipt_path,fill=fill,seed=seed,catalog_path=HERE/'private-catalog.json')
def _fill(mode, seed, module, name):
    if mode in ('0', '1'):
        return mode
    if mode == 'random':
        digest = hashlib.sha256(('%d/%s/%s' % (seed, module, name)).encode()).digest()
        return '1' if digest[0] & 1 else '0'
    raise ValueError('unknown determinization fill')


STIMULUS_RULE = 'chip-power-only-storage-response-x-to-0-v1'
STIMULUS_FORMAT = 'chip-power-stimulus-determinization-v1'
STORAGE_FORMAT = 'chip-power-storage-response-inputs-v1'


def storage_columns(interface, storage_inputs):
    """Packed input-row character positions of the declared replayed external-storage response inputs."""
    offset, columns, seen = 0, [], set()
    for port in interface['ports']:
        if port['direction'] != 'input':
            continue
        if port['name'] in storage_inputs:
            columns.extend(range(offset, offset + port['width']))
            seen.add(port['name'])
        offset += port['width']
    if seen != set(storage_inputs) or len(seen) != len(storage_inputs):
        raise ValueError('declared storage response inputs must be distinct interface inputs')
    return columns, offset


def determinize_stimulus(stimulus, interface_path, storage_path, *, fill='0', seed=0):
    """Return (power_stimulus_bytes, receipt): power capture only, every x bit of the declared replayed
    external-storage response inputs becomes `fill`; z bits, every other bit, the row count and the timing are
    unchanged. fill '0' is the scoring rule; '1'/'random' are author sensitivity checks only."""
    interface = json.loads(Path(interface_path).read_text())
    storage = json.loads(Path(storage_path).read_text())
    if storage.get('format') != STORAGE_FORMAT or type(storage.get('inputs')) is not list:
        raise ValueError('storage response input declaration required')
    columns, width = storage_columns(interface, storage['inputs'])
    source = Path(stimulus).read_bytes()
    if not source.endswith(b'\n'):
        raise ValueError('stimulus rows require a final LF')
    rows = source[:-1].split(b'\n')
    out, determinized, z_kept, touched, other = [], 0, 0, [], 0
    column_set = set(columns)
    for index, row in enumerate(rows):
        if len(row) != width or row.strip(b'01xz'):
            raise ValueError('stimulus row differs from the interface width/alphabet')
        if b'x' in row or b'z' in row:
            chars = bytearray(row)
            count = 0
            for column in columns:
                if chars[column] == 0x78:
                    chars[column] = ord(_fill(fill, seed, 'storage-response', '%d/%d' % (index, column)))
                    count += 1
                elif chars[column] == 0x7a:
                    z_kept += 1
            other += sum(1 for i, c in enumerate(row) if c in (0x78, 0x7a) and i not in column_set)
            if count:
                determinized += count
                touched.append(index)
            row = bytes(chars)
        out.append(row)
    if other or z_kept:
        raise ValueError('unexplained non-storage unknown input or storage Z in P workload')
    view = b'\n'.join(out) + b'\n'
    receipt = {
        'format': STIMULUS_FORMAT, 'rule': STIMULUS_RULE, 'fill': fill, 'seed': seed if fill == 'random' else None,
        'scoring_rule_view': fill == '0',
        'source_stimulus_sha256': sha_bytes(source), 'power_stimulus_sha256': sha_bytes(view),
        'interface_sha256': sha_bytes(Path(interface_path).read_bytes()),
        'storage_declaration_sha256': sha_bytes(Path(storage_path).read_bytes()),
        'storage_response_inputs': list(storage['inputs']), 'storage_response_bits_per_row': len(columns),
        'rows': len(rows), 'determinized_bits': determinized, 'determinized_rows': len(touched),
        'first_determinized_row': touched[0] if touched else None,
        'last_determinized_row': touched[-1] if touched else None,
        'storage_z_bits_kept': z_kept, 'other_input_x_or_z_bits_kept': other,
        'applies_to': 'power capture stimulus only; functional replay, gold and F use the original stimulus',
    }
    return view, receipt


def write_stimulus(stimulus, interface_path, storage_path, out_path, receipt_path, *, fill='0', seed=0):
    view, receipt = determinize_stimulus(stimulus, interface_path, storage_path, fill=fill, seed=seed)
    Path(out_path).write_bytes(view)
    Path(receipt_path).write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return receipt


