"""Stated measurement ceiling for the gated 100 kHz CMRR.

The common fixture is a mismatch-free TT simulation: the two DUT copies are
the same extracted netlist and no device mismatch is modeled. Its common-mode
gain is therefore limited only by circuit asymmetry, and a perfectly symmetric
layout can report a common-mode rejection far beyond anything a fabricated
input pair reaches (random device mismatch limits real CMRR well below
120 dB). The functional gate `cmrr_100k_bounded range 82.1 120` (at
least 82.1 dB, 2 dB below the oracle) uses the native 100 kHz result clipped
at this ceiling; the native value stays published unchanged as
`cmrr.cmrr_100k`. CMRR is not a scored axis.
"""
import math

CMRR_CEILING_DB = 120.0
RAW_KEY = 'cmrr.cmrr_100k'
SCORED_KEY = 'cmrr.cmrr_100k_bounded'


def bounded_cmrr(values, deck='cmrr'):
    """Return {<deck>.cmrr_100k_bounded: min(native 100 kHz CMRR, ceiling)} as a metric string.

    A missing or nonfinite native value yields no bounded value, so the
    required-measurement check reports the same execution error as before.
    """
    try:
        native = float(values[deck + RAW_KEY[len('cmrr'):]])
    except (KeyError, TypeError, ValueError, OverflowError):
        return {}
    if not math.isfinite(native):
        return {}
    return {deck + SCORED_KEY[len('cmrr'):]: format(min(native, CMRR_CEILING_DB), '.17g')}
