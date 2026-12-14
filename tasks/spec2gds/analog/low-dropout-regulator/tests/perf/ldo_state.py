"""Bounded ngspice42 binary-state inspection; no simulator or solver changes.

Only native-endian, padded real transient/OP and complex AC files are accepted.
All data are checked for finite values; headers, dimensions and endpoints fail
closed. Reading a plot never establishes a SPICE circuit's initial state.
"""
import hashlib
import math
import mmap
import os
from pathlib import Path
import re
import stat
import struct
import sys


class StateError(ValueError):
    """Malformed, incomplete, unsupported, or scientifically unusable state."""


_KINDS = {'Transient Analysis': 'transient', 'Operating Point': 'op',
          'AC Operating Point': 'ac_op', 'AC Analysis': 'ac'}
_NODE = re.compile(r'[A-Za-z0-9_.$:#/+-]{1,1024}\Z')


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class Raw:
    """A validated, read-only mapped native raw file. Use as a context manager."""

    def __init__(self, path, expected_kind=None, *, max_bytes=2 * 1024 ** 3,
                 max_variables=200000, max_points=10000000):
        self.path = Path(path)
        self._fd = None
        self._map = None
        try:
            self._fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
            info = os.fstat(self._fd)
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= max_bytes:
                raise StateError('Raw input must be a nonempty bounded regular file')
            self._identity = _identity(info)
            self._map = mmap.mmap(self._fd, 0, access=mmap.ACCESS_READ)
            delimiter = b'\nBinary:\n'
            end = self._map.find(delimiter, 0, min(info.st_size, 16 * 1024 ** 2))
            if end < 0:
                raise StateError('Missing bounded binary raw header')
            self.offset = end + len(delimiter)
            try:
                header = self._map[:end + 1].decode('ascii')
            except UnicodeDecodeError as error:
                raise StateError('Raw header is not ASCII') from error
            if header.count('Variables:\n') != 1:
                raise StateError('Missing or repeated Variables table')
            head, variable_text = header.split('Variables:\n')
            fields = {}
            for line in head.splitlines():
                if ':' not in line:
                    raise StateError('Malformed raw header field')
                name, value = line.split(':', 1)
                if name in fields:
                    raise StateError('Repeated raw header field: ' + name)
                fields[name] = value.strip()
            self.kind = _KINDS.get(fields.get('Plotname'))
            if self.kind is None or (expected_kind is not None and self.kind != expected_kind):
                raise StateError('Unexpected raw plot kind')
            flags = fields.get('Flags', '').split()
            expected_flags = ['complex'] if self.kind == 'ac' else ['real']
            if flags != expected_flags:
                raise StateError('Unsupported flags or value representation')
            self.is_complex = self.kind == 'ac'
            try:
                self.variable_count = int(fields['No. Variables'])
                self.point_count = int(fields['No. Points'])
            except (KeyError, ValueError) as error:
                raise StateError('Missing or invalid raw dimensions') from error
            if not 1 <= self.variable_count <= max_variables or not 1 <= self.point_count <= max_points:
                raise StateError('Raw dimensions exceed bounds')
            if self.kind in ('op', 'ac_op') and self.point_count != 1:
                raise StateError('An OP file must contain exactly one point')
            if 'Dimensions' in fields and fields['Dimensions'] != str(self.point_count):
                raise StateError('Unsupported multidimensional plot')
            self.variables = []
            names = set()
            self.voltage_indices = {}
            for line in variable_text.splitlines():
                parts = line.split()
                if len(parts) < 3 or parts[0] != str(len(self.variables)):
                    raise StateError('Invalid variable index/table')
                name, kind = parts[1:3]
                for attribute in parts[3:]:
                    if attribute == 'dims=1':
                        continue
                    if (self.kind == 'ac' and not self.variables and name == 'frequency'
                            and kind == 'frequency' and attribute == 'grid=3'):
                        continue
                    raise StateError('Unsupported variable dimensions or plotting attributes')
                if name.lower() in names:
                    raise StateError('Repeated variable name')
                names.add(name.lower())
                index = len(self.variables)
                self.variables.append((name, kind))
                if kind == 'voltage':
                    match = re.fullmatch(r'v\(([^()]+)\)', name, flags=re.I)
                    if not match or not _NODE.fullmatch(match[1]):
                        raise StateError('Unsupported or unsafe voltage node name')
                    node = match[1].lower()
                    if node in self.voltage_indices:
                        raise StateError('Repeated voltage node')
                    self.voltage_indices[node] = index
            if len(self.variables) != self.variable_count or not self.voltage_indices:
                raise StateError('Variable count mismatch or missing voltage vectors')
            if self.kind == 'transient' and self.variables[0] != ('time', 'time'):
                raise StateError('Transient must start with its time scale')
            if self.kind == 'ac' and self.variables[0] != ('frequency', 'frequency'):
                raise StateError('AC must start with its frequency scale')
            doubles = self.variable_count * (2 if self.is_complex else 1)
            self.stride = doubles * 8
            if self.offset + self.point_count * self.stride != info.st_size:
                raise StateError('Raw byte length does not match declared dimensions')
            self._row_format = struct.Struct(('<' if sys.byteorder == 'little' else '>') + str(doubles) + 'd')
            previous_scale = None
            for index in range(self.point_count):
                values = self._doubles(index)
                if not all(math.isfinite(value) for value in values):
                    raise StateError('Nonfinite raw value')
                if self.kind in ('transient', 'ac'):
                    scale = values[0]
                    if self.is_complex and values[1] != 0:
                        raise StateError('Complex frequency scale is invalid')
                    if scale < 0 or (self.kind == 'ac' and scale == 0):
                        raise StateError('Invalid time/frequency scale')
                    if previous_scale is not None and scale <= previous_scale:
                        raise StateError('Time/frequency scale is not strictly increasing')
                    previous_scale = scale
            self.sha256 = hashlib.sha256(self._map).hexdigest()
            self.assert_unchanged()
            self.metadata = {'path': str(self.path), 'sha256': self.sha256,
                             'kind': self.kind, 'plotname': fields['Plotname'], 'flags': flags,
                             'variable_count': self.variable_count, 'point_count': self.point_count,
                             'voltage_node_count': len(self.voltage_indices),
                             'native_byteorder': sys.byteorder,
                             'bytes': info.st_size, 'all_values_finite': True}
        except Exception:
            self.close()
            raise

    def _doubles(self, index):
        self.assert_unchanged()
        if not 0 <= index < self.point_count:
            raise StateError('Point index out of range')
        return self._row_format.unpack_from(self._map, self.offset + index * self.stride)

    def row(self, index):
        values = self._doubles(index)
        if self.is_complex:
            return tuple(complex(values[i], values[i + 1]) for i in range(0, len(values), 2))
        return values

    def voltage_state(self, index=-1):
        if self.is_complex:
            raise StateError('An AC response cannot be used as a DC voltage seed')
        if index == -1:
            index = self.point_count - 1
        row = self.row(index)
        self.assert_unchanged()
        return {node: row[position] for node, position in self.voltage_indices.items()}

    def require_endpoint(self, expected_time, *, tolerance=1e-12):
        if self.kind != 'transient' or not math.isfinite(expected_time) or expected_time <= 0:
            raise StateError('A positive transient endpoint is required')
        actual = self.row(self.point_count - 1)[0]
        if tolerance < 0 or not math.isfinite(tolerance) or abs(actual - expected_time) > tolerance:
            raise StateError('Transient did not reach its declared final time')
        self.assert_unchanged()
        return actual

    def assert_unchanged(self):
        if (self._fd is None or _identity(os.fstat(self._fd)) != self._identity
                or _identity(os.stat(self.path, follow_symlinks=False)) != self._identity):
            raise StateError('Raw artifact changed while being inspected')

    def close(self):
        if self._map is not None:
            self._map.close()
            self._map = None
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def read_raw(path, expected_kind=None, **bounds):
    return Raw(path, expected_kind, **bounds)


