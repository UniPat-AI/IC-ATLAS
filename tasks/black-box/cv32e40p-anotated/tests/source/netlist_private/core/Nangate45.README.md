# Summary

The Nangate Open Cell Library is a generic open-source, standard-cell
library provided for the purposes of research, testing, and exploring EDA
flows. This library is purposely non-manufacturable.

Version: PDKv1.3_v2010_12.Apache.CCL

# Source

Downloaded from https://projects.si2.org/openeda.si2.org/project/showfiles.php?group_id=63#503

# Modifications

- Performed abstract generation from the gds files to avoid polygon pin shapes in the LEF.
- Added additional files and info required for the OpenROAD flow.
- Fix contact enclosure by poly on cell `AOI21_X1` (rule CONTACT.5).
- Added LICENSE.

Power tools v3.3 extend simulation-only declared-init parameters to DLH_X1/DLH_X2 and DLL_X1/DLL_X2, checking original fixed-Liberty D/G or D/!GN latch semantics. All other modules, including existing FF parameters, remain byte identical to v3.2. Default internal state remains X; no physical power-on capability is claimed.
