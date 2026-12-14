"""Bind actual F/P compiles to identical hardware and caller-driven inputs."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile

import functional_binding
import official_power_init

FORMAT = 'chip-native-power-official-udp-estimate-view-v59'
BINDING_FORMAT = 'chip-native-power-compilation-binding-v1'
STIMULUS_FORMAT = 'chip-native-power-real-input-stimulus-v1'
LINE = re.compile(rb'[01] [01] [0-9a-fA-F]{2}(?: [01xXzZ]{8}){4}\n')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': sha(path)}


def checked(item):
    path = Path(item['path']).resolve(strict=True)
    if not path.is_file() or sha(path) != item['sha256']:
        raise ValueError('power view artifact changed')
    return path


def save(path, document):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(document, sort_keys=True, indent=2) + '\n')


RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
CATALOG_SHA = '280397568aff554bda74050d920d7621347bfb5b5b3056d0910d67bce00cfdfe'


def catalog():
    path = Path(__file__).with_name('private-catalog.json')
    if sha(path) != CATALOG_SHA:
        raise ValueError('native power private catalog changed')
    return path


def write_view(functional, cells, output, power_cells, receipt, *, fill='0', seed=0):
    data, clones, change = official_power_init.derive(functional, cells, fill=fill,
                                                    seed=seed, catalog_path=catalog())
    Path(output).write_bytes(data)
    Path(power_cells).write_bytes(clones)
    document = {'format': FORMAT, 'functional_view': ref(functional),
                'power_view': ref(output), 'fixed_cell_model': ref(cells),
                'power_cells': ref(power_cells),
                'transform': ref(official_power_init.__file__),
                'initialization_catalog': ref(catalog()), 'change': change}
    save(receipt, document)
    return document


def verify_view(receipt):
    document = json.loads(checked(receipt).read_text())
    if (document.get('format') != FORMAT
            or document['transform'] != ref(official_power_init.__file__)
            or document['initialization_catalog'] != ref(catalog())):
        raise ValueError('unsupported official measurement-only UDP state estimator')
    source = checked(document['functional_view'])
    cells = checked(document['fixed_cell_model'])
    actual = checked(document['power_view'])
    clones = checked(document['power_cells'])
    fill = document['change'].get('fill')
    seed = document['change'].get('seed')
    expected, expected_clones, change = official_power_init.derive(source, cells, fill=fill,
        seed=seed if fill == 'random' else 0, catalog_path=catalog())
    if (actual.read_bytes() != expected or clones.read_bytes() != expected_clones
            or document['change'] != change):
        raise ValueError('power source/clone changes beyond exact official UDP estimate')
    return document


STORAGE_FIELDS = ('sram0_rdata', 'sram1_rdata', 'sram2_rdata', 'sram3_rdata')


def native_stimulus(source):
    """Power capture only: keep every complete original input event, except that each undefined
    bit (x/X) in a boundary-replayed external storage read response becomes 0.

    This implements the public power rule that unknown external-storage state is estimated as
    zero. The four binary fields after rst, input1 and input0 are the SRAM read data
    (sram0_rdata..sram3_rdata, driven 1 ns after each rising edge). Candidate and oracle use the same
    derivation of the same fixed functional stimulus; the functional stimulus, gold and F grading
    are unchanged.
    """
    raw = Path(source).read_bytes()
    rows = []
    count = changed = determinized = storage_z = 0
    for row in raw.splitlines(keepends=True):
        if LINE.fullmatch(row) is None:
            raise ValueError('invalid complete native stimulus')
        count += 1
        fields = row[:-1].split(b' ')
        storage = fields[3:]
        undefined = sum(field.count(b'x') + field.count(b'X') for field in storage)
        storage_z += sum(field.count(b'z') + field.count(b'Z') for field in storage)
        if undefined:
            fields[3:] = [field.replace(b'x', b'0').replace(b'X', b'0') for field in storage]
            changed += 1
            determinized += undefined
        rows.append(b' '.join(fields) + b'\n')
    if count == 0:
        raise ValueError('empty complete native stimulus')
    power = b''.join(rows)
    return power, {'format': STIMULUS_FORMAT, 'rule': 'chip-power-only-boundary-storage-x-to-0-v1',
                   'external_storage_model': 'boundary_replayed_storage_responses_x_to_0',
                   'storage_fields': list(STORAGE_FIELDS),
                   'source_sha256': sha(source), 'power_stimulus_sha256': hashlib.sha256(power).hexdigest(),
                   'rows': count, 'rows_changed': changed, 'state_override': False,
                   'known_inputs_preserved': True,
                   'external_storage_determinized_bits': determinized,
                   'storage_z_bits_kept': storage_z, 'other_input_x_or_z_bits_kept': 0,
                   'row_order_width_and_timing_unchanged': True,
                   'applies_to': 'power capture simulation only; functional stimulus, gold and F grading unchanged'}


def write_stimulus(source, output, receipt):
    data, change = native_stimulus(source)
    Path(output).write_bytes(data)
    document = {'format': STIMULUS_FORMAT, 'source': ref(source),
                'power_stimulus': ref(output), 'change': change}
    save(receipt, document)
    return document


def verify_stimulus(receipt, source, actual):
    document = json.loads(checked(receipt).read_text())
    if (document.get('format') != STIMULUS_FORMAT or document['source'] != source
            or document['power_stimulus'] != actual):
        raise ValueError('native power stimulus roles changed')
    data, change = native_stimulus(checked(source))
    if checked(actual).read_bytes() != data or document['change'] != change:
        raise ValueError('power inputs must equal the storage x-to-0 derivation of the complete functional stimulus')
    return document


def bind(intake, functional_binding_path, power_compile, output):
    """Keep the accepted F graph identity and separately bind the actual P source."""
    logical_ref = ref(functional_binding_path)
    logical = json.loads(checked(logical_ref).read_text())
    with tempfile.TemporaryDirectory(prefix='power-logical-binding-') as tmp:
        fresh = Path(tmp) / 'binding.json'
        functional_binding.bind(intake, logical['compiler_receipt']['path'], str(fresh))
        if json.loads(fresh.read_text()) != logical:
            raise ValueError('logical F compilation binding does not reproduce')
    p_ref = ref(power_compile)
    p = json.loads(checked(p_ref).read_text())
    step = functional_binding.check_step(p, 0)
    # Import late: the projection reader calls verify_view above.
    import projection
    old = json.loads(checked(logical['compiler_receipt']).read_text())
    tb = next(item for item in old['inputs'] if item['argv_path'] == 'tb.v')
    projection.verify_compile_projection(
        logical['compiler_receipt'], p_ref, p['passive_observer'],
        p['observer_renderer'], 'tb/u',
        {'path': tb['path'], 'sha256': tb['sha256_before']}, ref(functional_binding.__file__))
    document = copy.deepcopy(logical)
    document.update(format=BINDING_FORMAT, compiler_receipt=p_ref,
                    compiled_model=dict(ref(p['model']['path']), argv_path=p['model']['argv_path']),
                    compilation_steps=[step], logical_functional_binding=logical_ref,
                    power_view=p['power_view'], power_testbench=p['power_testbench'],
                    scope='Same physical cells/connectivity and untouched original official model; separately verified private UDP-initial-value clones and passive observer, plus independently regenerated P-only external declaration startup. P stimulus separately applies only designated external-storage response X-to-0; known and Z input bits, event order and timing remain exact. F compile and functional inputs remain independently bound and unchanged.')
    save(output, document)
    return document


def verify_binding(bound, intake):
    with tempfile.TemporaryDirectory(prefix='power-rebinding-') as tmp:
        output = Path(tmp) / 'binding.json'
        computed = bind(intake, bound['logical_functional_binding']['path'],
                        bound['compiler_receipt']['path'], output)
        if computed != bound:
            raise ValueError('actual power binding does not reproduce')
    return True
