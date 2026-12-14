"""Load an unchanged common entry with the guarded current-gold scoring API.

Only private Python import wiring is adapted. Existing entry/core source files,
functional verdicts, numerical functions and raw metrics remain unchanged.
"""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import types

import gold_production as gold
import baseline_rebind as rebind
from gold_transport_support import canonical, remove_leaf


def run(settings_path, config_path, *, log_root=Path('/logs/verifier')):
    # This must precede settings/source/producer reads: a missing guard cannot
    # leave an earlier numeric reward behind before the old entry starts.
    root = canonical(Path(log_root))
    root.mkdir(parents=True, exist_ok=True)
    for name in ('reward.txt', 'reward.json'):
        remove_leaf(root / name)
    settings = gold._json(Path(settings_path).resolve())
    gold.require(settings.get('format') == 'chip-verified-oracle-gold-entry-settings-v1',
                 'private current producer entry settings required')
    entry_ref, core_ref = settings['entry'], settings['scorer']
    entry_path = rebind._path(entry_ref)
    rebind._path(core_ref)
    allowed = {
        'a3618a195c52e51a3c30f2a7d2344cadbad5e84c7e1fcaebf7ce07bb4cbbe7df',
        '3d02518643e01f721649392fa120119f92e5cc9a5e97aa4ccecd7db3546c4b81',
        'd32340acb11f4be39933344ce9f0bc7e87377e0e1068db0c966ecf4b502e4110',
    }
    # Other frozen transport profiles can be supplied with an explicit exact
    # expected pin; this does not change their source or score semantics.
    gold.require(entry_ref['sha256'] in allowed or
                 entry_ref['sha256'] == settings.get('expected_frozen_entry_sha256'),
                 'unsupported frozen outer entry')
    guard_kwargs = dict(settings['producer_guard'])
    guard_kwargs.pop('output', None)
    gold.require(settings.get('guard_kind') == 'released', 'sealed complete gold release required')
    check = gold.validate_current(**guard_kwargs)
    api = rebind.entry_api(core_ref, check)
    module = types.ModuleType('ppa_scoring')
    module.__dict__.update(vars(api))
    module.__name__ = 'ppa_scoring'
    module.__file__ = str(rebind._path(core_ref))
    previous = sys.modules.get('ppa_scoring')
    sys.modules['ppa_scoring'] = module
    sys.path.insert(0, str(entry_path.parent))
    try:
        spec = importlib.util.spec_from_file_location('_verified_gold_frozen_outer', entry_path)
        outer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(outer)
        from cycle_weighting import install
        install(outer)
        return outer.main(config_path, log_root=Path(log_root))
    finally:
        sys.path.remove(str(entry_path.parent))
        if previous is None:
            sys.modules.pop('ppa_scoring', None)
        else:
            sys.modules['ppa_scoring'] = previous


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--log-root', default='/logs/verifier')
    args = parser.parse_args()
    raise SystemExit(run(args.settings, args.config, log_root=Path(args.log_root)))
