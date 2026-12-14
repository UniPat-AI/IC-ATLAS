#!/usr/bin/env python3
"""SC2 transient measurement with exact charge integration and step refinement."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import tempfile
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from port_energy import measure_ports
from fixture_audit import collect
import device_stress
from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from output_voltage import measure_output, output_changes, write_output_metrics, VOLTAGE_TOL
from load_efficiency import (measure_load, efficiency_metrics, write_load_metrics, output_impedance_ohm,
                             worst_case_metrics)

FCLK = 32768.0
START = 19.75 / FCLK
STOP = 24.75 / FCLK
TSTOP = 25.0 / FCLK
POWER_TOL = 0.005
MAX_STEPS = (50e-9, 25e-9, 12.5e-9, 6.25e-9)
LOAD_DECK = "converter_load_efficiency_ours.spice"
# Global FET process corners; each has its own fixture pair differing only in .lib.
CORNERS = ("ss", "ff", "sf", "fs")
SUPPLY_TRACKING_KEYS = ("vcm_avg_vdd1p6", "vcm_supply_slope")


def measure_current(path, start=START, stop=STOP, required_end=TSTOP):
    """Return -integral(i(V1))/duration in nA; interpolate both boundaries."""
    if not (0 <= start < stop <= required_end):
        raise ValueError("invalid integration interval")
    charges = []
    previous = None
    first_time = None
    with Path(path).open() as trace:
        if trace.readline().lower().split() != ["time", "i(v1)"]:
            raise ValueError("expected time and i(V1) columns")
        for number, line in enumerate(trace, 2):
            values = line.split()
            if len(values) != 2:
                raise ValueError(f"invalid waveform row {number}")
            t, current = map(float, values)
            if not (math.isfinite(t) and math.isfinite(current)):
                raise ValueError(f"nonfinite waveform row {number}")
            if first_time is None:
                first_time = t
            if previous is not None:
                a, ia = previous
                if t <= a:
                    raise ValueError(f"time must increase at row {number}")
                left, right = max(a, start), min(t, stop)
                if left < right:
                    il = ia + (current - ia) * (left - a) / (t - a)
                    ir = ia + (current - ia) * (right - a) / (t - a)
                    charges.append((right - left) * (il + ir) / 2)
            previous = t, current
    if previous is None or first_time > start or previous[0] < required_end - 1e-15:
        raise ValueError("transient did not cover the complete required interval")
    result = -math.fsum(charges) / (stop - start) * 1e9
    if not math.isfinite(result):
        raise ValueError("VDD supply current must be finite")
    return result


def relative_current_change(current, previous):
    """Preserve the positive-current refinement; handle finite zero/signed traces."""
    if not (math.isfinite(current) and math.isfinite(previous)):
        raise ValueError("nonfinite refinement current")
    if current == 0:
        return 0.0 if previous == 0 else 1.0
    return abs(current - previous) / abs(current)


def _load_efficiency(deadline, observation):
    """One fixed-step loaded-efficiency run of the same bound DUT, after acceptance."""
    deck = Path(LOAD_DECK)
    binding = deck.with_suffix('.binding.json')
    metadata = json.loads(binding.read_text())
    outputs = ["load_output.dat", *(phase['file'] for phase in metadata['audit_phases']),
               *device_stress.plan_files(deck.with_suffix('.devstress.json'))]
    for name in outputs:
        Path(name).unlink(missing_ok=True)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError("loaded-efficiency run has no remaining native budget")
    process = audited_command(["ngspice", "-b", str(deck)], Path.cwd(), "load_efficiency_ngspice",
                              timeout=remaining, logfile=Path("load_efficiency.log"),
                              inputs=local_native_inputs(deck), raw_names=tuple(outputs))
    if process.returncode:
        raise ValueError(f"loaded-efficiency ngspice exited with status {process.returncode}")
    ports = collect(binding, Path('.'))
    if len(ports['phases']) != 1:
        raise ValueError("loaded-efficiency run needs exactly one DUT port audit")
    input_power = ports['phases'][0]['DUT_positive_input_power']['power_w']
    load = measure_load(Path("load_output.dat"))
    values = efficiency_metrics(load, input_power)
    observation["load_efficiency_run"] = {"deck": str(deck), "max_step_s": 50e-9,
                                          "DUT_port_observation": ports, "load_reduction": load,
                                          "metrics": values}
    print(f"SC2 loaded efficiency (R1=4.5 MOhm): {values['load_efficiency']:.6g}, "
          f"load-current gain {values['load_current_gain']:.6g}", flush=True)
    return values


def _native_values(log, names):
    """Last finite `name = value` line of a native log for each requested name."""
    values = {}
    for line in Path(log).read_text(errors="replace").splitlines():
        match = re.match(r"\s*([a-zA-Z_][a-zA-Z_0-9]*)\s*=\s*([-+0-9.eE]+)(?:\s|$)", line)
        if match and match[1] in names:
            values[match[1]] = float(match[2])
    if set(values) != set(names) or not all(math.isfinite(value) for value in values.values()):
        raise ValueError(f"missing or nonfinite native measurement in {Path(log).name}: {sorted(values)}")
    return values


def _reduce_stress(deck):
    """Reduce one deck's saved rated-device voltages, then free their raw files."""
    plan = deck.with_suffix(".devstress.json")
    record = device_stress.reduce(plan, plan.parent)
    for name in device_stress.plan_files(plan):
        (plan.parent / name).unlink(missing_ok=True)
    return record


