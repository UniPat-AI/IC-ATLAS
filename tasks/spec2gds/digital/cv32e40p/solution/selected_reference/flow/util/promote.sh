#!/bin/bash
# promote.sh <rundir> <srcdir> <period> : make a finished run the deliverable
# (RTL -> /app/src, run outputs -> /app/out, period default in constraint.sdc)
run=$1; src=$2; per=$3
[ -f $run/6_final.odb ] || { echo "no $run/6_final.odb"; exit 1; }
rm -f /app/src/*.v && cp $src/*.v /app/src/
rm -rf /app/out && mkdir -p /app/out
for f in 1_synth.v synth.log 3_place.odb 5_grt.odb 6_final.odb 6_final.def 6_final.v 6_final_pg.v \
         flow.log antenna.rpt 5_route_drc.rpt; do
  [ -f $run/$f ] && cp $run/$f /app/out/
done
sed -i -E "s/set clk_period [0-9.]+ *\}/set clk_period $per }/" /app/constraint.sdc
grep -n "clk_period" /app/constraint.sdc | head -2
ls /app/out /app/src
