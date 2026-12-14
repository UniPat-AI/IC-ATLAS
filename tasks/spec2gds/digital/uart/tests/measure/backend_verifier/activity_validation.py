"""Crop and validate verifier-generated VCD activity using the pyvcd parser."""

from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import io
import json
import math
from pathlib import Path
import re

from vcd import VCDWriter
from vcd.reader import TokenKind, VCDParseError, tokenize


class ActivityError(ValueError):
    pass


UNIT_FS = {"s": 10**15, "ms": 10**12, "us": 10**9, "ns": 10**6,
           "ps": 10**3, "fs": 1}
CHANGES = {TokenKind.CHANGE_SCALAR, TokenKind.CHANGE_VECTOR,
           TokenKind.CHANGE_REAL, TokenKind.CHANGE_STRING}
HEADER = {TokenKind.DATE, TokenKind.VERSION, TokenKind.COMMENT}
SIMPLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$().]*\Z")
SCOPE_LINE = re.compile(rb"([ \t]*\$scope[ \t]+[A-Za-z]+[ \t]+)([^ \t\r\n]+)([ \t]+\$end[ \t]*(?:\r?\n)?)\Z")


class _IcarusScopeStream(io.RawIOBase):
    """Escape Icarus array-instance scope names before standard VCD parsing."""

    def __init__(self, source):
        self.source = source
        self.pending = b""
        self.scope_escapes = 0

    def readable(self):
        return True

    def readinto(self, target):
        if not self.pending:
            line = self.source.readline(1024 * 1024 + 1)
            if len(line) > 1024 * 1024:
                raise ActivityError("VCD record exceeds bounded parser input")
            match = SCOPE_LINE.fullmatch(line)
            if match:
                name = match[2].decode("ascii")
                if not name.startswith("\\") and not SIMPLE_NAME.fullmatch(name):
                    line = match[1] + b"\\" + match[2] + match[3]
                    self.scope_escapes += 1
            self.pending = line
        count = min(len(target), len(self.pending))
        target[:count] = self.pending[:count]
        self.pending = self.pending[count:]
        return count


def _identifier(name):
    return name if SIMPLE_NAME.fullmatch(name) else "\\" + name


def _reference(var):
    name = _identifier(var.reference)
    if isinstance(var.bit_index, int):
        return f"{name} [{var.bit_index}]"
    if var.bit_index is not None:
        return f"{name} [{var.bit_index[0]}:{var.bit_index[1]}]"
    return name


