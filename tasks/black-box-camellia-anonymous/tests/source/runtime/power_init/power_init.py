"""Private official UDP P-only initial estimate plus this boundary's no-op stimulus API."""
import hashlib,json,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
_spec=importlib.util.spec_from_file_location('_official_state_estimate',HERE/'official_power_init.py')
_official=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_official)
RULE=_official.RULE
STIMULUS_RULE='chip-power-only-storage-response-x-to-0-v1'
def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def derive(functional_v,cells_v,*,fill='0',seed=0):
 return _official.derive(functional_v,cells_v,fill=fill,seed=seed,catalog_path=HERE/'private-catalog.json')
def write(functional_v,cells_v,view_path,power_cells_path,receipt_path,*,fill='0',seed=0):
 return _official.write(functional_v,cells_v,view_path,power_cells_path,receipt_path,fill=fill,seed=seed,catalog_path=HERE/'private-catalog.json')
def verify(functional_v,cells_v,view_path,power_cells_path,receipt_path,*,fill='0',seed=0):
 return _official.verify(functional_v,cells_v,view_path,power_cells_path,receipt_path,fill=fill,seed=seed,catalog_path=HERE/'private-catalog.json')
def storage_columns(interface,storage_inputs):
    if storage_inputs != []:raise ValueError('this fixed boundary has no external storage inputs')
    return [],sum(p['width'] for p in interface['ports'] if p['direction']=='input')
def determinize_stimulus(stimulus,interface_path,storage_path,*,fill='0',seed=0):
    source=Path(stimulus).read_bytes();interface=json.loads(Path(interface_path).read_text());storage=json.loads(Path(storage_path).read_text())
    columns,width=storage_columns(interface,storage['inputs'])
    rows=source.splitlines()
    if not rows or any(len(r)!=width or set(r)-set(b'01') for r in rows):raise ValueError('fixed physical stimulus must be binary complete rows')
    receipt={'format':'chip-power-only-storage-response-stimulus-v1','rule':STIMULUS_RULE,'fill':fill,'seed':seed if fill=='random' else None,'scoring_rule_view':fill=='0','source_stimulus_sha256':sha_bytes(source),'power_stimulus_sha256':sha_bytes(source),'interface_sha256':sha_bytes(Path(interface_path).read_bytes()),'storage_responses_sha256':sha_bytes(Path(storage_path).read_bytes()),'storage_response_inputs':[],'storage_response_bits_per_row':0,'rows':len(rows),'determinized_bits':0,'determinized_rows':0,'first_determinized_row':None,'last_determinized_row':None,'storage_z_bits_kept':0,'other_input_x_or_z_bits_kept':0}
    return source,receipt
def write_stimulus(stimulus,interface_path,storage_path,out_path,receipt_path,*,fill='0',seed=0):
    data,receipt=determinize_stimulus(stimulus,interface_path,storage_path,fill=fill,seed=seed)
    Path(out_path).write_bytes(data);Path(receipt_path).write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n');return receipt
