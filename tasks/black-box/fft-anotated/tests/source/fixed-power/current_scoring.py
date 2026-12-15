"""Canonical current-gold provenance facade; original 1fc owns numerical math."""
from pathlib import Path
import hashlib as _hashlib
_HERE = Path(__file__).resolve().parent
if _hashlib.sha256((_HERE / 'gold_production.py').read_bytes()).hexdigest() != 'aa4efb9064b60b4b70f9c64ae24032f2d021f91dd5759997c6e347b3d4e9a89e':
    raise RuntimeError('frozen current-gold API dependency changed')
if _hashlib.sha256((_HERE / 'baseline_rebind.py').read_bytes()).hexdigest() != 'f52d287cb7b089c7b7a9a1a02aafa939e49326e17f36b3000c7e91326ea7a96d':
    raise RuntimeError('frozen current-gold API dependency changed')
import gold_production as _gold
import baseline_rebind as _rebind

_settings = _gold._json(Path(__file__).with_name('current-gold-settings.json'))
_guard = _gold.validate_current(**_settings['producer_guard'])
_api = _rebind.entry_api(_settings['scorer'], _guard)
globals().update({name: value for name, value in vars(_api).items()
                  if not name.startswith('__')})
