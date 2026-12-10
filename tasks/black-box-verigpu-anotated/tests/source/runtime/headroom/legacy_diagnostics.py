"""Bounded trusted-tool observation, classification and owned-group cleanup."""
import ctypes
import os
import fcntl
from pathlib import Path
import re
import resource
import signal
import subprocess
import time

COMPILERS = {"verilator", "sv2v", "yosys", "iverilog", "gcc", "g++", "make"}
# Compiler-role runs (preprocessing, resource conversion and synthesis, the grading compile) process only the
# submitted sources with hash-verified tools. Their budget is part of the submission rules: each process may use
# 16 GiB of address space, the whole run 16 GiB of resident memory, the stage's wall time, 16 MiB of tool output
# and 8 GiB of scratch files. A run that exhausts this budget is a result of the submitted design (reward 0), not
# an infrastructure failure. The budget stays well below the 64 GiB container, so the host is not the limit.
COMPILER_ADDRESS_SPACE_BYTES = 16 * 1024**3
COMPILER_GROUP_RSS_BYTES = 16 * 1024**3
COMPILER_BUDGET_FAILURES = {"timeout", "rss_guard_16gib", "memory_budget", "log_guard_16mib", "disk_guard_8gib"}
ALLOCATION_FAILURE = re.compile(rb"std::bad_alloc|out of memory|memory exhausted|Cannot allocate memory", re.I)
# A compiler-role tool's own error diagnostic, at the start of a line of its log. A tool that stops by itself with
# status 1-125 after printing one has rejected the submitted sources: a result of the package (reward 0). Exit
# status, not log text, separates tool faults: a signal, a loader failure (126, 127), a launch or observer failure,
# or an exit outside 1-125 (the Verilator wrapper exits 255 when its compiler dies by a signal). Log text can echo
# design-supplied identifiers and messages, so no text ever turns a candidate rejection into a tool fault.
OWN_DIAGNOSTIC = {
    "verilator": re.compile(rb"^%Error(?:-[A-Z0-9_]+)?: ", re.M),
    "sv2v": re.compile(rb"^sv2v: |^[^\n]*:\d+:\d+: (?:Parse|Lexical) error: ", re.M),
    "yosys": re.compile(rb"^(?:[^\n]*: )?ERROR:", re.M),  # "ERROR: ..." or "<file>:<line>: ERROR:..."
    "iverilog": re.compile(rb"^[^\n]*:\d+: (?:syntax error|error: )", re.M),
}
LOG_READ_BYTES = 17 * 1024**2
# A grading case runs the compiled model of the submitted design under the trusted pin driver. Its own outcomes are
# results of the design: the case time limit, the output/disk/memory guards, a hardware $finish/$stop/$fatal or a
# simulation-library fatal error, a model exception (for example std::bad_alloc while building a model too large for
# memory) and a crash of the model process by a signal (a segmentation fault in the generated model, an abort, or the
# kernel ending it for memory). Only the driver's own complaints about its trusted inputs and outputs are tool faults:
# the driver prints its reason as the last line of the log, after flushing every hardware message.
CANDIDATE_CASE_FAILURES = {"timeout", "log_guard_16mib", "disk_guard_8gib", "rss_guard_60gib", "candidate_runtime",
                           "candidate_crash", "grading_budget_exhausted"}
DRIVER_INFRASTRUCTURE = {"cannot open pin trace", "invalid binary input cycle", "extra cycle field",
                         "output write failed"}


def infrastructure_failure(result):
    if result.get("cleanup_errors"):
        return True
    failure = result.get("failure")
    if failure in CANDIDATE_CASE_FAILURES and result.get("execution_role") == "candidate_case":
        return False
    if failure in {"hdl_diagnostic", "candidate_runtime"}:
        return False
    if failure in COMPILER_BUDGET_FAILURES and result.get("execution_role") == "compiler":
        return False
    return failure is not None or result.get("raw_exit_code") != 0


