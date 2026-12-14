"""Ordered pin schema for the fixed experiment."""
import json
from pathlib import Path
INTERFACE=json.loads(Path(__file__).with_name('interface.json').read_text())
INPUTS=[name for name in INTERFACE['inputs'] if name!='clk']
OUTPUTS=list(INTERFACE['outputs'])