def _corner(corner, step, deadline, work):
    """One process corner: the light-load fixture once at the TT-accepted Tmax,
    then the loaded fixture once at its fixed 50 ns; both reduced like TT."""
    directory = work / ("corner_" + corner)
    light = directory / f"converter_measurements_{corner}_ours.spice"
    source = light.read_text()
    if len(re.findall(r"^\.tran .* 0 50n$", source, re.M)) != 1:
        raise ValueError(f"corner {corner}: expected the shipped SC2 transient statement")
    run_deck = light.with_name(light.stem + "_step.spice")
    run_deck.write_text(re.sub(r"^(\.tran .* 0) 50n$", lambda m: f"{m[1]} {step:.12g}", source, flags=re.M))
    light_outputs = ("supply_current.dat", "output_voltage.dat", "port_power.dat", "port_audit_transient_x1.data",
                     *device_stress.plan_files(light.with_suffix(".devstress.json")))
    load_deck = directory / f"converter_load_efficiency_{corner}_ours.spice"
    binding = load_deck.with_suffix(".binding.json")
    load_outputs = ["load_output.dat", *(phase["file"] for phase in json.loads(binding.read_text())["audit_phases"]),
                    *device_stress.plan_files(load_deck.with_suffix(".devstress.json"))]
    for name in (*light_outputs, *load_outputs):
        (directory / name).unlink(missing_ok=True)
    result = {"corner": corner, "light_max_step_s": step, "load_max_step_s": 50e-9}
    for kind, deck, outputs in (("light", run_deck, light_outputs), ("load", load_deck, tuple(load_outputs))):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError(f"corner {corner}: no remaining corner native budget")
        process = audited_command(["ngspice", "-b", str(deck)], work, f"corner_{corner}_{kind}_ngspice",
                                  timeout=remaining, logfile=directory / f"{kind}.log",
                                  inputs=local_native_inputs(deck, base=directory),
                                  raw_names=tuple(f"{directory.name}/{name}" for name in outputs),
                                  cwd=directory)
        if process.returncode:
            raise ValueError(f"corner {corner} {kind} ngspice exited with status {process.returncode}")
        if kind == "light":
            voltage = measure_output(directory / "output_voltage.dat")
            supply = _native_values(directory / "light.log", SUPPLY_TRACKING_KEYS)
        else:
            ports = collect(binding, directory)
            if len(ports["phases"]) != 1:
                raise ValueError(f"corner {corner}: loaded run needs exactly one DUT port audit")
            input_power = ports["phases"][0]["DUT_positive_input_power"]["power_w"]
            load = measure_load(directory / "load_output.dat")
            loaded = efficiency_metrics(load, input_power)
    impedance = output_impedance_ohm(voltage["vcm_avg"], loaded)
    values = {key: voltage[key] for key in ("vcm_avg", "vcm_min", "vcm_max", "vcm_pp", "vcm_cycle_drift_v")}
    values.update(supply)
    values.update(loaded)
    values["output_impedance_ohm"] = impedance
    result.update(values=values, cycle_means_v=voltage["cycle_means_v"],
                  device_stress=[_reduce_stress(light), _reduce_stress(load_deck)])
    return result


