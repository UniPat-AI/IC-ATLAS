"""Restore scalarized top-level bus ports in a parsed Yosys netlist."""
import copy
import json
from pathlib import Path
import re
import sys


def restore(design, top):
    result = copy.deepcopy(design)
    module = result['modules'][top]
    groups = {}
    for name, port in module['ports'].items():
        match = re.fullmatch(r'(.+)\[([0-9]+)\]', name)
        if match and len(port['bits']) == 1:
            base, index = match.group(1), int(match.group(2))
            if str(index) != match.group(2):
                raise ValueError('ambiguous bus index: ' + name)
            groups.setdefault(base, {})[index] = name
    if groups and any(cell['type'] == top for mod in result['modules'].values()
                      for cell in mod.get('cells', {}).values()):
        raise ValueError('top-level module is instantiated')
    for base, members in groups.items():
        indices = sorted(members)
        if base in module['ports'] or indices != list(range(indices[0], indices[-1] + 1)):
            raise ValueError('ambiguous or incomplete bus: ' + base)
        ports = [module['ports'][members[index]] for index in indices]
        directions = {port['direction'] for port in ports}
        if len(directions) != 1 or not directions <= {'input', 'output', 'inout'}:
            raise ValueError('inconsistent bus direction: ' + base)
        bits = [port['bits'][0] for port in ports]
        port = dict(direction=ports[0]['direction'], bits=bits, offset=indices[0])
        existing = module['netnames'].get(base)
        if existing is not None and (existing['bits'] != bits
                                     or existing.get('offset', 0) != indices[0]
                                     or existing.get('upto', 0)):
            raise ValueError('bus conflicts with internal net: ' + base)
        for name in members.values():
            del module['ports'][name]
        module['ports'][base] = port
        if existing is None:
            module['netnames'][base] = dict(bits=bits, offset=indices[0],
                                           hide_name=0, attributes={})
    return result


if __name__ == '__main__':
    source, output, top = sys.argv[1:]
    design = json.loads(Path(source).read_bytes())
    Path(output).write_text(json.dumps(restore(design, top)) + '\n')
