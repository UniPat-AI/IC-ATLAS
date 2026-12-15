"""Validate the verified-netlist scoring module."""
from pathlib import Path
import hashlib as _hashlib
_HERE = Path(__file__).resolve().parent
if _hashlib.sha256((_HERE / 'gold_production.py').read_bytes()).hexdigest() != 'aa4efb9064b60b4b70f9c64ae24032f2d021f91dd5759997c6e347b3d4e9a89e':
    raise RuntimeError('frozen current-gold API dependency changed')
if _hashlib.sha256((_HERE / 'baseline_rebind.py').read_bytes()).hexdigest() != 'b387d95919ca0c6308043f116afa1a016fad1176282cd4b8b97e8908fb565b58':
    raise RuntimeError('frozen current-gold API dependency changed')
import gold_production as _gold
import baseline_rebind as _rebind

_settings = _gold._json(Path(__file__).with_name('current-gold-settings.json'))
_guard = _gold.validate_current(**_settings['producer_guard'])
_api = _rebind.entry_api(_settings['scorer'], _guard)
globals().update({name: value for name, value in vars(_api).items()
                  if not name.startswith('__')})
