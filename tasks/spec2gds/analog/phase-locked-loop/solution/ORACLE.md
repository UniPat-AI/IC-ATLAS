# Oracle for phase-locked-loop (both variants)

Round-3 oracle (2026-11-02, candidate v1g): a type-2 charge-pump PLL derived from the upstream macro and its floorplan (ring and trim array on the left, divider top right, binary-to-thermometer decoder right). The spec and netlist variants use the same GDS, and the netlist variant's given netlist is the matching netlist (top cell `oscillator_core`, 1312 devices in 40 inventory keys).

Changes from the upstream macro:

- A phase-frequency detector (two static flip-flops, transmission-gate-AND reset path), a source-switched charge pump and a series-R loop filter (R with C1, in parallel with C2) replace the XOR phase detector, sampling filter and non-overlap generator.
- The two /2 front stages and the varactors are removed. The ring runs at about 1.0-1.5 GHz, and `ua[1]` tunes it through a header and V-I bias onto a virtual supply (ring PMOS sources on the virtual supply, bodies on VDD).
- Flip-flops below VCO rate are static transmission-gate flip-flops; the VCO-rate dual-modulus stage stays TSPC.
- The swallow counter is synchronous, with a matched transmission-gate-AND tree, buffered q outputs and a buffered `pre`. Every divider code counts exactly up to the top of the VCO band on PEX (57/57 runs at tt, ss and ff; fs and sf were not swept).
- `rst_n` is now functional: in reset an NMOS holds a ring node and the PFD stays reset.
- The bottom capacitor row and the left M4 supply strip are removed.

Kept: the three-stage ring and trim-array structure, the trim coding, the N mapping, the `sc_*` cells and the binary-to-thermometer logic.

- GDS SHA-256 `a252634b69bc91d27d7fb60402c1c826300a6bb9288d919899f3b3daba02d305`; given netlist SHA-256 `acb2b3c6a26398499e369e7d573d80d03e6fe36cc3cefd2aa1ae8fbd23419612`.
- Source: `_work/oracle_opt/phase-locked-loop/final/` (full report in `REPORT.md` there).
- Bounding box 8,005.4 µm² (previous oracle r2a 20,115.0 µm², upstream 36,347.4 µm²).
- Installed v3 tests, one live-oracle leg (`_work/agent_pll_lock/rev/cal/a252634b/h`): 105/105 gates pass. Every lock gate is used to at most 10 % of its limit at every lock point and corner.
- Netlist-variant self-check on the installed netlist tests (`runs/netlist_v3_v1g_cal`): reward 1.0 (DRC 0, strict LVS, exact inventory).
- Scored axes of this oracle: lock_jitter (`pll_lock_response.worst_period_spread`) 0.00138, tuning_range (`pll_control_response.worst_frequency_ratio`) 1.16519, power (`pll_lock_response.worst_settled_input_power_w`) 0.00240303 W.
- Device voltage: thin-oxide 1.811 V (gate 1.98 V); no 3.3 V or 5 V devices.
- There is no vs-previous reward: the previous oracle (r2a) runs at ua[0] about 20.3-21.1 MHz between ua[1] 0.45 V and 0.80 V, below the v3 lock range of 22.8-26.5 MHz, so it was not run as a live reference. For orientation only, hand-computed from two independent runs at different lock points against the fin4dc candidate (same area as r2a): area 2.51×, power 2.33×, tuning range 1.106×, lock jitter 0.545× (worse), product about 3.5.

Known limitations:

- Near the bottom of its tuning curve (ua[1] about 0.52-0.57 V, about 1.08-1.10 GHz ring frequency at tt) the loop is still settling at 2 µs and lock is unreliable: on the earlier p1-p5 points v1g passed 73 of 74 gates (lock ratio 0.99850 at its lowest point). The v3 lock points sit at ua[1] 0.64-0.95 V.
- Supply rails are thin (VSS 1 µm M1, VDD 1 µm M1 plus 1 µm M3); no electromigration analysis was done.
- Not simulated: a full ua[1] DC sweep, PEX counts at fs and sf, resistor deviation, multi-seed lock with perturbed resistors.
