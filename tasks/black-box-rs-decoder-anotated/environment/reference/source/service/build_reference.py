"""Compile the fixed v2 black box (reference core + four SRAM models) with default-unknown core cell state and pin-driven input."""
from pathlib import Path
import hashlib,json,subprocess

def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def build(root):
 root=Path(root).resolve(strict=True)
 paths=[root/'hardware/oracle.v',root/'hardware/sram_dp.v',root/'hardware/chip.v',root/'hardware/cells.v',root/'driver/replay_tb.v']
 if any(p.is_symlink() or not p.is_file() for p in paths):raise RuntimeError('ordinary pinned reference inputs required')
 if any('INIT_Q' in p.read_text() for p in paths[:4]):raise RuntimeError('startup override present in real-input reference')
 expected={'hardware/oracle.v': 'b780116ce4f61645158b61a246419a52c6a02f33b9be273af10cb9cb73105d2c', 'hardware/sram_dp.v': '2115113ca51bbe20384c5ca4c2c51a82a3f6a1c4ee58642492a6b648e4adfc62', 'hardware/chip.v': '852142a565cf80f5895fdd9552297d63ea9fb569827a3d6d3da0a92391c887dd', 'hardware/cells.v': '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363', 'driver/replay_tb.v': '34e6d9c55a489d102589ae9fc8775fc9293dc76a6d7ddff197accef6f57555ec'}
 before={str(p.relative_to(root)):sha(p) for p in paths}
 if before!=expected:raise RuntimeError('real-input reference input digest differs')
 model=root/'model/stream.vvp';model.parent.mkdir(exist_ok=True)
 profile_path=root/'hardware/simulation.json'
 if sha(profile_path)!='e92debf6b756b21e14f93445a86672124202349f2a377538982abd10ae656b15':raise RuntimeError('official profile changed')
 profile=json.loads(profile_path.read_text())
 if profile['icarus_flags']!=['-g2012','-gno-specify','-DTETRAMAX']:raise RuntimeError('official macros differ')
 argv=['/usr/bin/iverilog']+profile['icarus_flags']+['-s','tb','-o',str(model)]+list(map(str,paths))
 result=subprocess.run(argv,check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 after={str(p.relative_to(root)):sha(p) for p in paths}
 if before!=after:raise RuntimeError('compile changed an input')
 receipt={'format':'chip-real-pin-initialization-reference-compile-v2','argv':argv,'exit_code':result.returncode,'inputs_before':before,'inputs_after':after,'model_sha256':sha(model),'compiler_sha256':sha('/usr/bin/iverilog'),'runtime_vvp_sha256':sha('/usr/bin/vvp'),'functional_profile_sha256':sha(profile_path),'functional_profile_flags':profile['icarus_flags'],'model_authority':'unaltered Nangate official original7b80','black_box':'chip (hardware/chip.v) = reference core dut (hardware/oracle.v, verifier intake rendering of the v2 solution netlist) + one sram_dp (hardware/sram_dp.v) per SRAM','sram_initial_contents':'zero (sram_dp INIT_ZERO=1 for all four SRAMs, upstream behavior); SRAM read data unknown until the first read','DUT_startup_override':False,'hidden_reset_preamble':False,'model_starts_unknown_and_only_external_inputs_change_state':True}
 (root/'model/stream-compile-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
 return receipt

if __name__=='__main__':
 build('/opt/chip-reference');print('real-input reference compiled; no startup-state overrides')