def _sha(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _fs(value, label):
    if isinstance(value, bool):
        raise ActivityError(f"invalid {label}")
    try:
        result = Decimal(str(value)) * 10**6
    except InvalidOperation as error:
        raise ActivityError(f"invalid {label}") from error
    if not result.is_finite() or result != result.to_integral_value():
        raise ActivityError(f"{label} must resolve to integral femtoseconds")
    return int(result)


def _profile(profile):
    dut = profile.get("dut_scope")
    if not isinstance(dut, str) or not dut or any(not part for part in dut.split(".")):
        raise ActivityError("invalid DUT scope")
    period_fs = _fs(profile.get("expected_period_ns"), "clock period")
    if period_fs <= 0 or period_fs % 2:
        raise ActivityError("clock period must have a positive integral-fs half period")
    names = []
    for key in ("clock_signal", "reset_signal"):
        name = profile.get(key)
        if not isinstance(name, str) or not name:
            raise ActivityError(f"invalid {key}")
        full = name if name.startswith(dut + ".") else dut + "." + name
        names.append(full)
    if names[0] == names[1] or type(profile.get("reset_inactive")) is not int or profile["reset_inactive"] not in (0, 1):
        raise ActivityError("invalid clock/reset contract")
    _cycles(profile)
    return tuple(dut.split(".")), names, period_fs


def _cycles(profile):
    expected = profile.get("expected_window_cycles", profile.get("window_cycles"))
    if (type(expected) is not int or expected <= 0 or
            ("expected_window_cycles" in profile and "window_cycles" in profile
             and profile["expected_window_cycles"] != profile["window_cycles"])):
        raise ActivityError("missing or inconsistent expected activity duration")
    return expected


def _scan(path, dut_scope):
    """Yield declarations and changes, rejecting ambiguous or incomplete syntax."""
    scopes, declarations, names = [], {}, set()
    timescale = None
    ended = False
    dumping = True
    dump_block = False
    current_time = 0
    try:
        with Path(path).open("rb") as stream:
            adapter = _IcarusScopeStream(stream)
            for token in tokenize(io.BufferedReader(adapter)):
                kind = token.kind
                if kind in HEADER:
                    continue
                if kind == TokenKind.TIMESCALE:
                    if ended or timescale is not None:
                        raise ActivityError("duplicate or late VCD timescale")
                    timescale = token.timescale
                    yield "timescale", timescale
                elif kind == TokenKind.SCOPE:
                    if ended:
                        raise ActivityError("late VCD scope")
                    scopes.append(token.scope.ident)
                elif kind == TokenKind.UPSCOPE:
                    if ended or not scopes:
                        raise ActivityError("unbalanced VCD scope")
                    scopes.pop()
                elif kind == TokenKind.VAR:
                    if ended or tuple(scopes[:len(dut_scope)]) != dut_scope:
                        raise ActivityError("VCD variable outside declared DUT")
                    var = token.var
                    full = ".".join((*scopes, var.ref_str))
                    if full in names or var.size <= 0:
                        raise ActivityError("duplicate or invalid VCD variable")
                    names.add(full)
                    old = declarations.get(var.id_code)
                    real = var.type_.value in ("real", "realtime", "string", "event")
                    if old and (old.size != var.size or
                                (old.type_.value in ("real", "realtime", "string", "event")) != real):
                        raise ActivityError("incompatible VCD aliases")
                    declarations[var.id_code] = var
                    yield "variable", (tuple(scopes), var)
                elif kind == TokenKind.ENDDEFINITIONS:
                    if ended or scopes or timescale is None or not declarations:
                        raise ActivityError("incomplete VCD header")
                    ended = True
                    yield "header_end", None
                elif kind == TokenKind.CHANGE_TIME:
                    if not ended or dump_block or token.time_change < current_time:
                        raise ActivityError("invalid VCD timestamp order")
                    current_time = token.time_change
                    yield "time", current_time
                elif kind in (TokenKind.DUMPOFF, TokenKind.DUMPON, TokenKind.DUMPVARS, TokenKind.DUMPALL):
                    if not ended or dump_block:
                        raise ActivityError("invalid VCD dump block")
                    dump_block = True
                    if kind == TokenKind.DUMPOFF:
                        dumping = False
                    elif kind in (TokenKind.DUMPON, TokenKind.DUMPVARS):
                        dumping = True
                    yield "dump", (current_time, dumping, kind.name)
                elif kind == TokenKind.END:
                    if not dump_block:
                        raise ActivityError("unexpected VCD block end")
                    dump_block = False
                elif kind in CHANGES:
                    change = token.data
                    if not ended or change.id_code not in declarations:
                        raise ActivityError("undeclared VCD value change")
                    if kind == TokenKind.CHANGE_REAL and not math.isfinite(change.value):
                        raise ActivityError("non-finite VCD real value")
                    yield "change", (current_time, change.id_code, change.value, dumping)
                else:
                    raise ActivityError(f"unsupported VCD token: {kind}")
    except (ValueError, EOFError, UnicodeError, VCDParseError) as error:
        if isinstance(error, ActivityError):
            raise
        raise ActivityError(f"invalid VCD: {error}") from error
    if not ended or dump_block:
        raise ActivityError("truncated VCD header or dump block")
    yield "scope_escapes", adapter.scope_escapes
    yield "end", current_time


def prepare_activity_window(raw_path, output_path, profile, begin_ns, end_ns, ports_path=None):
    """Write a new DUT-only VCD for [begin_ns, end_ns), with timestamp zero."""
    dut, _, _ = _profile(profile)
    scalar_bus_aliases = {}
    if ports_path is not None:
        ports = Path(ports_path).read_text().splitlines()
        if len(ports) != len(set(ports)) or any(not name or any(c in name for c in "\t\r\n") for name in ports):
            raise ActivityError("invalid ODB port inventory")
        grouped = {}
        for name in ports:
            match = re.fullmatch(r"(.+)\[(-?[0-9]+)\]", name)
            if match:
                grouped.setdefault(match[1], []).append(int(match[2]))
        scalar_bus_aliases = {name: indices[0] for name, indices in grouped.items()
                              if len(indices) == 1 and name not in ports}
    added_aliases = []
    begin, end = _fs(begin_ns, "window begin"), _fs(end_ns, "window end")
    if begin < 0 or end <= begin:
        raise ActivityError("invalid activity window")
    scale = Fraction(1)
    if profile.get("time_normalization") == "source_to_grading":
        original_period = _fs(profile.get("source_period_ns"), "source clock period")
        if original_period <= 0:
            raise ActivityError("source clock period must be positive")
        scale = Fraction(_fs(profile["expected_period_ns"], "grading clock period"), original_period)
    elif profile.get("time_normalization") is not None:
        raise ActivityError("unsupported waveform time normalization")

    def output_tick(elapsed_fs):
        if profile.get("time_normalization") is None:
            return elapsed_fs // tick_fs
        value = elapsed_fs * scale
        return (value.numerator + value.denominator // 2) // value.denominator
    source, destination = Path(raw_path), Path(output_path)
    if source.resolve() == destination.resolve():
        raise ActivityError("activity source and destination must differ")
    before = source.stat()
    source_sha = _sha(source)
    tick_fs = None
    variables = {}
    writer = None
    source_end_fs = None
    scope_escapes = 0
    with destination.open("x", encoding="ascii") as target:
        try:
            for kind, value in _scan(source, dut):
                if kind == "timescale":
                    tick_fs = value.magnitude.value * UNIT_FS[value.unit.value]
                    if begin % tick_fs or end % tick_fs:
                        raise ActivityError("window boundary not aligned to VCD resolution")
                    output_timescale = value if profile.get("time_normalization") is None else "1 fs"
                    writer = VCDWriter(target, timescale=output_timescale, date="", version="ic_atlas-activity-v1")
                elif kind == "variable":
                    if writer is None:
                        raise ActivityError("VCD timescale must precede variables")
                    scope, var = value
                                                                           
                                                                               
                    if var.id_code in variables:
                        writer.register_alias(scope, _reference(var), variables[var.id_code])
                    else:
                        variables[var.id_code] = writer.register_var(scope, _reference(var), var.type_, size=var.size)
                                                                            
                                                                             
                    if tuple(scope) == tuple(dut) and var.size == 1 and var.bit_index is None and var.reference in scalar_bus_aliases:
                        index = scalar_bus_aliases[var.reference]
                        alias = f"{var.reference} [{index}:{index}]"
                        writer.register_alias(scope, alias, variables[var.id_code])
                        added_aliases.append(alias)
                elif kind == "dump":
                    time, enabled, _ = value
                    if begin <= time * tick_fs < end and not enabled:
                        raise ActivityError("waveform disabled inside measured window")
                elif kind == "change":
                    time, code, sample, enabled = value
                    time_fs = time * tick_fs
                    if time_fs < end:
                        if not enabled and time_fs >= begin:
                            raise ActivityError("disabled waveform value in measured window")
                        writer.change(variables[code], output_tick(max(0, time_fs - begin)), sample)
                elif kind == "end":
                    source_end_fs = value * tick_fs
                elif kind == "scope_escapes":
                    scope_escapes = value
            if source_end_fs is None or source_end_fs < end:
                raise ActivityError("raw waveform ends before trusted window end")
            writer.close(timestamp=output_tick(end - begin))
        finally:
            target.flush()
    after = source.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) or _sha(source) != source_sha:
        raise ActivityError("activity input changed during preparation")
    return {"schema_version": 1, "source_sha256": source_sha, "vcd_sha256": _sha(destination),
            "begin_ns": begin / 10**6, "end_ns": end / 10**6,
            "duration_ns": float((end - begin) * scale / 10**6),
            "source_duration_ns": (end - begin) / 10**6, "time_scale": str(scale),
            "time_unit_fs": tick_fs if profile.get("time_normalization") is None else 1,
            "source_time_unit_fs": tick_fs, "source_end_ns": source_end_fs / 10**6,
            "scope": ".".join(dut), "unique_identifiers": len(variables),
            "odb_port_aliases": added_aliases,
            "odb_ports_sha256": _sha(ports_path) if ports_path is not None else None,
            "icarus_scope_escapes": scope_escapes}


def _unknown_bits(sample, width, ignored=()):
    if sample is None:
        return width - len(ignored)
    if isinstance(sample, str):
        text = sample.lower()
        if len(text) > width or any(char not in "01xz" for char in text):
            raise ActivityError("invalid digital VCD value")
        extension = text[0] if text and text[0] in "xz" else "0"
        return sum(char in "xz" and index not in ignored
                   for index, char in enumerate(text.rjust(width, extension)))
    if not isinstance(sample, int) or sample < 0 or sample >= 2**width:
        raise ActivityError("digital VCD value exceeds declared width")
    return 0


def _unused_net_bits(path, top):
    def unique_pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise ActivityError("duplicate connectivity JSON key")
            result[key] = value
        return result

    raw = Path(path).read_bytes()
    try:
        data = json.loads(raw, object_pairs_hook=unique_pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(ActivityError(value)))
        modules = data["modules"]
        if not isinstance(modules, dict) or top not in modules:
            raise ActivityError("invalid connectivity module inventory")

        def bits(row):
            values = row["bits"]
            if not isinstance(values, list) or any(
                    not ((type(value) is int and value >= 2) or
                         (isinstance(value, str) and value in ("0", "1", "x", "z"))) for value in values):
                raise ActivityError("invalid connectivity bit identity")
            return values

        parents, ranks, connected, projections = {}, {}, set(), {}
        instance_count = leaf_count = 0

        def node(scope, bit):
            if type(bit) is not int:
                return None
            value = (scope, bit)
            if value not in parents:
                parents[value], ranks[value] = value, 0
            return value

        def root(value):
            current = value
            while parents[current] != current:
                current = parents[current]
            while value != current:
                previous = parents[value]
                parents[value] = current
                value = previous
            return current

        def join(left, right):
            left, right = root(left), root(right)
            if left == right:
                return
            if ranks[left] < ranks[right]:
                left, right = right, left
            parents[right] = left
            if ranks[left] == ranks[right]:
                ranks[left] += 1

        def visit(module_name, scope, ancestors):
            nonlocal instance_count, leaf_count
            if module_name in ancestors:
                raise ActivityError("recursive connectivity hierarchy")
            instance_count += 1
            module = modules[module_name]
            cells, ports, netnames = module["cells"], module["ports"], module["netnames"]
            if not all(isinstance(value, dict) for value in (cells, ports, netnames)):
                raise ActivityError("invalid connectivity inventories")
            for port in ports.values():
                if port["direction"] not in ("input", "output", "inout"):
                    raise ActivityError("invalid hierarchy port direction")
                values = bits(port)
                if not scope:
                    connected.update(node(scope, value) for value in values if type(value) is int)
            for name, net in netnames.items():
                values = bits(net)
                offset, upto = net.get("offset", 0), net.get("upto", 0)
                if type(offset) is not int or type(upto) is not int or upto not in (0, 1):
                    raise ActivityError("invalid connectivity bit range")
                full = ".".join((*scope, name))
                if full in projections:
                    raise ActivityError("ambiguous hierarchical net name")
                projections[full] = {
                    offset + (len(values) - 1 - index if upto else index): node(scope, bit)
                    for index, bit in enumerate(values) if type(bit) is int}
            for name, cell in cells.items():
                connections = cell["connections"]
                if not isinstance(connections, dict) or not isinstance(cell["type"], str):
                    raise ActivityError("invalid cell connection inventory")
                values_by_port = {port: bits({"bits": values}) for port, values in connections.items()}
                child_name, child_scope = cell["type"], (*scope, name)
                if child_name not in modules:
                    leaf_count += 1
                    for values in values_by_port.values():
                        connected.update(node(scope, value) for value in values if type(value) is int)
                    continue
                child_ports = modules[child_name]["ports"]
                if not isinstance(child_ports, dict) or set(connections) - set(child_ports):
                    raise ActivityError("instance has an unknown hierarchy port")
                for port, values in values_by_port.items():
                    child_bits = bits(child_ports[port])
                    if not values:
                        continue
                    if len(values) != len(child_bits):
                        raise ActivityError("hierarchy connection width mismatch")
                    for parent_bit, child_bit in zip(values, child_bits):
                        left, right = node(scope, parent_bit), node(child_scope, child_bit)
                        if left is not None and right is not None:
                            join(left, right)
                        elif left is not None or right is not None:
                                                                               
                                                                               
                            connected.add(left if left is not None else right)
                visit(child_name, child_scope, (*ancestors, module_name))

                                                                              
                                                                
        visit(top, (), ())
        connected = {root(value) for value in connected}
        unused = {name: {index for index, value in values.items() if root(value) not in connected}
                  for name, values in projections.items()}
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, ActivityError):
            raise
        raise ActivityError("invalid trusted connectivity JSON") from error
    return unused, {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "top": top,
                    "connected_bit_ids": len(connected),
                    "hierarchical_instances": instance_count, "leaf_cells": leaf_count,
                    "connectivity_policy": "hierarchical-leaf-pins-v1",
                    "unconnected_netname_bits": sum(map(len, unused.values()))}


