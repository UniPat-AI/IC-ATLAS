# phase-locked-loop: current scoring scope

This package is the specification-to-GDS task. It has no fixed target netlist,
source-netlist LVS target or fixed device inventory. This compatibility filename
does not define a separate fixed-netlist scoring mode.

The current requirements are in `TESTING.md`, and the current final-score
contract is in `SCORE_SPEC.md`. Native physical or functional rejection gives
`final_score = 0`. Otherwise the final score is `product(axis_ratio ** exponent)`.
The exponents are 1 for lock_jitter and 1/2 for area, tuning_range and power.
The ratios, directions and fixed metric offsets remain those in `TESTING.md`.
The qualified live reference scores 1, a better qualified design may exceed 1,
and there is no additive base credit, minimum reward, axis cap or total cap.

The independent OTQ score follows `instruction.md`; this filename does not
change its CPU-time integral or historical discount. The original fixed-netlist
variant and its historical measurements remain in the upstream archive and do
not apply to this delivered task.
