from pathlib import Path
import hashlib,importlib.util,json,os,subprocess,time
HERE=Path(__file__).resolve().parent
start=time.monotonic()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(p):return {'path':str(p),'sha256':sha(p)}
spec=importlib.util.spec_from_file_location('_reference_native_target',HERE/'icarus_target/icarus_target_profile.py');target=importlib.util.module_from_spec(spec);spec.loader.exec_module(target)
inputs=[Path('/opt/oracle/oracle.v'),Path('/opt/oracle/sram_sp.v'),Path('/opt/oracle/chip.v'),Path('/opt/library/NangateOpenCellLibrary.v'),HERE/'chip_replay.v'];before=[sha(p) for p in inputs];model=HERE/'model.vvp'
a=target.compile_argv(Path('/opt/ppa-cad/bin/iverilog'),['-g2012','-gno-specify','-DTETRAMAX','-s','pin_replay','-o',str(model),*map(str,inputs)])
with (HERE/'compile.log').open('wb') as out:p=subprocess.run(a,cwd=HERE,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
assert p.returncode==0 and [sha(p) for p in inputs]==before
receipt={'format':'chip-private-reference-native-compilation-v2','argv':a,'cwd':str(HERE),'compiler_uid':os.geteuid(),'exit_code':p.returncode,'seconds':time.monotonic()-start,'inputs':[dict(ref(p),sha256_before=h,sha256_after=sha(p)) for p,h in zip(inputs,before)],'model':ref(model),'target_profile':target.context_fields(Path('/opt/ppa-cad/bin/iverilog')),'public_functional_profile':ref('/opt/library/simulation.json'),'state_policy':'unknown_until_real_pin_events','tools':[ref('/opt/ppa-cad/'+p) for p in ('bin/iverilog','bin/vvp','libexec/iverilog','libexec/ivl','libexec/vvp','lib/ivl/vvp.tgt')],'task_hardware_initializers_added':False}
(HERE/'compile-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
files={'model':ref(model),'interface':ref(HERE/'ports.json'),'qualifier':ref(HERE/'output_qualify.py'),'qualification':ref(HERE/'output-qualify.json'),'vvp':ref('/opt/ppa-cad/bin/vvp'),'oracle':ref(inputs[0]),'sram_model':ref(inputs[1]),'black_box':ref(inputs[2]),'cells':ref(inputs[3]),'driver':ref(inputs[4]),'public_profile':ref('/opt/library/simulation.json'),'compiler_receipt':ref(HERE/'compile-receipt.json')}
config={'format':'chip-native-row-reference-v2','files':files,'work_root':'/var/lib/reference-sessions','diagnostics':'/var/lib/reference-sessions/diagnostics.log','socket_path':'/run/oracle/probe.sock','max_live_instances':1,'max_control_bytes':16777216,'max_rows':None,'max_input_bytes':None,'max_output_bytes':None,'max_calls':None,'operation_timeout_sec':None,'io_timeout_sec':None,'upload_timeout_sec':None,'idle_timeout_sec':None,'lifetime_sec':None}
(HERE/'service-config.json').write_text(json.dumps(config,sort_keys=True,indent=2)+'\n')
