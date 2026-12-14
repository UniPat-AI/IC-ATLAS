#!/usr/bin/env bash
set -euo pipefail
source /OpenROAD-flow-scripts/env.sh
export SETUP_PERIOD=${SETUP_PERIOD:-4.2}
export TIMING_DRIVEN=${TIMING_DRIVEN:-1}
export THREADS=${THREADS:-2}
export CTS_CLUSTER_SIZE=${CTS_CLUSTER_SIZE:-80}
export CTS_CLUSTER_DIAMETER=${CTS_CLUSTER_DIAMETER:-180}
export CTS_SETUP_PERIOD=${CTS_SETUP_PERIOD:-4.0}
export CTS_BUFFERS=${CTS_BUFFERS:-'sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16'}
export CTS_ROOT=${CTS_ROOT:-sky130_fd_sc_hd__clkbuf_16}
export REFINE_TIMING=${REFINE_TIMING:-1}
export RECOVER_AREA=${RECOVER_AREA:-1}
export RECOVER_EXTRA=${RECOVER_EXTRA:-1}
export RECOVER_DRIVE=${RECOVER_DRIVE:-1}
export RECOVER_DRIVE_EXTRA=${RECOVER_DRIVE_EXTRA:-1}
export RECOVER_CLOCK=${RECOVER_CLOCK:-1}
export FINAL_RECOVERY=${FINAL_RECOVERY:-1}
export RECOVER_EXTENDED=${RECOVER_EXTENDED:-1}
export REFINE_CRITICAL=${REFINE_CRITICAL:-1}
postroute_period=${POSTROUTE_PERIOD:-3.8}
fah_threshold=${FAH_THRESHOLD:-3.2}
mkdir -p /app/out/build
build=$(mktemp -d /app/out/build/run.XXXXXX)
printf '%s=%s\n' SETUP_PERIOD "$SETUP_PERIOD" TIMING_DRIVEN "$TIMING_DRIVEN" \
    THREADS "$THREADS" CTS_CLUSTER_SIZE "$CTS_CLUSTER_SIZE" \
    CTS_CLUSTER_DIAMETER "$CTS_CLUSTER_DIAMETER" CTS_SETUP_PERIOD "$CTS_SETUP_PERIOD" \
    CTS_BUFFERS "$CTS_BUFFERS" CTS_ROOT "$CTS_ROOT" POSTROUTE_PERIOD "$postroute_period" \
    FAH_THRESHOLD "$fah_threshold" REFINE_TIMING "$REFINE_TIMING" \
    RECOVER_AREA "$RECOVER_AREA" RECOVER_EXTRA "$RECOVER_EXTRA" \
    RECOVER_DRIVE "$RECOVER_DRIVE" RECOVER_DRIVE_EXTRA "$RECOVER_DRIVE_EXTRA" \
    RECOVER_CLOCK "$RECOVER_CLOCK" FINAL_RECOVERY "$FINAL_RECOVERY" \
    RECOVER_EXTENDED "$RECOVER_EXTENDED" REFINE_CRITICAL "$REFINE_CRITICAL" > "$build/settings.txt"