def group_rss(pgid):
    rss = 0
    members = []
    for directory in Path("/proc").iterdir():
        if not directory.name.isdecimal():
            continue
        try:
            fields = (directory / "stat").read_text().rsplit(")", 1)[1].split()
            if int(fields[2]) == pgid:
                rss += int(fields[21]) * os.sysconf("SC_PAGE_SIZE")
                members.append(int(directory.name))
        except (OSError, ValueError, IndexError):
            pass
    return rss, members


def enable_subreaper():
    # Adopt orphaned descendants; waitpid is restricted to each owned PGID.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "cannot enable owned-descendant reaping")


def cleanup_owned(process):
    errors, before, remaining = [], [], []
    try:
        _, before = group_rss(process.pid)
    except Exception as error:
        errors.append("group inspection: " + str(error))
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        except OSError as error:
            errors.append("group signal: " + str(error))
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            if sig == signal.SIGKILL:
                errors.append("leader reap deadline")
        except OSError as error:
            errors.append("leader reap: " + str(error))
    deadline = time.monotonic() + 2
    while True:
        try:
            while os.waitpid(-process.pid, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            pass
        except OSError as error:
            errors.append("descendant reap: " + str(error))
            break
        try:
            _, remaining = group_rss(process.pid)
        except Exception as error:
            errors.append("final group inspection: " + str(error))
            break
        if not remaining:
            break
        if time.monotonic() >= deadline:
            errors.append("descendant reap deadline: " + str(remaining))
            break
        time.sleep(0.02)
    return before, remaining, errors


def diagnostic_failure(command, log, code, role):
    if code == 0:
        return None
    if code is None:
        return "launch_failure"
    if role == "compiler" and (0 < code < 126 or code > 192 or code == -signal.SIGABRT):
        # A tool that cannot allocate within the address-space budget reports it and stops by itself
        # (std::bad_alloc abort, GHC or g++ "out of memory"); an external kill, a loader failure (126, 127) or a
        # shell-reported signal (129-192) is not this. Only the end of the log is read: the tool's own last words.
        with Path(log).open("rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - 65536))
            if ALLOCATION_FAILURE.search(stream.read()):
                return "memory_budget"
    if role == "candidate_case" and code < 0:
        # The model process ended by a signal it did not get from the observer (the observer's own stops are
        # recorded as timeout or guard failures before classification): the compiled design crashed.
        return "candidate_crash"
    if code < 0 or 128 < code <= 192:
        if code == -signal.SIGSEGV and role == "compiler" and Path(command[0]).name == "yosys":
            # Stack exhaustion on a design-supplied unbounded recursion: yosys warns, then overflows.
            with Path(log).open("rb") as stream:
                stream.seek(max(0, stream.seek(0, os.SEEK_END) - 65536))
                if b"Warning: Deep recursion in AST simplifier." in stream.read():
                    return "hdl_diagnostic"
        return "tool_signal"
    if code in (126, 127):
        return "loader_failure"
    if role == "candidate_case" and code == 3:
        # The pin driver prints its reason last, after flushing every hardware message: $finish, or the
        # simulation library's fatal path ($stop/$error/$fatal, combinational logic that never settles).
        with Path(log).open("rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - 4096))
            lines = stream.read().decode(errors="replace").strip().splitlines()
        if not lines or lines[-1].strip() not in DRIVER_INFRASTRUCTURE:
            return "candidate_runtime"
        return "trusted_driver_error"
    if role != "compiler" or not 0 < code < 126:
        return "unexpected_tool_exit"
    # A compiler-role tool stopped by itself with status 1-125.
    with Path(log).open("rb") as stream:
        text = stream.read(LOG_READ_BYTES)
    model = emitted_model(command)
    if model is not None:
        # Verilator accepted the sources and emitted the model; make and g++ then failed to build it with the
        # driver. The model is generated from the submitted sources and the driver names the public ports, so a g++
        # error located in either (a missing port, a port wider than its public width) is a result of the package.
        # A build failure without one (a missing trusted header, a compiler crash) is not explained by the package.
        return "hdl_diagnostic" if model_or_driver_error(text, *model) else "unexpected_tool_exit"
    pattern = OWN_DIAGNOSTIC.get(Path(command[0]).name)
    return "hdl_diagnostic" if pattern is not None and pattern.search(text) else "unexpected_tool_exit"


def emitted_model(command):
    """For a Verilator --build run whose front end accepted the sources and wrote the model's makefile into its fresh
    output directory: (output directory, model prefix, C++ sources named on the command line). Otherwise None."""
    if Path(command[0]).name != "verilator" or "--build" not in command:
        return None
    try:
        directory = Path(command[command.index("--Mdir") + 1])
        prefix = command[command.index("--prefix") + 1]
    except (ValueError, IndexError):
        return None
    if not prefix or "/" in prefix or not (directory / (prefix + ".mk")).is_file():
        return None
    return directory, prefix, [argument for argument in command[1:] if argument.endswith((".cpp", ".cc", ".c"))]


def model_or_driver_error(text, directory, prefix, drivers):
    # g++ names a model file relative to the output directory (make runs there) or under it, and a driver by the
    # path given on the command line; "required from here" places a template error in a header at such a line.
    located = [re.escape(str(directory).encode()) + rb"/[^:\n]+", re.escape(prefix.encode()) + rb"[^/:\n]*\.(?:h|cpp)",
               *[re.escape(driver.encode()) for driver in drivers]]
    at = rb"^(?:" + rb"|".join(located) + rb"):\d+:\d+: "
    return re.search(at + rb"(?:error: |  +required from here)", text, re.M) is not None


def execute(command, cwd, log, timeout, uid=None, *, role=None, stdout=None):
    started = time.monotonic()
    role = role or ("compiler" if Path(command[0]).name in COMPILERS else "trusted_tool")
    deadline, stream, result = started + timeout, None, None
    try:
        if role == "compiler":
            lock = Path(os.environ.get("TMPDIR", "/scratch")) / "full-core-compiler-r1370.lock"
            stream = lock.open("a")
            while True:
                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        result = {"raw_exit_code": None, "failure": "compiler_lock_timeout", "execution_role": role, "timeout_seconds": timeout, "observer_status": "not_launched", "cleanup_errors": []}
                        return result
                    time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        result = execute_owned(command, cwd, log, timeout, uid, role=role, stdout=stdout)
        return result
    except BaseException as error:
        result = {"raw_exit_code": None, "failure": "observer_interrupted" if not isinstance(error, Exception) or getattr(error, "signal_number", None) else "observer_infrastructure", "execution_role": role, "error": repr(error), "launch_errno": getattr(error, "errno", None), "interrupt_signal": getattr(error, "signal_number", None), "observer_status": "not_launched", "cleanup_errors": []}
        return result
    finally:
        if stream is not None:
            try:
                stream.close()
            except OSError as error:
                if result is not None:
                    result["cleanup_errors"].append("compiler lock close: " + str(error))
        if result is not None:
            result["elapsed_seconds"] = time.monotonic() - started


def address_space_budget():
    # Runs in the child after the credential switch: lower (never raise) the address-space limit of a compiler
    # tool and of everything it starts. An inherited lower hard limit is kept.
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = COMPILER_ADDRESS_SPACE_BYTES if hard == resource.RLIM_INFINITY else min(hard, COMPILER_ADDRESS_SPACE_BYTES)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def execute_owned(command, cwd, log, timeout, uid=None, *, role="trusted_tool", stdout=None):
    # stdout: an optional separate file for the tool's standard output (preprocessed text); the log then holds only
    # its diagnostics. Both files are held to the 16 MiB output guard.
    started = time.monotonic()
    credentials = {} if uid is None else {"user": uid, "group": uid, "extra_groups": []}
    if role == "compiler":
        credentials["preexec_fn"] = address_space_budget
    rss_limit, rss_failure = ((COMPILER_GROUP_RSS_BYTES, "rss_guard_16gib") if role == "compiler"
                              else (60 * 1024**3, "rss_guard_60gib"))
    process = output = text = None
    result = {"raw_exit_code": None, "failure": None, "execution_role": role, "timeout_seconds": timeout, "cleanup_errors": []}
    peak = samples = 0
    observed_uids = set()
    try:
        enable_subreaper()
        output = Path(log).open("wb")
        text = Path(stdout).open("wb") if stdout is not None else None
        from tool_sandbox import sandbox_command
        executed = sandbox_command(command,cwd) if role == 'compiler' else command
        process = subprocess.Popen(executed, cwd=cwd, stdout=text or output, stderr=output, start_new_session=True,
                                   **credentials)
        result["pid"] = process.pid
        while process.poll() is None:
            rss, members = group_rss(process.pid)
            if members:
                try:
                    status = (Path('/proc') / str(process.pid) / 'status').read_text().splitlines()
                    state = next(line.split()[1] for line in status if line.startswith('State:'))
                    if state not in {'Z', 'X'}:
                        samples += 1
                        observed_uids.add(int(next(line.split()[1] for line in status if line.startswith('Uid:'))))
                except FileNotFoundError:
                    pass
            peak = max(peak, rss)
            if time.monotonic() - started >= timeout:
                result["failure"] = "timeout"
            elif rss > rss_limit:
                result["failure"] = rss_failure
            elif any(Path(path).stat().st_size > 16 * 1024**2 for path in (log, stdout) if path is not None):
                result["failure"] = "log_guard_16mib"
            else:
                used = 0
                for base, _, files in os.walk(cwd):
                    for name in files:
                        try:
                            used += (Path(base) / name).stat().st_size
                        except FileNotFoundError:
                            pass
                if used > 8 * 1024**3:
                    result["failure"] = "disk_guard_8gib"
            if result["failure"]:
                break
            time.sleep(min(0.1, max(0, timeout - (time.monotonic() - started))))
    except BaseException as error:
        result.update(failure="launch_failure" if process is None else "observer_interrupted" if not isinstance(error, Exception) or getattr(error, "signal_number", None) else "observer_infrastructure", error=repr(error), launch_errno=getattr(error, "errno", None), interrupt_signal=getattr(error, "signal_number", None))
    finally:
        if process is not None:
            before, remaining, errors = cleanup_owned(process)
            result.update(raw_exit_code=process.returncode, remaining_group_members_before_cleanup=before, remaining_group_members_after_cleanup=remaining)
            result["cleanup_errors"].extend(errors)
        for stream in (output, text):
            if stream is not None:
                try:
                    stream.close()
                except OSError as error:
                    result["cleanup_errors"].append("log close: " + str(error))
    if result["failure"] is None:
        try:
            result["failure"] = diagnostic_failure(command, log, result["raw_exit_code"], role)
        except Exception as error:
            result.update(failure="observer_infrastructure", error=repr(error))
    if role == 'compiler' and result.get('failure') in {'tool_signal','unexpected_tool_exit','hdl_diagnostic'}:
        if compiler_healthy(command,uid): result['failure']='hdl_diagnostic'
        else: result['failure']='trusted_health_failure'
    result.update(elapsed_seconds=time.monotonic() - started, sampled_peak_group_rss_bytes=peak, observer_samples=samples, observer_status="sampled" if samples else "incomplete_no_running_sample", observed_leader_uids=sorted(observed_uids), compiler_uid_observed=next(iter(observed_uids)) if len(observed_uids) == 1 and role == "compiler" else None)
    return result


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
            with (root/'health.log').open('wb') as log:
                p=subprocess.run(argv,cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=60,**({} if uid is None else dict(user=uid,group=uid,extra_groups=[])))
            return p.returncode==0
    except (OSError,subprocess.TimeoutExpired):return False