def _corners(step, timeout, observation):
    """Run the four corners concurrently under one shared deadline."""
    work = Path.cwd()
    deadline = time.monotonic() + timeout
    with ThreadPoolExecutor(max_workers=len(CORNERS), thread_name_prefix="sc2-corner") as pool:
        futures = {corner: pool.submit(_corner, corner, step, deadline, work) for corner in CORNERS}
    results = {corner: futures[corner].result() for corner in CORNERS}
    observation["corners"] = results
    return {corner: results[corner]["values"] for corner in CORNERS}


def _simulate(deck, logfile, timeout, observation, corner_timeout):
    source = deck.read_text()
    if len(re.findall(r"^\.tran .* 0 50n$", source, re.M)) != 1:
        raise ValueError("expected the shipped SC2 transient statement")
    deadline = time.monotonic() + timeout
    results = observation["runs"]
    for step in MAX_STEPS:
        # Each run starts from the same initial condition, in a fresh ngspice process.
        run_deck = deck.with_name(deck.stem + "_step.spice")
        run_deck.write_text(re.sub(r"^(\.tran .* 0) 50n$",
                                  lambda m: f"{m[1]} {step:.12g}", source, flags=re.M))
        trace = Path("supply_current.dat")
        trace.unlink(missing_ok=True)
        voltage_trace = Path("output_voltage.dat")
        voltage_trace.unlink(missing_ok=True)
        Path("port_power.dat").unlink(missing_ok=True)
        metadata = json.loads(deck.with_suffix('.binding.json').read_text())
        for phase in metadata['audit_phases']:
            Path(phase['file']).unlink(missing_ok=True)
        stress_files = device_stress.plan_files(deck.with_suffix('.devstress.json'))
        for name in stress_files:
            Path(name).unlink(missing_ok=True)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError("transient convergence check timed out")
        process = audited_command(["ngspice", "-b", str(run_deck)], Path.cwd(),
                                  "ngspice_" + str(len(results) + 1), timeout=remaining,
                                  logfile=logfile, inputs=local_native_inputs(run_deck),
                                  raw_names=("supply_current.dat", "output_voltage.dat", "port_power.dat",
                                             "port_audit_transient_x1.data", *stress_files))
        if process.returncode:
            raise ValueError(f"ngspice exited with status {process.returncode}")
        port_observation = collect(deck.with_suffix('.binding.json'), Path('.'))
        current = measure_current(trace)
        voltage = measure_output(voltage_trace)
        dut_power = port_observation['phases'][0]['DUT_positive_input_power']['power_w'] * 1e9
        energy = measure_ports(Path('port_power.dat'), ['port_v1_w', 'port_v2_w'], START, STOP, TSTOP)
        power = energy['positive_total_w'] * 1e9
        print(f"SC2 Gear max step {step * 1e9:g} ns: {current:.9g} nA", flush=True)
        results.append({"max_step_s": step, "idd_na": current, "fixture_source_power_nw": power, "fixture_source_energy": energy, "DUT_port_observation": port_observation, "dut_total_input_power_nw": dut_power, "output_voltage": voltage})
        if len(results) > 1:
            drift = relative_current_change(current, results[-2]["idd_na"])
            results[-1]["relative_change"] = drift
            dut_drift = relative_current_change(dut_power, results[-2]["dut_total_input_power_nw"])
            results[-1]["dut_power_relative_change"] = dut_drift
            voltage_drift = output_changes(voltage, results[-2]["output_voltage"])
            results[-1]["output_absolute_changes_v"] = voltage_drift
            if drift <= POWER_TOL and dut_drift <= POWER_TOL and max(voltage_drift.values()) <= VOLTAGE_TOL:
                loaded = _load_efficiency(deadline, observation)
                # Derived from runs already acquired: per-condition impedance.
                loaded["output_impedance_tt_ohm"] = output_impedance_ohm(voltage["vcm_avg"], loaded)
                corners = _corners(step, corner_timeout, observation)
                conditions = {"tt": {"vcm_avg": voltage["vcm_avg"], **loaded,
                                     "output_impedance_ohm": loaded["output_impedance_tt_ohm"]}}
                conditions.update(corners)
                worst = worst_case_metrics(conditions)
                loaded["output_impedance_ohm"] = worst["output_impedance_ohm"]
                loaded["load_efficiency_worst"] = worst["load_efficiency_worst"]
                observation["worst_case"] = worst
                audit_json(Path("sc2_corners.json"), {"schema": "sc2-process-corners-v1",
                                                      "light_max_step_s": step, "corners": corners,
                                                      "worst_case": worst})
                # Rated device voltages: worst over every transient of TT and the corners.
                stress = {"tt": [_reduce_stress(deck), _reduce_stress(Path(LOAD_DECK))]}
                stress.update((corner, observation["corners"][corner]["device_stress"]) for corner in CORNERS)
                stress_values, stress_worst, stress_table = device_stress.summarize(stress)
                observation["device_stress"] = {"values": stress_values, "worst": stress_worst}
                audit_json(Path("sc2_device_stress.json"), {"schema": device_stress.SCHEMA,
                                                            "limits_v": device_stress.LIMITS_V,
                                                            "minimum_hold_s": device_stress.MIN_HOLD_S,
                                                            "light_max_step_s": step, "values": stress_values,
                                                            "worst": stress_worst, "per_transient": stress_table,
                                                            "records": stress})
                with logfile.open("a") as output:
                    output.write(f"\nidd_na = {current:.15g}\nfixture_source_power_nw = {power:.17g}\n")
                    output.write(f"power_step_relative_change = {drift:.15g}\n")
                    output.write(f"dut_total_input_power_nw = {dut_power:.17g}\n")
                    output.write(f"dut_power_step_relative_change = {dut_drift:.17g}\n")
                    output.write(f"power_max_step_s = {step:.15g}\n")
                    write_output_metrics(output, voltage, voltage_drift)
                    write_load_metrics(output, loaded)
                    for key, value in stress_values.items():
                        output.write(f"{key} = {value:.17g}\n")
                return
    raise ValueError(f"current/power/output did not converge within {POWER_TOL:.1%} and {VOLTAGE_TOL:g} V: {results}")