sha256sum /app/src/*.v /app/flow/*.tcl /app/flow/*.sh /app/flow/*.py \
    /app/flow/*.v /app/flow/*.constr /app/tb/*.v /app/tb/*.py /app/tb/*.txt \
    /app/constraint.sdc > "$build/inputs.sha256"
cp -a /app/src "$build/rtl"
cp -a /app/flow "$build/flow"
cp /app/constraint.sdc "$build/target.sdc"
flowroot="$build/flow"
find "$flowroot" -maxdepth 1 -type f \( -name '*.tcl' -o -name '*.sh' -o -name '*.py' \) -exec sed -i \
    -e "s|/app/flow/|$flowroot/|g" -e "s|/app/src/|$build/rtl/|g" \
    -e "s|/app/constraint.sdc|$build/target.sdc|g" {} +
echo "Build inputs: $build"
run_eco() {
    local eco_input=$1 eco_result=$2
    local settings=(TIMING_ECO_PERIOD="$postroute_period" AUTO_HOLD=1)
    if [[ ${3:-} == fulladders ]]; then
        settings=(ECO_FIXES="$flowroot/remap_fulladders.tcl" FA_SLACK_MAX="$fah_threshold")
    elif [[ ${3:-} == refinement ]]; then
        settings=(ECO_FIXES="$flowroot/refine_timing.tcl")
    elif [[ ${3:-} == recovery ]]; then
        settings=(ECO_FIXES="$flowroot/recover_fulladders.tcl")
    elif [[ ${3:-} == extra_recovery ]]; then
        settings=(ECO_FIXES="$flowroot/recover_fulladders.tcl" RECOVER_FA_SLACK=3.30)
    elif [[ ${3:-} == recovery_fix || ${3:-} == extra_recovery_fix ]]; then
        settings=(ECO_FIXES="$flowroot/remap_fulladders.tcl" FA_SLACK_MAX=3.2)
    elif [[ ${3:-} == drive_recovery ]]; then
        settings=(ECO_FIXES="$flowroot/recover_drive.tcl" DRIVE_CANDIDATE_SLACK=3.50 DRIVE_ACCEPTED_SLACK=3.30)
    elif [[ ${3:-} == drive_second ]]; then
        settings=(ECO_FIXES="$flowroot/recover_drive.tcl" DRIVE_CANDIDATE_SLACK=3.25 DRIVE_ACCEPTED_SLACK=3.22)
    elif [[ ${3:-} == power_finish ]]; then
        settings=(ECO_FIXES="$flowroot/recover_clock_and_fanin.tcl")
    elif [[ ${3:-} == extended_recovery ]]; then
        settings=(ECO_FIXES="$flowroot/recover_extended.tcl")
    elif [[ ${3:-} == critical_cells ]]; then
        settings=(ECO_FIXES="$flowroot/refine_critical_cells.tcl")
    elif [[ ${3:-} == rules_only ]]; then
        settings=(AUTO_HOLD=1)
    fi
    mkdir -p "$eco_result"
    if env INPUT_DIR="$eco_input" RESULT_DIR="$eco_result" AUTO_DRIVERS=1 "${settings[@]}" \
        openroad -exit "$flowroot/eco.tcl" > "$eco_result/flow.log" 2>&1; then
        return
    fi
    if ! rg -q 'GRT-0232' "$eco_result/flow.log"; then
        return 1
    fi
    mv "$eco_result/flow.log" "$eco_result/initial_route_failure.log"
    env INPUT_DIR="$eco_input" RESULT_DIR="$eco_result" AUTO_DRIVERS=1 ECO_INIT_ROUTE=1 "${settings[@]}" \
        openroad -exit "$flowroot/eco.tcl" > "$eco_result/flow.log" 2>&1
}
iverilog -g2012 -s quantizer_tb -o "$build/quantizer.vvp" /app/tb/quantizer_tb.v "$build/rtl/jpeg_encoder.v"
vvp "$build/quantizer.vvp" > "$build/quantizer.log"
yosys -c "$flowroot/synth.tcl" > /app/out/synth.log 2>&1
cp /app/out/synth.log "$build/synth.log"
cp /app/out/1_synth.v "$build/1_synth.v"
place="$build/place"
mkdir -p "$place"
env -u PLACED_DB PLACE_ONLY=1 RESULT_DIR="$place" NETLIST="$build/1_synth.v" \
    openroad -exit "$flowroot/physical.tcl" > "$place/flow.log" 2>&1
stage="$build/route"
mkdir -p "$stage"
PLACE_ONLY=0 PLACED_DB="$place/3_place.odb" RESULT_DIR="$stage" \
    openroad -exit "$flowroot/physical.tcl" > "$stage/flow.log" 2>&1
next_stage="$build/timing"
run_eco "$stage" "$next_stage"
stage="$next_stage"
for phase in rules fulladders refinement recovery recovery_fix extra_recovery extra_recovery_fix drive_recovery drive_second power_finish final_timing final_clock extended_recovery critical_cells; do
    if [[ "$phase" == fulladders ]]; then
        if [[ "$fah_threshold" == 0 ]]; then continue; fi
        next_stage="$build/fulladders"
        run_eco "$stage" "$next_stage" fulladders
        stage="$next_stage"
    elif [[ "$phase" == refinement ]]; then
        if [[ "$REFINE_TIMING" == 0 ]]; then continue; fi
        next_stage="$build/refinement"
        run_eco "$stage" "$next_stage" refinement
        stage="$next_stage"
    elif [[ "$phase" == recovery || "$phase" == recovery_fix || "$phase" == extra_recovery || "$phase" == extra_recovery_fix ]]; then
        if [[ "$RECOVER_AREA" == 0 ]]; then continue; fi
        if [[ "$phase" == extra_recovery* && "$RECOVER_EXTRA" == 0 ]]; then continue; fi
        next_stage="$build/$phase"
        run_eco "$stage" "$next_stage" "$phase"
        stage="$next_stage"
    elif [[ "$phase" == drive_recovery || "$phase" == drive_second ]]; then
        if [[ "$RECOVER_DRIVE" == 0 ]]; then continue; fi
        if [[ "$phase" == drive_second && "$RECOVER_DRIVE_EXTRA" == 0 ]]; then continue; fi
        next_stage="$build/$phase"
        run_eco "$stage" "$next_stage" "$phase"
        stage="$next_stage"
    elif [[ "$phase" == power_finish ]]; then
        if [[ "$RECOVER_DRIVE" == 0 && "$RECOVER_CLOCK" == 0 ]]; then continue; fi
        next_stage="$build/$phase"
        run_eco "$stage" "$next_stage" "$phase"
        stage="$next_stage"
    elif [[ "$phase" == final_timing || "$phase" == final_clock ]]; then
        if [[ "$FINAL_RECOVERY" == 0 ]]; then continue; fi
        next_stage="$build/$phase"
        if [[ "$phase" == final_clock ]]; then
            run_eco "$stage" "$next_stage" power_finish
        else
            run_eco "$stage" "$next_stage"
        fi
        stage="$next_stage"
    elif [[ "$phase" == extended_recovery || "$phase" == critical_cells ]]; then
        if [[ "$phase" == extended_recovery && "$RECOVER_EXTENDED" == 0 ]]; then continue; fi
        if [[ "$phase" == critical_cells && "$REFINE_CRITICAL" == 0 ]]; then continue; fi
        next_stage="$build/$phase"
        run_eco "$stage" "$next_stage" "$phase"
        stage="$next_stage"
    fi
    passed=0
    for iteration in $(seq 1 12); do
        if ! rg -q VIOLATED "$stage/drv.rpt" "$stage/antenna.rpt"; then
            if RESULT_DIR="$stage" openroad -exit "$flowroot/verify_odb.tcl" > "$stage/verify_odb.log" 2>&1; then
                passed=1
                break
            fi
        fi
        next_stage="$build/${phase}_eco$iteration"
        if [[ "$phase" == drive_recovery ]]; then
            run_eco "$stage" "$next_stage" rules_only
        else
            run_eco "$stage" "$next_stage"
        fi
        stage="$next_stage"
    done
    if [[ "$passed" != 1 ]]; then
        echo "Final ODB checks did not pass in $stage" >&2
        exit 1
    fi
done
sha256sum -c "$build/inputs.sha256" > "$build/input_identity.log"
final="$build/final"
mkdir -p "$final"
cp "$stage"/6_final.{odb,def,v,cdl,spef} "$final/"
cp "$stage/6_final_pg.v" "$final/"
RESULT_DIR="$final" bash "$flowroot/signoff.sh" > "$final/signoff.log" 2>&1
vvp "$final/gates.vvp" +vectors=/app/tb/range_vectors.txt +quick_epochs +tight_epochs > "$final/gates_range.log"
vvp "$final/gates.vvp" +initial_idle=60 > "$final/gates_late_strobe.log"
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -s reset_sweep_tb \
    -o "$final/reset_sweep.vvp" "$final/6_final.v" "$IC_ATLAS_GLSIM_LIB" /app/tb/reset_sweep_tb.v
vvp "$final/reset_sweep.vvp" > "$final/reset_sweep.log"
RESULT_DIR="$final" bash "$flowroot/power.sh"
RESULT_DIR="$final" openroad -exit -python "$flowroot/metrics.py" > "$final/metrics.log" 2>&1
sha256sum -c "$build/inputs.sha256" > "$build/input_identity.log"
find "$final" -maxdepth 1 -type f -exec cp -p {} /app/out/ \;
cp "$build/inputs.sha256" /app/out/inputs.sha256
cp "$build/settings.txt" /app/out/settings.txt
sha256sum /app/src/*.v /app/flow/*.tcl /app/flow/*.sh /app/flow/*.py \
    /app/flow/*.v /app/flow/*.constr /app/constraint.sdc \
    /app/out/6_final.odb /app/out/6_final.def /app/out/6_final.v /app/out/6_final.gds \
    /app/out/6_final.cdl /app/out/6_final.spef > /app/out/artifact.sha256
echo "PASS fresh build and final signoff: $build"