def tail_voltage_stats(raw, *, start_time, expected_stop, endpoint_tolerance=1e-12):
    """Exact piecewise-linear window extrema, requiring a complete time window."""
    raw.require_endpoint(expected_stop, tolerance=endpoint_tolerance)
    if not math.isfinite(start_time) or not 0 <= start_time < expected_stop:
        raise StateError('Invalid tail window')
    first_time = raw.row(0)[0]
    if first_time > start_time + endpoint_tolerance:
        raise StateError('Raw file does not cover the requested tail-window start')
    indices = list(raw.voltage_indices.items())
    minima = [math.inf] * len(indices)
    maxima = [-math.inf] * len(indices)
    previous = None
    used_points = 0
    for point in range(raw.point_count):
        row = raw.row(point)
        if row[0] >= start_time:
            if used_points == 0 and previous is not None and previous[0] < start_time:
                fraction = (start_time - previous[0]) / (row[0] - previous[0])
                for j, (_, position) in enumerate(indices):
                    value = previous[position] + fraction * (row[position] - previous[position])
                    minima[j] = maxima[j] = value
            for j, (_, position) in enumerate(indices):
                minima[j] = min(minima[j], row[position])
                maxima[j] = max(maxima[j], row[position])
            used_points += 1
        previous = row
    if used_points < 2:
        raise StateError('Too few tail samples to assess stability')
    stats = {node: {'minimum_v': minima[j], 'maximum_v': maxima[j],
                     'pp_v': maxima[j] - minima[j]}
             for j, (node, _) in enumerate(indices)}
    largest = max(stats, key=lambda node: stats[node]['pp_v'])
    raw.assert_unchanged()
    return {'raw': raw.metadata, 'requested_window_s': [start_time, expected_stop],
            'observed_file_bounds_s': [first_time, raw.row(raw.point_count - 1)[0]],
            'tail_sample_points': used_points, 'all_voltage_nodes_included': True,
            'maximum_pp_v': stats[largest]['pp_v'], 'maximum_pp_node': largest,
            'minimum_voltage_v': min(minima), 'maximum_voltage_v': max(maxima),
            'node_stats': stats}