# SC2 audit adaptation. The byte-limited archive helper itself is unchanged.
def audit_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".pending")
    pending.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    pending.replace(path)


def audit_root():
    supplied = os.environ.get("PERF_EVIDENCE_RUN_DIR")
    if supplied:
        root = Path(supplied)
        if not root.is_absolute():
            raise EvidenceError("PERF_EVIDENCE_RUN_DIR must be absolute")
        root.mkdir(parents=True, exist_ok=True)
        return root
    return archive_directory("sc2")


def audited_command(command, work, name, *, timeout=None, logfile=None, inputs=(), raw_names=(), echo=False, cwd=None):
    """Record the actual existing invocation, including failed/unfinished runs."""
    work = Path(work).resolve()
    records = work / "audit_commands"
    records.mkdir(exist_ok=True)
    record_path = records / (name + ".process.json")
    log = Path(logfile).resolve() if logfile else records / (name + ".log")
    record = {"schema": "sc2-native-command-v1", "name": name,
              "command": [str(arg) for arg in command], "cwd": str(Path(cwd).resolve() if cwd else Path.cwd()),
              "started_unix": time.time(), "timeout_s": timeout,
              "launched": False, "command_finished": False, "returncode": None,
              "input_files": {}, "raw_outputs": {}}
    started = time.monotonic()
    process = None
    try:
        executable = shutil.which(str(command[0]))
        if executable:
            record["executable"] = {"path": executable, "sha256": file_sha256(executable)}
        for input_path in inputs:
            path = Path(input_path).resolve()
            record["input_files"][str(path)] = {"bytes": path.stat().st_size, "sha256": file_sha256(path)}
        if inputs:
            deck_snapshot = records / (name + ".deck.spice")
            shutil.copyfile(inputs[0], deck_snapshot)
            record["deck_snapshot"] = str(deck_snapshot)
        audit_json(record_path, record)
        with log.open("w") as stream:
            record["launched"] = True
            audit_json(record_path, record)
            process = subprocess.run(command, stdout=stream, stderr=stream, timeout=timeout, cwd=cwd)
        record.update(command_finished=True, returncode=process.returncode)
        return process
    except BaseException as error:
        record["exception"] = {"type": type(error).__name__, "message": str(error)[-4096:]}
        record["timed_out"] = isinstance(error, subprocess.TimeoutExpired)
        if isinstance(error, OSError) and process is None:
            record["launched"] = False
        # subprocess.run reaps its child on timeout, but exposes no returncode.
        # Leave it unknown; a timeout is never a completed native observation.
        raise
    finally:
        record["elapsed_seconds"] = time.monotonic() - started
        record["ended_unix"] = time.time()
        if log.exists():
            kept_log = records / (name + ".log")
            if log != kept_log:
                shutil.copyfile(log, kept_log)
            record["log"] = {"path": str(kept_log), "bytes": kept_log.stat().st_size,
                             "sha256": file_sha256(kept_log)}
        for raw_name in raw_names:
            path = work / raw_name
            if path.is_file():
                record["raw_outputs"][raw_name] = {"bytes": path.stat().st_size, "sha256": file_sha256(path)}
        audit_json(record_path, record)
        if echo and log.exists():
            with log.open(errors="replace") as stream:
                for line in stream:
                    print(line, end="", flush=True)


