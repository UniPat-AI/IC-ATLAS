"""Private output qualification for the v2 black box (the same masks as the hidden gold).

Functional rules: data become x when their enable is exactly binary 0 (an unknown enable keeps the data).
SRAM request rules: data become x when their enable is not exactly 1 (waddr/wdata need we = 1, raddr needs re = 1).
A batch row carries every output at 4 ns and the SRAM pins again at 9 ns ('<pin>@9ns'); each sample is masked by
the enable of the same sample. sram0_rdata is never masked."""
import json
from pathlib import Path

WHEN = {'enable_is_exact_binary_zero': lambda v: v == 0 or v == '0',
        'enable_is_not_exact_one': lambda v: not (v == 1 or v == '1')}


class Qualifier:
    def __init__(self, path):
        self.policy = json.loads(Path(path).read_text())
        if self.policy['format'] != 'chip-output-qualification-v2':
            raise ValueError('unsupported output qualification')
        self.fields = self.policy['fields']                 # batch row layout: name -> width, in row order
        self.outputs = self.policy['outputs']               # live snapshot outputs: name -> width
        self.names = list(self.fields)
        self.rules = self.policy['rules']
        targeted = []
        for rule in self.rules:
            if rule.get('mask_when') not in WHEN or not rule['data'] or rule['enable'] in rule['data']:
                raise ValueError('invalid qualification rule')
            if self.fields.get(rule['enable']) != 1 or any(name not in self.fields for name in rule['data']):
                raise ValueError('qualification rule names unknown fields')
            targeted += rule['data']
        if len(targeted) != len(set(targeted)) or set(targeted) & {r['enable'] for r in self.rules}:
            raise ValueError('overlapping qualification data or masked control')

    def _apply(self, values, widths, suffix_filter):
        result = dict(values)
        for rule in self.rules:
            enable = rule['enable']
            if not suffix_filter(enable) or enable not in values:
                continue
            if WHEN[rule['mask_when']](values[enable]):
                for name in rule['data']:
                    result[name] = 'x' * widths[name]
        return result

    def outputs_view(self, values):
        """A live snapshot of the black-box output pins (no '@9ns' fields)."""
        if set(values) != set(self.outputs):
            raise ValueError('incomplete output snapshot')
        return self._apply(values, self.outputs, lambda name: '@' not in name)

    def row(self, line):
        fields = line.split()
        if len(fields) != len(self.names) or any(len(word) != self.fields[name] or set(word) - set('01xz')
                                                 for name, word in zip(self.names, fields)):
            raise ValueError('invalid complete output row')
        values = self._apply(dict(zip(self.names, fields)), self.fields, lambda name: True)
        return ' '.join(values[name] for name in self.names)

    def text(self, raw):
        return ''.join(self.row(line) + '\n' for line in raw.splitlines())
