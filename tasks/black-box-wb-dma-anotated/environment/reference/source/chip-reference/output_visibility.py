"""Private output validity projection; no extra model reads or time advances."""
import json
from pathlib import Path
GROUPS = json.loads(Path(__file__).with_name('output-visibility.json').read_text())['groups']
WIDTHS = json.loads(Path(__file__).with_name('interface.json').read_text())['outputs']
QUALIFIED_PORTS = {name for group in GROUPS for name in group['data']}

def qualify(outputs):
    result = dict(outputs)
    for group in GROUPS:
        if any(outputs[name] == 0 or outputs[name] == '0' for name in group['qualifiers']):
            for name in group['data']:
                result[name] = 'x' * WIDTHS[name]
    return result
