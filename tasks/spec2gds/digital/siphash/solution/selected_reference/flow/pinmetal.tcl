# Draw each signal I/O pin rectangle as real (special-wire) metal on its net, so
# the GDS pin label always sits on drawn metal regardless of where the router's
# access point ends inside the pin.
proc add_pin_metal {} {
  set block [ord::get_db_block]
  foreach bterm [$block getBTerms] {
    set net [$bterm getNet]
    if {[$net getSigType] eq "POWER" || [$net getSigType] eq "GROUND"} continue
    $net setSpecial
    set sw [odb::dbSWire_create $net ROUTED]
    foreach bpin [$bterm getBPins] {
      foreach box [$bpin getBoxes] {
        odb::dbSBox_create $sw [$box getTechLayer] [$box xMin] [$box yMin] [$box xMax] [$box yMax] STRIPE
      }
    }
  }
}
