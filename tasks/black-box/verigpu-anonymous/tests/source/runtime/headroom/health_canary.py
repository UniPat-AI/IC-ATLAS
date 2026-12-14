"""Original fixed compiler health source, with the same headroom execution adapter."""
import os,subprocess
from pathlib import Path
def compiler_healthy(command,uid=None):
    """Fixed healthy source through the same installed compiler, independent of candidate diagnostics."""
    import tempfile,shutil
    tool=Path(command[0]).name
    if tool not in {'yosys','sv2v','verilator'}:return False
    try:
        with tempfile.TemporaryDirectory(prefix='tool-health-',dir=os.environ.get('TMPDIR','/scratch')) as raw:
            root=Path(raw);root.chmod(0o755)
            if uid is not None:os.chown(root,uid,uid)
            source=root/'check.sv'
            source.write_text('module dut(input clk,input [7:0] d,output reg [7:0] q); always @(posedge clk) q<=d; endmodule\n')
            if tool=='yosys':argv=[command[0],'-Q','-p',f'read_verilog {source}; hierarchy -check -top dut; proc; opt; techmap; opt; abc -exe /opt/resource-tools/native/bin/abc-oneshot; check -assert']
            elif tool=='sv2v':argv=[command[0],str(source)]
            else:
                if '--build' in command:
                    driver=root/'binding.cpp';driver.write_text('#include \"Vdut.h\"\nint main(){return 0;}\n')
                    argv=[command[0],'--cc','--exe','--build','--top-module','dut','--Mdir',str(root/'obj'),'-j','1',str(source),str(driver)]
                else:argv=[command[0],'--lint-only','--top-module','dut',str(source)]
            from trusted_process_headroom import execute
            result=execute(argv,root,root/'health.log',60,uid,role='trusted_health')
            return result.get('raw_exit_code')==0 and result.get('failure') is None and not result.get('cleanup_errors')
    except (OSError,subprocess.TimeoutExpired):return False