def _unused_vcd_positions(scope, var, dut, unused):
    name = ".".join((*scope[len(dut):], var.reference))
    if name not in unused:
        return set()
    index = var.bit_index
    if isinstance(index, tuple):
        left, right = index
        step = 1 if right >= left else -1
        indices = list(range(left, right + step, step))
    elif isinstance(index, int):
        indices = [index]
    else:
        indices = list(range(var.size - 1, -1, -1))
    if len(indices) != var.size:
        raise ActivityError("VCD bit range differs from variable width")
    return {position for position, bit in enumerate(indices) if bit in unused[name]}


def validate_activity(path, profile, connectivity_path=None):
    """Validate a normalized complete window; static known signals are valid."""
    dut, required, period_fs = _profile(profile)
    maximum_unknown = profile.get("max_unknown_bit_time_ratio", 0.0)
    if type(maximum_unknown) not in (int, float) or not math.isfinite(maximum_unknown) or not 0 <= maximum_unknown <= 1:
        raise ActivityError("invalid unknown-activity allowance")
    unused, connectivity = ({}, None) if connectivity_path is None else _unused_net_bits(
        connectivity_path, profile.get("design_top"))
    variables, names = {}, {}
    tick_fs, finish = None, None
    first_time = None
    for kind, value in _scan(path, dut):
        if kind == "timescale":
            tick_fs = value.magnitude.value * UNIT_FS[value.unit.value]
        elif kind == "variable":
            scope, var = value
            if var.type_.value in ("real", "realtime", "string", "event"):
                raise ActivityError("power activity requires digital state variables")
            full = ".".join((*scope, var.ref_str))
            names[full] = var.id_code
            ignored = _unused_vcd_positions(scope, var, dut, unused)
            state = variables.setdefault(var.id_code, {"width": var.size, "value": None, "last": 0,
                "unknown_bit_fs": 0, "raw_unknown_bit_fs": 0, "ignored_positions": ignored,
                "changes": 0, "aliases": [], "edges": [], "values": set()})
            state["ignored_positions"].intersection_update(ignored)
            state["aliases"].append(full)
        elif kind == "time":
            if first_time is None:
                first_time = value
        elif kind == "dump" and not value[1]:
            raise ActivityError("normalized waveform contains disabled recording")
        elif kind == "change":
            time, code, sample, _ = value
            state = variables[code]
            time_fs = time * tick_fs
            duration = time_fs - state["last"]
            state["raw_unknown_bit_fs"] += _unknown_bits(state["value"], state["width"]) * duration
            state["unknown_bit_fs"] += _unknown_bits(
                state["value"], state["width"], state["ignored_positions"]) * duration
            if state["value"] != sample:
                state["changes"] += 1
                if any(name in required for name in state["aliases"]):
                    state["edges"].append((time_fs, str(sample)))
            state["value"], state["last"] = sample, time_fs
            if state["width"] == 1:
                state["values"].add(str(sample).lower())
        elif kind == "end":
            finish = value * tick_fs
    if finish is None or finish <= 0 or first_time != 0:
        raise ActivityError("activity window must start at zero and have positive duration")
    missing = [name for name in required if name not in names]
    if missing:
        raise ActivityError("missing required waveform signals: " + ", ".join(missing))
    for name in required:
        if variables[names[name]]["width"] != 1:
            raise ActivityError("clock and reset must be scalar")
    for state in variables.values():
        duration = finish - state["last"]
        state["raw_unknown_bit_fs"] += _unknown_bits(state["value"], state["width"]) * duration
        state["unknown_bit_fs"] += _unknown_bits(
            state["value"], state["width"], state["ignored_positions"]) * duration
    clock, reset = (variables[names[name]] for name in required)
    clock_edges = [(time, val) for time, val in clock["edges"] if time > 0 and time < finish]
    half = period_fs // 2
    clock_regular = (len(clock_edges) >= 3 and all(val in ("0", "1") for _, val in clock_edges)
                     and all(b[0] - a[0] == half and a[1] != b[1]
                             for a, b in zip(clock_edges, clock_edges[1:]))
                     and clock_edges[0][0] <= half and finish - clock_edges[-1][0] <= half)
    bit_count = sum(state["width"] for state in variables.values())
    ignored_count = sum(len(state["ignored_positions"]) for state in variables.values())
    checked_count = bit_count - ignored_count
    if checked_count <= 0:
        raise ActivityError("activity has no connected bits")
    unknown = sum(state["unknown_bit_fs"] for state in variables.values())
    raw_unknown = sum(state["raw_unknown_bit_fs"] for state in variables.values())
    ratio = unknown / (finish * checked_count)
    duration_matches = finish == _cycles(profile) * period_fs
    checks = {"clock_period_and_edges": clock_regular and not clock["unknown_bit_fs"],
              "reset_inactive": reset["values"] == {str(profile["reset_inactive"])},
              "unknown_activity_within_policy": ratio <= maximum_unknown,
              "expected_duration": duration_matches}
    observations = {}
    for name in profile.get("observation_signals", []):
        full = name if name.startswith(".".join(dut) + ".") else ".".join((*dut, name))
        if full in names:
            state = variables[names[full]]
            observations[full] = {"present": True, "changes": max(0, state["changes"] - 1),
                                  "scalar_values": sorted(state["values"]),
                                  "unknown_bit_ns": state["unknown_bit_fs"] / 10**6}
        else:
            observations[full] = {"present": False}
    bad = [state for state in variables.values() if state["unknown_bit_fs"]]
    if connectivity_path is not None and _sha(connectivity_path) != connectivity["sha256"]:
        raise ActivityError("connectivity input changed during activity validation")
    return {"schema_version": 1, "complete": True, "passed": all(checks.values()), "checks": checks,
            "vcd_sha256": _sha(path), "scope": ".".join(dut), "duration_ns": finish / 10**6,
            "time_unit_fs": tick_fs, "declared_signals": len(names), "unique_identifiers": len(variables),
            "alias_count": len(names) - len(variables), "unique_bits": bit_count,
            "checked_unique_bits": checked_count, "structurally_unconnected_bits": ignored_count,
            "raw_unknown_bit_ns": raw_unknown / 10**6,
            "ignored_unknown_bit_ns": (raw_unknown - unknown) / 10**6,
            "connectivity": connectivity,
            "unknown_bit_time_ratio": ratio, "unknown_bit_ns": unknown / 10**6,
            "unknown_identifier_count": len(bad),
            "unknown_examples": [state["aliases"] for state in bad[:30]],
            "clock": {"signal": required[0], "expected_period_ns": period_fs / 10**6,
                      "rising_edges": sum(val == "1" for _, val in clock_edges),
                      "falling_edges": sum(val == "0" for _, val in clock_edges)},
            "reset": {"signal": required[1], "inactive": profile["reset_inactive"],
                      "observed_values": sorted(reset["values"])}, "observations": observations}