def local_native_inputs(deck, base=None):
    """Bind the actual executed deck and candidate DUT include, not a reference."""
    inputs = [Path(deck).resolve()]
    for name in re.findall(r'(?im)^\s*\.include\s+["\']?([^\s"\']+)', Path(deck).read_text()):
        path = Path(name)
        if not path.is_absolute():
            inputs.append((Path(base or Path.cwd()) / path).resolve())
    return inputs


def export_audit(work, root, exit_code, source, metrics_file, completion_file=None, stages=None):
    """One 60 MiB writer owns all SC2 evidence before the work tree is deleted."""
    work, root, source, metrics_file = map(Path, (work, root, source, metrics_file))
    export = AuditArchive(root / "runner")
    outcome = {"schema": "sc2-performance-completion-v1", "complete": False,
               "flow_exit_status": int(exit_code), "role": os.environ.get("PERF_AUDIT_ROLE", "self_check"),
               "source": str(source.resolve()), "work_directory": str(work.resolve()),
               "stages": stages or {}, "issues": [], "runner_archive": str(export.path),
               "shared_refinement_budget_s": 3000, "maximum_native_steps": 4,
               "shared_corner_budget_s": 3000, "corners": list(CORNERS)}
    failure = None
    try:
        if source.is_file():
            outcome["source_sha256"] = file_sha256(source)
        elif exit_code == 0:
            raise EvidenceError("Completed SC2 invocation has no source input")
        records = sorted((work / "audit_commands").glob("*.process.json"))
        if len(records) > 32:
            raise EvidenceError("Unexpected SC2 command receipt count")
        native, corner_native = [], []
        for path in records:
            value = json.loads(path.read_text())
            export.file(path, "commands/" + path.name, required=True)
            if value["name"].startswith("ngspice_"):
                native.append(value)
            elif value["name"].startswith("corner_") and value["name"].endswith("_ngspice"):
                corner_native.append(value)
            for suffix in (".log", ".deck.spice"):
                artifact = path.with_name(path.name.removesuffix(".process.json") + suffix)
                if artifact.exists():
                    export.file(artifact, "commands/" + artifact.name)
        refinement_path = work / "sc2_refinement.json"
        refinement = json.loads(refinement_path.read_text()) if refinement_path.is_file() else None
        outcome["native_commands"] = [{key: value.get(key) for key in
            ("name", "command_finished", "returncode", "timed_out", "input_files", "raw_outputs")} for value in native]
        outcome["corner_native_commands"] = [{key: value.get(key) for key in
            ("name", "command_finished", "returncode", "timed_out", "input_files", "raw_outputs")} for value in corner_native]
        outcome["refinement_complete"] = refinement is not None and refinement.get("complete") is True
        outcome["refinement_runs"] = len(refinement.get("runs", [])) if refinement else 0
        export.file(refinement_path, "refinement.json", required=exit_code == 0)
        export.file(metrics_file, "metrics.txt", required=exit_code == 0)
        if exit_code == 0:
            if (not outcome["refinement_complete"] or not 2 <= len(native) <= 4
                    or len(native) != outcome["refinement_runs"]
                    or any(row.get("command_finished") is not True or row.get("returncode") != 0 for row in native)
                    or any(not any(name.endswith(".dut.spice") for name in row["input_files"]) for row in native)):
                raise EvidenceError("SC2 native command/refinement completion evidence is incomplete")
            expected = {f"corner_{corner}_{kind}_ngspice" for corner in CORNERS for kind in ("light", "load")}
            if ({row["name"] for row in corner_native} != expected or len(corner_native) != len(expected)
                    or any(row.get("command_finished") is not True or row.get("returncode") != 0 for row in corner_native)
                    or any(not any(name.endswith(".dut.spice") for name in row["input_files"]) for row in corner_native)):
                raise EvidenceError("SC2 process-corner native completion evidence is incomplete")
            if not metrics_file.read_text().strip():
                raise EvidenceError("SC2 successful invocation has empty metrics")
        # Explicit small-input/diagnostic whitelist, never a recursive raw glob.
        names = ("preparation.log", "measurement.log", "converter_measurements.measlog", "xschem.log",
                 "pex.spice.extraction.json", "pex.spice.interface.json", "dut.spice.transform.json",
                 "dut.spice.interface.json", "converter_measurements_ours.binding.json",
                 "converter_measurements_ours.spice", "converter_measurements_ours.dut.spice",
                 "dut.spice", "output_voltage.dat", "load_efficiency.log",
                 "converter_load_efficiency_ours.spice", "converter_load_efficiency_ours.binding.json",
                 "sc2_corners.json", "sc2_device_stress.json")
        for name in names:
            path = work / name
            if path.is_file():
                export.file(path, "artifacts/" + name)
        for name in ("supply_current.dat", "port_power.dat", "port_audit_transient_x1.data",
                     "load_output.dat", "port_audit_load_transient_x1.data"):
            path = work / name
            if path.is_file():
                export.file(path, "waveforms/" + name)
        for name in ("pex.spice",):
            path = work / name
            if path.is_file():
                export.file(path, "identities/" + name, hash_only=True)
        outcome["complete"] = exit_code == 0
    except BaseException as error:
        failure = error
        outcome["issues"].append({"type": type(error).__name__, "message": str(error)[-8192:]})
    finally:
        # Both success and failure get a real task-specific receipt. No invented
        # generic metric.completion file and no synthetic numeric reward.
        if completion_file:
            audit_json(completion_file, outcome)
        export.json(outcome, "completion.json", required=True)
        export.finish(state="complete" if outcome["complete"] else "failed",
                      required_analysis_complete=outcome["complete"], issues=outcome["issues"])
    if failure is not None:
        raise EvidenceError("SC2 audit export failed: " + str(failure)) from failure
    return outcome


