"""Reduce the one shared native AC response without rerunning an analysis."""
import math

# Scored supply feedthrough: the worst (largest) |v(ldo_out)| for the 1 V AC
# supply excitation over every native 10-per-decade sample from 1 kHz to 1 MHz
# inclusive. A worst case over the band cannot be met by a transfer null placed
# at one test frequency.
BAND_HZ = (1e3, 1e6)
BAND_SAMPLES = 31
BAND_FREQUENCY_RTOL = 1e-8


def reduce_response(response):
    if (response.point_count != 91 or response.variable_count != 2
            or abs(response.row(0)[0].real-1) > 1e-9
            or abs(response.row(90)[0].real-1e9) > 1):
        raise ValueError('Incomplete AC frequency response')
    result = {}
    for name, frequency in [('psrr100', 100.0), ('psrr100k', 1e5)]:
        matches = [response.row(i) for i in range(response.point_count)
                   if abs(response.row(i)[0].real-frequency) < .001]
        if len(matches) != 1:
            raise ValueError('Missing/ambiguous AC response at ' + str(frequency) + ' Hz')
        magnitude = abs(matches[0][1])
        if not math.isfinite(magnitude):
            raise ValueError('Nonfinite AC supply-feedthrough response')
        result[name + '_lin'] = magnitude
        # A valid zero response is not turned into a numerical failure merely
        # to populate a diagnostic logarithm. It is explicit null in JSON/text.
        result[name] = 20 * math.log10(magnitude) if magnitude > 0 else None
    low, high = BAND_HZ
    band = [response.row(i) for i in range(response.point_count)
            if low * (1 - BAND_FREQUENCY_RTOL) <= response.row(i)[0].real <= high * (1 + BAND_FREQUENCY_RTOL)]
    if (len(band) != BAND_SAMPLES or abs(band[0][0].real - low) > low * BAND_FREQUENCY_RTOL
            or abs(band[-1][0].real - high) > high * BAND_FREQUENCY_RTOL):
        raise ValueError('Incomplete 1 kHz..1 MHz AC supply-feedthrough band')
    magnitudes = [abs(row[1]) for row in band]
    if not all(math.isfinite(value) for value in magnitudes):
        raise ValueError('Nonfinite AC supply-feedthrough band response')
    # The first (lowest-frequency) sample attaining the maximum is reported.
    peak = max(range(len(band)), key=lambda index: magnitudes[index])
    result['psrr_band_max_lin'] = magnitudes[peak]
    result['psrr_band_max'] = 20 * math.log10(magnitudes[peak]) if magnitudes[peak] > 0 else None
    result['psrr_band_max_freq'] = band[peak][0].real
    return result