def nodeset_from_endpoint(raw, *, expected_stop, endpoint_tolerance=1e-12):
    """Return physical-node initial guesses and the explicitly excluded intrinsics."""
    raw.require_endpoint(expected_stop, tolerance=endpoint_tolerance)
    values = raw.voltage_state()
    excluded = {name: value for name, value in values.items() if name.startswith('m.')}
    seeds = {name: value for name, value in values.items() if name != '0' and name not in excluded}
    text = ''.join(f'.nodeset v({name})={value:.17g}\n' for name, value in sorted(seeds.items()))
    return {'raw': raw.metadata, 'nodeset_text': text, 'seed_count': len(seeds),
            'all_voltage_values': values, 'runtime_intrinsic_nodes_not_seeded': excluded,
            'scope': 'Physical-node DC initial guesses only; not dynamic-state restoration.'}


def compare_dc_to_endpoint(transient, dc, *, expected_stop, absolute_tolerance,
                           endpoint_tolerance=1e-12):
    """Compare every voltage, including runtime intrinsic nodes; node sets must match."""
    transient.require_endpoint(expected_stop, tolerance=endpoint_tolerance)
    if dc.kind not in ('op', 'ac_op') or not math.isfinite(absolute_tolerance) or absolute_tolerance < 0:
        raise StateError('A single-point OP and explicit nonnegative finite budget are required')
    initial = transient.voltage_state()
    final = dc.voltage_state()
    if initial.keys() != final.keys():
        raise StateError('Transient/OP voltage-node sets differ')
    differences = [(name, abs(final[name] - value)) for name, value in initial.items()]
    differences.sort(key=lambda item: item[1], reverse=True)
    transient.assert_unchanged()
    dc.assert_unchanged()
    return {'transient': transient.metadata, 'dc': dc.metadata,
            'all_voltage_nodes_compared': len(differences),
            'runtime_intrinsic_nodes_included': True,
            'maximum_absolute_difference_v': differences[0][1],
            'maximum_difference_node': differences[0][0],
            'largest_differences_v': differences[:12], 'absolute_budget_v': absolute_tolerance,
            'passed': differences[0][1] <= absolute_tolerance}