def audit_cli(args):
    if args[:1] == ["--audit-directory"]:
        print(audit_root())
        return 0
    if args[:1] == ["--audit-command"]:
        work, name, *command = args[1:]
        return audited_command(command, Path(work), name, echo=True).returncode
    if args[:1] == ["--finalize-audit"]:
        work, root, status, source, metrics, completion = args[1:]
        export_audit(work, root, int(status), source, metrics, completion or None)
        return 0
    return None


def simulate(deck, logfile, timeout, data_dir=None, corner_timeout=3000):
    observation = {"schema": "sc2-refinement-completion-v1", "complete": False,
                   "method": "gear", "max_order": 2, "runs": [],
                   "native_timeout_s": timeout, "power_tolerance": POWER_TOL,
                   "output_absolute_tolerance_v": VOLTAGE_TOL}
    try:
        result = _simulate(deck, logfile, timeout, observation, corner_timeout)
        observation["complete"] = True
        return result
    except BaseException as error:
        observation["exception"] = {"type": type(error).__name__, "message": str(error)[-8192:]}
        raise
    finally:
        audit_json(Path.cwd() / "sc2_refinement.json", observation)
        # Historical --data-dir now requests bounded evidence instead of an
        # unbounded waveform copy. The performance runners export once outside.
        if data_dir:
            target = Path(data_dir)
            target.mkdir(parents=True, exist_ok=True)
            directory = Path(tempfile.mkdtemp(prefix="sc2.", dir=target))
            archive = AuditArchive(directory)
            archive.json(observation, "refinement.json")
            archive.file(logfile, "measurement.log")
            for path in sorted((Path.cwd() / "audit_commands").glob("*.process.json")):
                archive.file(path, path.name, required=True)
            archive.finish(state="complete" if observation["complete"] else "failed",
                           required_analysis_complete=observation["complete"])


def main():
    special = audit_cli(sys.argv[1:])
    if special is not None:
        return special
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("logfile", type=Path)
    parser.add_argument("--timeout", type=float, default=3000)
    parser.add_argument("--corner-timeout", type=float, default=3000)
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    try:
        simulate(args.deck, args.logfile, args.timeout, args.data_dir, args.corner_timeout)
    except (OSError, ValueError, EvidenceError, subprocess.TimeoutExpired) as error:
        print(f"PERF_ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
