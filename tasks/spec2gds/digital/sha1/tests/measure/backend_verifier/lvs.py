"""Run the supported PDK device LVS deck with explicit, verified results.

This module never changes the input GDS/CDL or the PDK deck. It retains the
stock MOS/well extraction and tolerances, adding explicit substrate contacts,
CDL ideal-short semantics, complete port binding, and verified native results.
"""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


FOLDED_NORMALIZATION = '\nedb_folded_cell = netlist.circuit_by_name("sky130_fd_sc_hd__a21oi_2")\nif edb_folded_cell\n  edb_pins_before = edb_folded_cell.each_pin.map { |pin| [pin.id, pin.name, edb_folded_cell.net_for_pin(pin.id).name] }\n  edb_width_ledger = lambda do\n    totals = Hash.new(0)\n    edb_folded_cell.each_device do |device|\n      key = [device.device_class.name, device.parameter("L"),\n             device.net_for_terminal("G").name, device.net_for_terminal("B").name]\n      totals[key] += device.parameter("W")\n    end\n    totals\n  end\n  edb_widths_before = edb_width_ledger.call\n  edb_devices_before = edb_folded_cell.each_device.to_a.size\n  edb_nets_before = edb_folded_cell.each_net.to_a.size\n  edb_exact_symmetry = RBA::NetlistComparer.new\n  edb_exact_symmetry.join_symmetric_nets(edb_folded_cell)\n  edb_folded_cell.combine_devices\n  edb_pins_after = edb_folded_cell.each_pin.map { |pin| [pin.id, pin.name, edb_folded_cell.net_for_pin(pin.id).name] }\n  raise "IC-Atlas: split-gate normalization changed cell pins" unless edb_pins_after == edb_pins_before\n  raise "IC-Atlas: split-gate normalization changed model/gate/body/L/total-W" unless edb_width_ledger.call == edb_widths_before\n  puts "IC_ATLAS_EXACT_SYMMETRY=" + JSON.generate({\n    "cell" => edb_folded_cell.name, "devices_before" => edb_devices_before,\n    "devices_after" => edb_folded_cell.each_device.to_a.size,\n    "nets_before" => edb_nets_before, "nets_after" => edb_folded_cell.each_net.to_a.size,\n    "pins_unchanged" => true, "model_gate_body_length_total_width_unchanged" => true,\n    "normalizer" => "RBA::NetlistComparer.new.join_symmetric_nets + Circuit.combine_devices"})\nend\n'

SUPPORTED_DECK_SHA256 = "1afade11dd24ea4e64d1ffba54fc17a8f110286712ab942928d2f5e021bb3caf"
MARKER = "IC_ATLAS_DEVICE_LVS="
ORIGINAL_TAIL = '''if ! compare 
  #raise "ERROR : Netlists don't match"
  puts "ERROR : Netlists don't match"
else
  puts "INFO : Congratulations! Netlists match."
end'''
RESULT_TAIL = '''
edb_compared = compare
edb_data = lvs_data
edb_data.write($report_file)
netlist.write($target_netlist, RBA::NetlistSpiceWriter.new)
puts "IC_ATLAS_DEVICE_LVS=" + (edb_compared ? "true" : "false")
raise "IC-Atlas: device LVS mismatch" unless edb_compared
'''
REFERENCE_GUARD = '''
raise "IC-Atlas: expected_top is required" if !$expected_top || $expected_top.empty?
edb_reference_top = schematic.circuit_by_name($expected_top)
raise "IC-Atlas: reference top missing" unless edb_reference_top
raise "IC-Atlas: reference top has no pins" unless edb_reference_top.pin_count > 0
raise "IC-Atlas: reference top is empty" if edb_reference_top.each_device.to_a.empty? && edb_reference_top.each_subcircuit.to_a.empty?
'''
SPICE_READER = r'''
# The PDK CDL uses a named ideal short, not a resistor with an omitted value.
class ICAtlasSpiceReader < RBA::NetlistSpiceReaderDelegate
  def pending_shorts
    @pending_shorts ||= []
  end

  def ideal_short_circuits
    @ideal_short_circuits ||= {}
  end

  def parse_element(line, element)
    words = line.split
    if element == "R" && words.size == 3 && words[2].downcase == "short"
      parsed = super(words[0..1].join(" ") + " 0", element)
      parsed.model_name = "__IC_ATLAS_IDEAL_SHORT__"
      return parsed
    end
    parsed = super(line, element)
    raise "IC-Atlas: reserved short model" if parsed.model_name == "__IC_ATLAS_IDEAL_SHORT__"
    parsed
  end

  def element(circuit, element, name, model, value, nets, parameters)
    if element == "R" && model == "__IC_ATLAS_IDEAL_SHORT__"
      raise "IC-Atlas: invalid ideal short" unless nets.size == 2 && value == 0
      pending_shorts << [circuit, nets[0], nets[1]]
      ideal_short_circuits[circuit.name] = true
      return true
    end
    super(circuit, element, name, model, value, nets, parameters)
  end
end
edb_spice_delegate = ICAtlasSpiceReader.new
edb_spice_reader = RBA::NetlistSpiceReader.new(edb_spice_delegate)
'''
SHORT_PROPAGATION = r'''
require "json"
require "digest"
edb_port_contract = $trusted_port_contract ? JSON.parse(File.read($trusted_port_contract)) : nil
edb_original_port_names = edb_reference_top.each_pin.map(&:name)
if edb_port_contract
  edb_reference_identity = JSON.parse(File.read($trusted_reference_identity))
  raise "IC-Atlas: reference identity inputs changed" unless
    edb_reference_identity["reference_sha256"] == Digest::SHA256.file($cdl_file).hexdigest &&
    edb_reference_identity["contract_sha256"] == Digest::SHA256.file($trusted_port_contract).hexdigest &&
    edb_reference_identity["name_probe_sha256"] == Digest::SHA256.file($instance_name_probe).hexdigest
  edb_reference_transport = ICAtlasTopPorts.prepare_reference!(
    edb_reference_top, edb_port_contract, edb_reference_identity, $instance_name_probe)
  edb_original_port_names = edb_port_contract["ports"].map { |port| port["name"].upcase }
end
# Join only after SPICE resolves every X-instance pin, so aliases propagate to
# the actual parent nets rather than changing the child's positional pin list.
edb_spice_delegate.pending_shorts.each do |circuit, first, second|
  raise "IC-Atlas: overlapping propagated shorts need explicit resolution" if first.destroyed? || second.destroyed?
  circuit.join_nets(first, second) unless first == second
end
# Propagate short-only cell pin aliases before the original extraction alignment.
# This retains their electrical connections when the layout simplifies them.
edb_spice_delegate.ideal_short_circuits.keys.each do |name|
  circuit = schematic.circuit_by_name(name)
  if circuit && name.downcase != $expected_top.downcase && circuit.each_device.to_a.empty? && circuit.each_subcircuit.to_a.empty?
    schematic.flatten_circuit(circuit)
  end
end
# The supported PDK includes deliberately empty diode/tap/fill abstractions.
# Flatten only empty leaf circuits; their pin connections remain in the parent.
schematic.each_circuit.to_a.each do |circuit|
  if circuit.name.downcase != $expected_top.downcase && circuit.each_device.to_a.empty? && circuit.each_subcircuit.to_a.empty?
    schematic.flatten_circuit(circuit)
  end
end
if edb_port_contract
  ICAtlasTopPorts.restore_reference_names!(edb_reference_top, edb_original_port_names)
end
'''
PTAP_GLOBAL = 'connect_global(PTAP, "VNB")\n'
DNWELL_GUARD = 'raise "IC-Atlas: isolated deep-well substrate is unsupported" unless DNWELL.is_empty?\n'

TOP_PORTS = r'''# Embed this module in the generated LVS deck. It adds pin metadata only.
module ICAtlasTopPorts
  class Error < StandardError
    attr_reader :audit

    def initialize(message, audit)
      @audit = audit
      super(message)
    end
  end

  def self.reject!(message, audit)
    raise Error.new("IC-Atlas top ports: " + message, audit)
  end

  def self.name_key(name, audit)
    reject!("empty or non-ASCII port name", audit) unless name.is_a?(String) &&
      !name.empty? && name.ascii_only? && !name.match?(/\s/) && name.bytesize <= 1024
    name.upcase
  end

  def self.reference_instance_names!(reference, contract, identity, probe_path, audit)
    probe = RBA::Netlist.new
    probe.read(probe_path, RBA::NetlistSpiceReader.new)
    top = probe.circuit_by_name("IC_ATLAS_INSTANCE_NAMES")
    instances = contract.fetch("instances")
    decoded = {}
    native_names = {}
    seen_indexes = {}
    raise "IC-Atlas: missing instance-name probe top" unless top
    top.each_subcircuit do |instance|
      net_name = instance.net_for_pin(0)&.name
      reject!("invalid native instance-name transport token", audit) unless
        instance.circuit_ref.name == "IC_ATLAS_NAME_CELL" && net_name&.match?(/\AP[0-9]+\z/)
      index = Integer(net_name[1..])
      reject!("duplicate or unknown instance-name transport index", audit) if
        seen_indexes.key?(index) || index >= instances.size
      seen_indexes[index] = true
      raw = instances[index]["name"].upcase
      canonical = name_key(instance.name, audit)
      reject!("case or escape collision in native instance names", audit) if native_names.key?(canonical)
      native_names[canonical] = true
      decoded[raw] = canonical
    end
    reject!("incomplete native instance-name transport", audit) unless
      seen_indexes.size == instances.size && decoded.size == instances.size
    omitted = identity.fetch("omitted_fillers").to_h { |row| [row["name"].upcase, row] }
    expected = instances.reject { |row| omitted.key?(row["name"].upcase) }.map do |row|
      [decoded.fetch(row["name"].upcase), row["master"].upcase]
    end.sort
    actual = reference.each_subcircuit.map { |row| [row.name.upcase, row.circuit_ref.name.upcase] }.sort
    reject!("complete CDL and ODB instance membership differs", audit) unless actual == expected
    audit["instance_names"] = instances.map do |row|
      {"odb_name" => row["name"], "native_name" => decoded.fetch(row["name"].upcase),
       "master" => row["master"], "omitted_empty_filler" => omitted.key?(row["name"].upcase)}
    end
    audit["omitted_fillers"] = omitted.values
    [decoded, omitted]
  end

  def self.prepare_reference!(reference, contract, identity, probe_path)
    audit = {"contract" => contract}
    decoded, omitted = reference_instance_names!(reference, contract, identity, probe_path, audit)
    # Use the native SPICE parser to transport escaped port identifiers too.
    probe = RBA::Netlist.new
    probe.read(probe_path, RBA::NetlistSpiceReader.new)
    port_probe = probe.circuit_by_name("IC_ATLAS_PORT_NAMES")
    raw_ports = contract["ports"].map { |port| port["name"].upcase }
    probe_pins = port_probe ? port_probe.each_pin.to_a : []
    reject!("incomplete native port-name transport", audit) unless
      probe_pins.size == raw_ports.size && probe_pins.each_with_index.all? { |pin, index| pin.id == index }
    native_ports = probe_pins.map { |pin| name_key(pin.name, audit) }
    reject!("case or escape collision in native port names", audit) unless native_ports.uniq.size == raw_ports.size
    reference_pins = reference.each_pin.to_a
    by_native = reference_pins.to_h { |pin| [name_key(pin.name, audit), pin] }
    reject!("CDL and decoded ODB port membership differ", audit) unless
      by_native.size == reference_pins.size && by_native.keys.sort == native_ports.sort
    native_ports.each_with_index { |name, index| reference.rename_pin(by_native.fetch(name).id, raw_ports[index]) }
    @port_name_transport = native_ports.zip(raw_ports).to_h
    audit["port_names"] = native_ports.each_with_index.map do |name, index|
      {"odb_name" => contract["ports"][index]["name"], "native_name" => name}
    end
    pins = reference.each_pin.to_a
    by_name = pins.to_h { |pin| [name_key(pin.name, audit), pin] }
    expected = contract["ports"].map { |port| name_key(port["name"], audit) }
    reject!("CDL and trusted ODB port membership differ", audit) unless
      by_name.size == pins.size && by_name.keys.sort == expected.sort
    owners = {}
    contract["nets"].each do |group|
      nets = group["ports"].map { |name| reference.net_for_pin(by_name[name_key(name, audit)].id) }.uniq
      reject!("reference pin lacks a net", audit) if nets.any?(&:nil?)
      nets.each do |net|
        reject!("one CDL net belongs to different ODB nets", audit) if owners.key?(net.name) && owners[net.name] != group["name"]
        owners[net.name] = group["name"]
      end
      reject!("top-level CDL devices require explicit terminal support", audit) unless nets.all? { |net| net.each_terminal.to_a.empty? }
      actual = nets.flat_map do |net|
        net.each_subcircuit_pin.map do |ref|
          instance = ref.subcircuit
          master = instance.circuit_ref
          pin = master.each_pin.find { |item| item.id == ref.pin_id }
          [instance.name.upcase, master.name.upcase, pin.name.upcase]
        end
      end.sort
      expected_terms = group["terminals"].reject { |term| omitted.key?(term["instance"].upcase) }.map do |term|
        [decoded.fetch(term["instance"].upcase), term["master"].upcase, term["terminal"].upcase]
      end.sort
      reject!("CDL and ODB top-net cell terminals differ: #{group['name']}", audit) unless actual == expected_terms
    end
    # Restore only aliases independently declared by the same ODB network.
    contract["nets"].each do |group|
      current = group["ports"].map { |name| reference.net_for_pin(by_name[name_key(name, audit)].id) }.uniq
      while current.size > 1
        reference.join_nets(current[0], current[1])
        current = reference.each_pin.select do |pin|
          (pin.name.split(",") & group["ports"].map(&:upcase)).any?
        end.map { |pin| reference.net_for_pin(pin.id) }.uniq
      end
    end
    audit.delete("contract")
    audit["complete_instance_membership_exact"] = true
    audit
  end

  def self.restore_reference_names!(reference, names)
    audit = {}
    expected = names.map { |name| name_key(name, audit) }
    reject!("ambiguous comma in original port name", audit) if names.any? { |name| name.include?(",") }
    plan = reference.each_pin.map do |pin|
      pieces = pin.name.split(",").map { |name| name_key(name, audit) }
      [pin, reference.net_for_pin(pin.id), pieces]
    end
    actual = plan.flat_map { |_, _, pieces| pieces }
    reject!("native alias merge lost or duplicated original pin identities", audit) unless actual.sort == expected.sort
    canonical = names.to_h { |name| [name_key(name, audit), name] }
    plan.each do |pin, net, pieces|
      next if pieces.size == 1
      reference.disconnect_pin(pin.id)
      reference.remove_pin(pin.id)
      pieces.each do |key|
        fresh = reference.create_pin(canonical[key])
        reference.connect_pin(fresh.id, net)
      end
    end
  end

  def self.check_globals!(top, extras, ground_clusters, audit)
    audit["preserved_globals"] = extras.map do |pin|
      net = top.net_for_pin(pin.id)
      {"name" => pin.name, "cluster_id" => net&.cluster_id,
       "trusted_ground_clusters" => ground_clusters,
       "verified_ground_alias" => pin.name == "VNB" && net && ground_clusters.include?(net.cluster_id)}
    end
    reject!("extra global pin is not a verified existing ground alias", audit) unless
      audit["preserved_globals"].all? { |row| row["verified_ground_alias"] }
  end

  def self.normalize_aliases!(top, extras, audit)
    audit["normalized_global_aliases"] = extras.map do |pin|
      row = {"original_pin_name" => pin.name, "original_pin_id" => pin.id,
             "preserved_cluster_id" => top.net_for_pin(pin.id).cluster_id,
             "action" => "remove_verified_redundant_pin_metadata"}
      top.disconnect_pin(pin.id)
      top.remove_pin(pin.id)
      row
    end
  end

  def self.finish!(top, reference, audit)
    actual = top.each_pin.to_a
    expected = reference.each_pin.to_a
    actual_by_name = actual.to_h { |pin| [name_key(pin.name, audit), pin] }
    expected_by_name = expected.to_h { |pin| [name_key(pin.name, audit), pin] }
    reject!("final native top pin membership differs from reference", audit) unless
      actual.size == expected.size && actual_by_name.keys.sort == expected_by_name.keys.sort
    audit["ports"].each do |row|
      key = name_key(row["reference_name"], audit)
      pin = actual_by_name[key]
      reference_pin = expected_by_name[key]
      reject!("final pin no longer targets the validated cluster", audit) unless
        top.net_for_pin(pin.id)&.cluster_id == row["cluster_id"]
      row["layout_pin_id"] = pin.id
      row["reference_pin_id"] = reference_pin.id
      row["reference_net_name"] = reference.net_for_pin(reference_pin.id)&.name
    end
    audit["native_top_pin_count"] = top.pin_count
    audit["native_top_pins"] = actual.map do |pin|
      {"name" => pin.name, "id" => pin.id, "cluster_id" => top.net_for_pin(pin.id)&.cluster_id}
    end
    audit["final_external_pin_membership_exact"] = true
    audit
  end

  def self.marker_contacts!(markers, nets, native_layers, data, audit)
    index_layout = RBA::Layout.new
    index_cell = index_layout.create_cell("IC_ATLAS_PIN_INDEX")
    indexes = {}
    marker_regions = markers.map { |marker| RBA::Region.new(marker["polygon"]) }
    contacts = markers.map { [] }
    markers.each_with_index do |marker, index|
      layer = marker["layer"]
      indexes[layer] ||= index_cell.shapes(index_layout.layer(layer, 0))
      entry = indexes[layer].insert(marker["polygon"].bbox)
      entry.set_property(1, index)
    end
    work = {"method" => "native_marker_bbox_index", "markers" => markers.size,
            "nets" => nets.size, "all_pairs" => markers.size * nets.size,
            "region_reads" => 0, "candidate_pairs" => 0}
    audit["marker_search"] = work
    # A positive-area intersection requires overlapping bounding boxes. The
    # index only filters candidates; the original region predicate is final.
    indexes.each do |layer, index|
      nets.each do |net|
        region = data.shapes_of_net(net, native_layers[layer], true)
        work["region_reads"] += 1
        next if region.is_empty?
        index.each_overlapping(region.bbox) do |entry|
          work["candidate_pairs"] += 1
          reject!("bounded pin intersection audit exceeded", audit) if work["candidate_pairs"] > 4_000_000
          marker_index = entry.property(1)
          intersection = marker_regions[marker_index] & region
          contacts[marker_index] << net unless intersection.is_empty? || intersection.area == 0
        end
      end
    end
    contacts
  end

  # A logical pin may consist of several overlapping BPin shapes. Only a
  # trusted, electrically unique port can resolve multiple text hits. Never
  # merge nets or synthesize geometry. Preserve the existing single-hit path.
  def self.resolve_marker!(matches, label, point, markers, contract_ports, audit)
    reject!("label has no pin marker", audit) if matches.empty?
    return matches.first if matches.size == 1
    key = label["key"]
    proof = contract_ports[key]
    reject!("overlapping markers require a trusted port", audit) unless proof
    layer = label["layer"]
    ids = matches.map { |m| m["net"]&.cluster_id }
    reject!("overlapping markers have no unique physical cluster", audit) unless
      ids.all? { |id| id && id > 0 } && ids.uniq.size == 1
    cluster = ids.first
    layers = proof["shapes"].group_by { |s| s["layer"] }
    reject!("label lies outside trusted pin geometry", audit) unless
      layers.fetch(layer, []).any? { |s| RBA::Box.new(*s["box"]).contains?(point) }

    # Verify the entire port, including shapes with no label of their own.
    layers.each do |level, shapes|
      allowed = RBA::Region.new
      shapes.each { |s| allowed.insert(RBA::Box.new(*s["box"])) }
      foreign = RBA::Region.new
      contract_ports.each do |other_key, other|
        next if key == other_key
        other["shapes"].each do |s|
          next unless s["layer"] == level
          box = RBA::Box.new(*s["box"])
          reject!("label also belongs to another port", audit) if level == layer && box.contains?(point)
          foreign.insert(box)
        end
      end
      reject!("trusted pin overlaps another port", audit) unless (allowed & foreign).is_empty?
      covered = RBA::Region.new
      markers.each do |marker|
        next unless marker["layer"] == level
        polygon = RBA::Region.new(marker["polygon"])
        next if (polygon & allowed).is_empty?
        reject!("marker extends outside trusted port", audit) unless (polygon - allowed).is_empty?
        reject!("port markers are not electrically unique", audit) unless
          marker["net"] && marker["net"].cluster_id == cluster
        covered.insert(marker["polygon"])
      end
      reject!("incomplete marker coverage for port", audit) unless (allowed - covered).is_empty?
      if level == layer
        matches.each do |hit|
          reject!("label hits a foreign marker", audit) unless
            (RBA::Region.new(hit["polygon"]) - allowed).is_empty?
        end
      end
    end
    (audit["resolved_marker_overlaps"] ||= []) << {
      "port" => proof["name"], "layer" => layer, "point" => label["point"],
      "marker_count" => matches.size, "cluster_id" => cluster
    }
    matches.first
  end

  def self.bind!(layout, top_name, data, reference, ground_names, contract = nil)
    audit = {"schema_version" => 1, "top" => top_name, "metadata_applied" => false}
    gds_top = layout.cell(top_name)
    top = data.netlist.circuit_by_name(top_name)
    reject!("missing layout or extracted top", audit) unless gds_top && top
    transport = @port_name_transport || {}
    top.each_pin.to_a.each do |pin|
      names = pin.name.split(",").map { |name| transport.fetch(name_key(name, audit), name) }
      top.rename_pin(pin.id, names.join(","))
    end
    audit["gds_dbu_micron"] = layout.dbu
    audit["native_dbu_micron"] = data.internal_layout.dbu
    unit_scale = [layout.dbu.abs, data.internal_layout.dbu.abs].max
    reject!("GDS and extraction database units differ", audit) unless unit_scale > 0 &&
      (layout.dbu - data.internal_layout.dbu).abs <= 8 * Float::EPSILON * unit_scale
    reject!("invalid trusted ground names", audit) unless ground_names.is_a?(Array) &&
      !ground_names.empty? && ground_names.all? { |name| name.is_a?(String) }
    ground_keys = ground_names.map { |name| name_key(name, audit) }
    reject!("duplicate trusted ground names", audit) unless ground_keys.uniq == ground_keys

    refs = reference.each_pin.to_a
    reference_keys = refs.map { |pin| name_key(pin.name, audit) }
    reject!("empty or duplicate reference ports", audit) if refs.empty? ||
      reference_keys.uniq.size != refs.size
    reject!("trusted ground is absent from reference ports", audit) unless
      (ground_keys - reference_keys).empty?
    reference_names = refs.to_h { |pin| [name_key(pin.name, audit), pin.name] }
    audit["reference_ports"] = reference_keys.sort
    contract_ports = contract ? contract["ports"].to_h { |row| [name_key(row["name"], audit), row] } : {}
    if contract
      reject!("trusted ODB port units differ from GDS", audit) unless
        (layout.dbu * contract["dbu_per_micron"] - 1.0).abs < 1e-9
      reject!("trusted ODB port membership differs from reference", audit) unless contract_ports.keys.sort == reference_keys.sort
      audit["port_map_sha256"] = contract["port_map_sha256"]
      audit["odb_sha256"] = contract["odb_sha256"]
    end

    existing = top.each_pin.to_a
    existing_keys = existing.map { |pin| name_key(pin.name, audit) }
    reject!("duplicate extracted top pins", audit) unless existing_keys.uniq.size == existing.size
    old_pins = existing.to_h { |pin| [name_key(pin.name, audit), pin] }
    if !contract && (reference_keys - existing_keys).empty?
      rows = refs.map do |pin|
        extracted_pin = old_pins[name_key(pin.name, audit)]
        net = top.net_for_pin(extracted_pin.id)
        reject!("existing reference pin has no physical extracted cluster", audit) unless
          net && net.cluster_id > 0
        {"name" => extracted_pin.name, "reference_name" => pin.name,
         "cluster_id" => net.cluster_id, "net_name" => net.name}
      end
      ground_clusters = rows.select { |row| ground_keys.include?(name_key(row["name"], audit)) }
                            .map { |row| row["cluster_id"] }
      extras = existing.reject { |pin| reference_keys.include?(name_key(pin.name, audit)) }
      check_globals!(top, extras, ground_clusters, audit)
      audit["binding_method"] = "complete_existing_native_pins"
      audit["ports"] = rows
      audit["added_pins"] = []
      audit["external_port_count"] = reference_keys.size
      normalize_aliases!(top, extras, audit)
      audit["metadata_applied"] = !extras.empty?
      return finish!(top, reference, audit)
    end

    labels = []
    markers = []
    (68..72).each do |layer|
      text_index = layout.find_layer(layer, 5)
      if text_index
        gds_top.shapes(text_index).each do |shape|
          next unless shape.is_text?
          text = shape.text
          key = name_key(text.string, audit)
          labels << {"name" => text.string, "key" => transport.fetch(key, key),
                     "layer" => layer, "point" => [text.x, text.y]}
        end
      end
      pin_index = layout.find_layer(layer, 16)
      if pin_index
        RBA::Region.new(gds_top.shapes(pin_index)).each do |polygon|
          markers << {"layer" => layer, "polygon" => polygon,
                      "bbox" => polygon.bbox.to_s}
        end
      end
    end
    label_keys = labels.map { |label| label["key"] }
    label_groups = labels.group_by { |label| label["key"] }
    reject!("duplicate or case-colliding top labels", audit) unless
      label_groups.values.all? { |group| group.map { |label| label["name"] }.uniq.size == 1 }
    audit["missing_labels"] = (reference_keys - label_keys).sort
    audit["extra_labels"] = (label_keys - reference_keys).sort
    reject!("external label membership differs from reference", audit) unless
      audit["missing_labels"].empty? && audit["extra_labels"].empty?

    nets = top.each_net.to_a
    reject!("duplicate extracted cluster IDs", audit) unless
      nets.map(&:cluster_id).uniq.size == nets.size
    reject!("bounded pin audit exceeded", audit) if markers.empty? || markers.size > 100_000 ||
      nets.size > 100_000
    native_layers = {}
    markers.map { |marker| marker["layer"] }.uniq.each do |layer|
      matches = data.layer_indexes.select do |index|
        info = data.layer_info(index)
        info.layer == layer && info.datatype == 20
      end
      reject!("missing or ambiguous native drawing layer", audit) unless matches.size == 1
      native_layers[layer] = data.layer_by_index(matches.first)
    end
    marker_contacts = marker_contacts!(markers, nets, native_layers, data, audit)
    marker_rows = []
    markers.each_with_index do |marker, index|
      contacts = marker_contacts[index]
      row = {"layer" => marker["layer"], "bbox" => marker["bbox"],
             "clusters" => contacts.map(&:cluster_id)}
      marker_rows << row
      audit["markers"] = marker_rows
      reject!("pin marker touches #{contacts.size} extracted clusters", audit) unless contacts.size == 1 || (contract && contacts.empty?)
      marker["net"] = contacts.first
    end

    plan = []
    labels.each do |label|
      point = RBA::Point.new(*label["point"])
      matches = markers.select do |marker|
        marker["layer"] == label["layer"] && marker["polygon"].inside?(point)
      end
      marker = resolve_marker!(matches, label, point, markers, contract_ports, audit)
      if contract
        proof = contract_ports[label["key"]]
        candidates = proof["shapes"].select do |shape|
          shape["layer"] == label["layer"] && RBA::Box.new(*shape["box"]).contains?(point)
        end
        reject!("label is outside its trusted ODB pin geometry", audit) if candidates.empty?
        allowed = RBA::Region.new
        proof["shapes"].select { |shape| shape["layer"] == label["layer"] }.each do |shape|
          allowed.insert(RBA::Box.new(*shape["box"]))
        end
        reject!("GDS marker differs from trusted ODB pin geometry", audit) unless
          (RBA::Region.new(marker["polygon"]) - allowed).is_empty?
        actual_markers = RBA::Region.new
        markers.select { |item| item["layer"] == label["layer"] }.each do |item|
          actual_markers.insert(item["polygon"])
        end
        reject!("trusted ODB pin geometry is missing GDS marker coverage", audit) unless
          (allowed - actual_markers).is_empty?
        if marker["net"].nil?
          pin = reference.pin_by_id(refs.find { |item| name_key(item.name, audit) == label["key"] }.id)
          refnet = reference.net_for_pin(pin.id)
          reject!("active or non-input port has no physical cluster", audit) unless
            proof["unused_input"] && refnet && refnet.each_terminal.to_a.empty? && refnet.each_subcircuit_pin.to_a.empty?
          label["unused_input"] = true
        end
      end
      reject!("pin marker has no extracted cluster", audit) if marker["net"].nil? && !label["unused_input"]
      plan << [label, marker["net"]]
    end
    audit["distributed_port_labels"] = []
    plan = plan.group_by { |label, _| label["key"] }.map do |key, rows|
      if rows.size > 1
        reject!("repeated top labels require a trusted ODB port contract", audit) unless contract
        locations = rows.map { |label, _| [label["layer"], label["point"]] }
        reject!("repeated same-name labels share a location", audit) unless locations.uniq.size == rows.size
        clusters = rows.map { |_, net| net&.cluster_id }
        reject!("same-name top labels do not share one physical cluster", audit) unless
          clusters.all? { |cluster| cluster && cluster > 0 } && clusters.uniq.size == 1
        proof = contract_ports.fetch(key)
        marker_proofs = []
        proof["shapes"].group_by { |shape| shape["layer"] }.each do |layer, shapes|
          allowed = RBA::Region.new
          shapes.each { |shape| allowed.insert(RBA::Box.new(*shape["box"])) }
          covered = RBA::Region.new
          markers.select { |marker| marker["layer"] == layer }.each do |marker|
            region = RBA::Region.new(marker["polygon"])
            intersection = region & allowed
            next if intersection.is_empty? || intersection.area == 0
            reject!("distributed port marker differs from trusted ODB geometry", audit) unless
              (region - allowed).is_empty?
            reject!("distributed port marker is on a different physical cluster", audit) unless
              marker["net"] && marker["net"].cluster_id == clusters.first
            covered.insert(marker["polygon"])
            marker_proofs << {"layer" => layer, "bbox" => marker["bbox"],
                              "cluster_id" => marker["net"].cluster_id}
          end
          reject!("distributed port is missing trusted ODB marker coverage", audit) unless
            (allowed - covered).is_empty?
        end
        audit["distributed_port_labels"] << {"name" => rows.first[0]["name"],
          "trusted_net" => proof["net"], "cluster_id" => clusters.first,
          "labels" => rows.map { |label, _| label }, "markers" => marker_proofs,
          "all_trusted_shapes_bound_to_same_cluster" => true}
      end
      rows.first
    end
    physical_nets = top.each_net.map { |net| [net.cluster_id, net.name] }
    isolated = {}
    plan.map! do |label, net|
      if net.nil?
        name = "__IC_ATLAS_UNUSED_INPUT__" + label["key"]
        reject!("reserved unused-input net name collision", audit) if
          physical_nets.any? { |_, old_name| old_name == name } || isolated.key?(name)
        net = top.create_net(name)
        isolated[name] = label["key"]
      end
      [label, net]
    end
    audit["ports"] = plan.map do |label, net|
      {"name" => label["name"], "reference_name" => reference_names[label["key"]],
       "cluster_id" => net.cluster_id, "net_name" => net.name,
       "unused_input" => label["unused_input"] == true,
       "layer" => label["layer"], "point" => label["point"]}
    end
    labeled_clusters = plan.map { |_, net| net.cluster_id }
    reject!("unlabeled marker is outside all external port nets", audit) unless
      markers.all? { |marker| marker["net"] ? labeled_clusters.include?(marker["net"].cluster_id) :
        labels.any? { |label| label["unused_input"] && marker["layer"] == label["layer"] && marker["polygon"].inside?(RBA::Point.new(*label["point"])) } }

    if contract
      planned = plan.to_h { |label, net| [label["key"], net.cluster_id] }
      ground_clusters = ground_keys.map { |key| planned[key] }
      combined = existing.select { |pin| pin.name.include?(",") }
      audit["normalized_external_aliases"] = combined.map do |pin|
        keys = pin.name.split(",").map { |name| name_key(name, audit) }
        cluster = top.net_for_pin(pin.id)&.cluster_id
        reject!("native combined pin is not proven by every original physical port", audit) unless
          keys.uniq.size == keys.size && keys.all? do |key|
            planned.key?(key) ? planned[key] == cluster : key == "VNB" && ground_clusters.include?(cluster)
          end
        {"name" => pin.name, "members" => keys, "cluster_id" => cluster,
         "action" => "replace_verified_combined_pin_metadata"}
      end
      combined.each do |pin|
        top.disconnect_pin(pin.id)
        top.remove_pin(pin.id)
      end
      existing -= combined
      old_pins = existing.to_h { |pin| [name_key(pin.name, audit), pin] }
    end

    plan.each do |label, net|
      pin = old_pins[label["key"]]
      if pin && top.net_for_pin(pin.id)&.cluster_id != net.cluster_id
        reject!("existing top pin points to the wrong extracted cluster", audit)
      end
    end

    ground_clusters = plan.select { |label, _| ground_keys.include?(label["key"]) }
                          .map { |_, net| net.cluster_id }
    extras = existing.reject { |pin| reference_keys.include?(name_key(pin.name, audit)) }
    check_globals!(top, extras, ground_clusters, audit)

    topology_before = [physical_nets,
                       top.each_device.to_a.size, top.each_subcircuit.to_a.size]
    added = []
    plan.each do |label, net|
      next if old_pins.key?(label["key"])
      pin = top.create_pin(reference_names[label["key"]])
      top.connect_pin(pin.id, net)
      added << pin.name
    end
    normalize_aliases!(top, extras, audit)
    isolated_actual = top.each_net.select { |net| isolated.key?(net.name) }
    reject!("isolated unused-input net membership changed", audit) unless
      isolated_actual.map(&:name).sort == isolated.keys.sort
    isolated_actual.each do |net|
      pins = top.each_pin.select { |pin| top.net_for_pin(pin.id)&.name == net.name }
      reject!("unused-input metadata acquired electrical connections", audit) unless
        net.cluster_id == 0 && net.each_terminal.to_a.empty? && net.each_subcircuit_pin.to_a.empty? &&
        pins.size == 1 && name_key(pins.first.name, audit) == isolated[net.name]
    end
    topology_after = [top.each_net.reject { |net| isolated.key?(net.name) }.map { |net| [net.cluster_id, net.name] },
                      top.each_device.to_a.size, top.each_subcircuit.to_a.size]
    reject!("unexpected topology mutation", audit) unless topology_before == topology_after
    audit["metadata_applied"] = true
    audit["binding_method"] = "physical_marker_to_existing_cluster"
    audit["added_pins"] = added
    audit["isolated_unused_input_nets"] = isolated.keys
    audit["external_port_count"] = reference_keys.size
    finish!(top, reference, audit)
  end
end
'''
TOP_PORT_CALL = r'''require "json"
edb_port_layout = RBA::Layout.new
edb_port_layout.read($in_gds)
begin
  edb_ground_names = JSON.parse($ground_port_names)
  edb_ports = ICAtlasTopPorts.bind!(edb_port_layout, $expected_top, lvs_data,
                                   edb_reference_top, edb_ground_names, edb_port_contract)
  edb_ports["reference_identity_transport"] = edb_reference_transport if edb_port_contract
  edb_top = netlist.circuit_by_name($expected_top)
  edb_names = edb_top.each_net.reject { |net| net.name.empty? }.to_h { |net| [net.name.upcase, net.cluster_id] }
  edb_name_plan = {}
  edb_ports["ports"].each do |row|
    net = edb_top.net_for_pin(row["layout_pin_id"])
    next unless net.name.empty? && !edb_name_plan.key?(net.cluster_id)
    name = row["name"]
    key = name.upcase
    if edb_names.key?(key) && edb_names[key] != net.cluster_id
      raise ICAtlasTopPorts::Error.new("IC-Atlas top ports: explicit port net name conflicts with another extracted net", edb_ports)
    end
    edb_names[key] = net.cluster_id
    edb_name_plan[net.cluster_id] = [net, name]
  end
  edb_ports["newly_named_nets"] = edb_name_plan.map do |cluster_id, (net, name)|
    net.name = name
    {"cluster_id" => cluster_id, "original_name" => "", "explicit_name" => name}
  end
  edb_ports["ports"].each do |row|
    row["original_net_name"] = row["net_name"]
    row["net_name"] = edb_top.net_for_pin(row["layout_pin_id"]).name
  end
  edb_ports.merge!("passed" => true, "complete" => true, "ground_nets" => edb_ground_names)
  File.write($port_binding_file, JSON.pretty_generate(edb_ports) + "\n")
rescue ICAtlasTopPorts::Error => error
  File.write($port_binding_file, JSON.pretty_generate(error.audit.merge("passed" => false, "complete" => false, "error" => error.message)) + "\n")
  raise
end
'''

                                                                       
PROBE_SCRIPT = r'''import hashlib
import json
from pathlib import Path
import pya

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def circuit_stats(nl, top, spice=False):
    circuits = list(nl.each_circuit())
    selected = nl.circuit_by_name(top)
    if selected is None and spice:
        possible = [c for c in circuits if c.name.lower() == top.lower()]
        selected = possible[0] if len(possible) == 1 else None
    if selected is None:
        raise ValueError("expected top absent from native comparison database")
    pending, seen, reachable = [selected], set(), []
    while pending:
        current = pending.pop()
        if current.name in seen:
            continue
        seen.add(current.name)
        reachable.append(current)
        pending.extend(child.circuit_ref() for child in current.each_subcircuit())
    return {
        "circuits": len(circuits), "top": selected.name,
        "top_pins": selected.pin_count(),
        "reachable_circuits": len(reachable),
        "reachable_devices": sum(len(list(c.each_device())) for c in reachable),
        "reachable_subcircuits": sum(len(list(c.each_subcircuit())) for c in reachable),
    }

database = pya.LayoutVsSchematic()
database.read(report_file)
cross = database.xref()
pairs = list(cross.each_circuit_pair())
pair_rows = []
pin_rows = []
net_rows = []
top_pair = None
for pair in pairs:
    first, second, status = pair.first(), pair.second(), pair.status()
    pair_rows.append({
        "layout": first.name if first is not None else None,
        "reference": second.name if second is not None else None,
        "status": str(status),
        "matched": status == pya.NetlistCrossReference.Match,
    })
    if first is not None and first.name == expected_top:
        if top_pair is not None:
            raise ValueError("duplicate native top circuit pair")
        top_pair = pair
        for pins in cross.each_pin_pair(pair):
            layout_pin, reference_pin = pins.first(), pins.second()
            pin_rows.append({
                "layout": layout_pin.name() if layout_pin is not None else None,
                "reference": reference_pin.name() if reference_pin is not None else None,
                "layout_id": layout_pin.id() if layout_pin is not None else None,
                "reference_id": reference_pin.id() if reference_pin is not None else None,
                "status": str(pins.status()),
                "matched": pins.status() == pya.NetlistCrossReference.Match,
            })
        def net_index(circuit):
            keys = [(net.expanded_name(), net.cluster_id) for net in circuit.each_net()] if circuit is not None else []
            if len(set(keys)) != len(keys):
                raise ValueError("ambiguous saved native net identity")
            return {key: index for index, key in enumerate(keys)}
        layout_nets = net_index(first)
        reference_nets = net_index(second)
        def net_identity(net, members):
            if net is None:
                return None
            key = (net.expanded_name(), net.cluster_id)
            if key not in members:
                raise ValueError("foreign saved native net identity")
            return {"index": members[key], "name": net.name, "cluster_id": net.cluster_id}
        for nets in cross.each_net_pair(pair):
            net_rows.append({
                "layout": net_identity(nets.first(), layout_nets),
                "reference": net_identity(nets.second(), reference_nets),
                "status": str(nets.status()),
                "matched": nets.status() == pya.NetlistCrossReference.Match,
            })
extracted = pya.Netlist()
extracted.read(target_netlist, pya.NetlistSpiceReader())
binding = json.loads(Path(port_binding_file).read_text())
layout_top = database.netlist().circuit_by_name(expected_top)
reference_top = database.reference.circuit_by_name(expected_top)
if reference_top is None:
    reference_top = database.reference.circuit_by_name(expected_top.upper())

def pins_by_name(circuit):
    pins = list(circuit.each_pin())
    result = {pin.name().upper(): pin for pin in pins}
    if len(result) != len(pins):
        raise ValueError("duplicate saved native top pin names")
    return result

layout_pins = pins_by_name(layout_top)
reference_pins = pins_by_name(reference_top)
expected_names = [row["reference_name"].upper() for row in binding["ports"]]
if (len(set(expected_names)) != len(expected_names) or set(expected_names) != set(layout_pins)
        or set(expected_names) != set(reference_pins)):
    raise ValueError("saved native top pin membership differs from physical binding")
bound_pins = []
canonical_pins = []
for row in binding["ports"]:
    pin = layout_pins[row["reference_name"].upper()]
    reference_pin = reference_pins[row["reference_name"].upper()]
    net = layout_top.net_for_pin(pin.id()) if pin is not None else None
    other_net = reference_top.net_for_pin(reference_pin.id())
    layout_net = net_identity(net, layout_nets)
    reference_net = net_identity(other_net, reference_nets)
    direct = [i for i, item in enumerate(pin_rows) if item["matched"]
              and item["layout_id"] == pin.id() and item["reference_id"] == reference_pin.id()
              and item["layout"].upper() == pin.name().upper()
              and item["reference"].upper() == reference_pin.name().upper()]
    network = [i for i, item in enumerate(net_rows) if item["layout"] == layout_net
               and item["reference"] == reference_net and layout_net is not None and reference_net is not None]
    proof = None
    if direct:
        proof = {"kind": "pin", "index": direct[0]}
    elif len(network) == 1 and net_rows[network[0]]["matched"]:
        proof = {"kind": "net", "index": network[0]}
    canonical_pins.append({"layout": pin.name(), "reference": reference_pin.name(),
                           "layout_id": pin.id(), "reference_id": reference_pin.id(),
                           "layout_net": layout_net, "reference_net": reference_net,
                           "proof": proof, "status": "Match" if proof else "Unproven",
                           "matched": proof is not None})
    bound_pins.append({"name": pin.name() if pin is not None else None,
                       "runtime_layout_pin_id": row["layout_pin_id"],
                       "runtime_reference_pin_id": row["reference_pin_id"],
                       "layout_pin_id": pin.id(),
                       "reference_pin_id": reference_pin.id(),
                       "reference_name": reference_pin.name(),
                       "net_name": net.name if net is not None else None,
                       "layout_net": layout_net, "reference_net": reference_net})
result = {
    "schema_version": 2,
    "top": expected_top,
    "report_sha256": digest(report_file),
    "extracted_sha256": digest(target_netlist),
    "port_binding_sha256": digest(port_binding_file),
    "port_binding": binding,
    "bound_pins": bound_pins,
    "layout": circuit_stats(database.netlist(), expected_top),
    "reference": circuit_stats(database.reference, expected_top, True),
    "saved_extracted": circuit_stats(extracted, expected_top, True),
    "circuit_pairs": pair_rows,
    "circuit_pair_count": len(pair_rows),
    "all_circuits_match": bool(pair_rows) and all(row["matched"] for row in pair_rows),
    "top_pair_matches": any(row["layout"] == expected_top and (row["reference"] or "").lower() == expected_top.lower() and row["matched"] for row in pair_rows),
    "raw_top_pin_pairs": pin_rows,
    "raw_top_pin_pair_count": len(pin_rows),
    "raw_top_net_pairs": net_rows,
    "raw_top_net_pair_count": len(net_rows),
    "top_pin_pairs": canonical_pins,
    "top_pin_pair_count": len(canonical_pins),
}
Path(verification_file).write_text(json.dumps(result, indent=2) + "\n")
'''


class LvsError(ValueError):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def regular_input(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
        raise LvsError("missing, empty, or symlinked input: %s" % path)
    return path.resolve()


def assemble_reference(top_cdl: Path, masters: Path, dest: Path, top: str, identity=None):
    """Check the CDL hierarchy cards; KLayout still parses all electrical data."""
    definitions, references, cards, comments = {}, [], [], []
    separators = 0
    for path in (top_cdl, masters):
        logical = []
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line.startswith("*"):
                comments.append(line)
                continue
            if not line:
                continue
            if line.startswith("+"):
                if not logical:
                    raise LvsError("orphan CDL continuation")
                logical[-1] += " " + line[1:]
            else:
                logical.append(line)
        current = None
        for line in logical:
            words = line.split()
            card = words[0].lower()
            if card in (".include", ".inc", ".lib", ".end"):
                raise LvsError("external or terminating CDL directive is unsupported")
            if card == ".subckt":
                if current is not None or len(words) < 3:
                    raise LvsError("invalid CDL subcircuit definition")
                current = words[1].lower()
                if current in definitions:
                    raise LvsError("duplicate CDL subcircuit: " + words[1])
                definitions[current] = {"pins": len(words) - 2, "pin_names": words[2:], "devices": 0,
                                        "children": [], "instances": set(), "instance_records": []}
            elif card == ".ends":
                if current is None or len(words) > 2 or (len(words) == 2 and words[1].lower() != current):
                    raise LvsError("unbalanced CDL subcircuit end")
                current = None
            elif not card.startswith("."):
                if current is None:
                    raise LvsError("CDL device outside a subcircuit")
                info = definitions[current]
                if card in info["instances"]:
                    raise LvsError("duplicate CDL instance: " + words[0])
                info["instances"].add(card)
                info["devices"] += 1
                if card.startswith("x"):
                    positional = words[:next((i for i, word in enumerate(words) if "=" in word or word.lower() == "params:"), len(words))]
                    if len(positional) < 3:
                        raise LvsError("invalid CDL subcircuit instance")
                    if len(positional) >= 4 and positional[-2] == "/":
                        words = words[:len(positional) - 2] + words[len(positional) - 1:]
                        line = " ".join(words)
                        positional = positional[:-2] + positional[-1:]
                        separators += 1
                    child = positional[-1].lower()
                    info["children"].append(child)
                    info["instance_records"].append({"name": positional[0][1:], "master": positional[-1]})
                    references.append((current, child, len(positional) - 2))
            cards.append(line)
        if current is not None:
            raise LvsError("unterminated CDL subcircuit")
    if top.lower() not in definitions or definitions[top.lower()]["devices"] == 0:
        raise LvsError("reference top missing or empty")
    for parent, child, pins in references:
        if child not in definitions:
            raise LvsError("undefined CDL master: " + child)
        if definitions[child]["pins"] != pins:
            raise LvsError("CDL master pin count mismatch: " + child)
    seen, active = set(), set()
    def visit(name):
        if name in active:
            raise LvsError("recursive CDL hierarchy")
        if name in seen:
            return
        active.add(name)
        for child in definitions[name]["children"]:
            visit(child)
        active.remove(name)
        seen.add(name)
    visit(top.lower())
    reachable = len(seen)
    for name in definitions:
        visit(name)
    if identity is not None:
        identity.update(top_instances=definitions[top.lower()]["instance_records"],
                        masters={name: {key: value for key, value in row.items()
                                        if key in ("pin_names", "devices", "children")}
                                 for name, row in definitions.items()})
    with Path(dest).open("xb") as stream:
        stream.write(("\n".join(comments + cards) + "\n").encode())
    return {"defined_subcircuits": len(definitions), "reachable_subcircuits": reachable,
            "subcircuit_instances": len(references), "normalized_cdl_separators": separators}


def prepare_lvs_deck(source: Path, dest: Path):
    source = regular_input(source)
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != SUPPORTED_DECK_SHA256:
        raise LvsError("unsupported PDK LVS deck SHA256")
    root = ET.fromstring(data)
    texts = root.findall("text")
    if (root.tag != "klayout-macro" or len(texts) != 1
            or root.findtext("interpreter") != "dsl"
            or root.findtext("dsl-interpreter-name") != "lvs-dsl-xml"):
        raise LvsError("unsupported KLayout macro structure")
    body = texts[0].text or ""
    reference_anchor = '# true: use net names instead of numbers\n'
    if body.count(ORIGINAL_TAIL) != 1 or not body.endswith(ORIGINAL_TAIL):
        raise LvsError("unsupported PDK comparison block")
    if body.count(reference_anchor) != 1:
        raise LvsError("unsupported PDK reference block")
    for reference in ('schematic($cdl_file)', 'schematic("sky130hd.cdl")'):
        if body.count(reference) != 1:
            raise LvsError("unsupported PDK schematic reader block")
        body = body.replace(reference, reference[:-1] + ', edb_spice_reader)', 1)
    body = SPICE_READER + "\n" + TOP_PORTS + "\n" + body
    body = body.replace(reference_anchor, REFERENCE_GUARD + SHORT_PROPAGATION + "\n" + reference_anchor, 1)
    if body.count("  report($report_file)\n") != 1:
        raise LvsError("unsupported PDK report block")
    body = body.replace("  report($report_file)\n", "  report_lvs($report_file)\n", 1)
    substrate_anchor = 'connect_global(SUB, "VNB")\n'
    if body.count(substrate_anchor) != 1:
        raise LvsError("unsupported PDK global substrate block")
    body = body.replace(substrate_anchor, substrate_anchor + PTAP_GLOBAL, 1)
    deepwell_anchor = 'DNWELL  = polygons(64, 18)\n'
    if body.count(deepwell_anchor) != 1:
        raise LvsError("unsupported PDK deep-well layer block")
    body = body.replace(deepwell_anchor, deepwell_anchor + DNWELL_GUARD, 1)
    simplify_anchor = 'netlist.simplify\n'
    if body.count(simplify_anchor) != 1:
        raise LvsError("unsupported PDK layout simplification block")
    body = body.replace(simplify_anchor, simplify_anchor + FOLDED_NORMALIZATION + TOP_PORT_CALL, 1)
    texts[0].text = body[:-len(ORIGINAL_TAIL)] + RESULT_TAIL
    dest = Path(dest)
    with dest.open("xb") as stream:
        ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
    return {"source_sha256": digest(source), "prepared_sha256": digest(dest),
            "adapter": "sky130hd-device-lvs/1", "path": str(dest),
            "ideal_short_semantics": "join exactly the two nets in PDK R n1 n2 short cards",
            "empty_pdk_cells": "empty reference leaves flattened; PDK diode/tap abstractions do not model tap diodes",
            "substrate_assumption": 'common P-substrate: real PTAP contacts also connect to global VNB; no isolated deep-well model; tap density and latchup are not checked'}


def _positive_int(value):
    return type(value) is int and value > 0


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise LvsError("duplicate_native_readback_key: " + key)
        result[key] = value
    return result


def prepare_port_contract(path, expected_sha, odb_sha, top, target):
    try:
        return _prepare_port_contract(path, expected_sha, odb_sha, top, target)
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise LvsError("malformed trusted port-map: " + str(error)) from error


def _prepare_port_contract(path, expected_sha, odb_sha, top, target):
    """Reduce a frozen independent ODB export to its complete top-net contract."""
    path = regular_input(path)
    if (not isinstance(expected_sha, str) or digest(path) != expected_sha
            or not isinstance(odb_sha, str) or len(odb_sha) != 64
            or any(char not in "0123456789abcdef" for char in odb_sha)):
        raise LvsError("invalid or changed trusted port-map identity")
    data = json.loads(path.read_text(), object_pairs_hook=_unique_object)
    if (data.get("schema_version") != 1 or type(data.get("schema_version")) is not int
            or data.get("complete") is not True or data.get("unsupported") != []
            or data.get("top") != top or data.get("odb_sha256") != odb_sha
            or data.get("source_odb", {}).get("sha256") != odb_sha
            or data.get("trust_model") != "trusted_lef_standard_cell_terminals"
            or not _positive_int(data.get("dbu_per_micron"))):
        raise LvsError("incomplete or foreign trusted port-map")

    def name(value):
        if (not isinstance(value, str) or not value or not value.isascii()
                or len(value) > 1024 or any(char.isspace() or char == "," for char in value)):
            raise LvsError("ambiguous trusted port-map name")
        return value

    nets = {}
    for row in data["nets"]:
        key = name(row["name"])
        if key in nets or not isinstance(row["endpoints"], list) or len(set(row["endpoints"])) != len(row["endpoints"]):
            raise LvsError("duplicate trusted port-map net or membership")
        nets[key] = row
    endpoints = {}
    by_net = {key: [] for key in nets}
    iterms_by_net = {key: [] for key in nets}
    bterms_by_net = {key: [] for key in nets}
    for row in data["endpoints"]:
        key = name(row["id"])
        if key in endpoints or row["net"] not in nets or row["kind"] not in ("bterm", "iterm"):
            raise LvsError("invalid trusted port-map endpoint")
        if row["io_type"] not in ("INPUT", "OUTPUT", "INOUT"):
            raise LvsError("unsupported trusted port direction")
        if row["kind"] == "bterm":
            if key != "bterm:" + name(row["name"]) or row["trusted_internal"] is not False:
                raise LvsError("invalid trusted BTerm identity")
        else:
            for field in ("instance", "master", "terminal"):
                name(row[field])
            if key != "iterm:" + row["instance"] + "/" + row["terminal"] or row["trusted_internal"] is not True:
                raise LvsError("invalid trusted ITerm identity")
        endpoints[key] = row
        by_net[row["net"]].append(key)
        (bterms_by_net if row["kind"] == "bterm" else iterms_by_net)[row["net"]].append(row)
    for net in nets.values():
        actual = sorted(by_net[net["name"]])
        if actual != sorted(net["endpoints"]):
            raise LvsError("incomplete trusted port-map net membership")
    bterms = [row for row in endpoints.values() if row["kind"] == "bterm"]
    if (not bterms or len(bterms) != data["inventory"]["bterms"]
            or len(endpoints) != data["inventory"]["endpoints"]
            or len(nets) != data["inventory"]["nets"]
            or len({row["name"].upper() for row in bterms}) != len(bterms)):
        raise LvsError("incomplete or case-colliding trusted port membership")
    native_ids = [(row["instance"].upper(), row["master"].upper(), row["terminal"].upper())
                  for row in endpoints.values() if row["kind"] == "iterm"]
    if len(set(native_ids)) != len(native_ids):
        raise LvsError("case-colliding trusted cell terminal identities")
    instances = {}
    for row in endpoints.values():
        if row["kind"] != "iterm":
            continue
        key = row["instance"].upper()
        instance = instances.setdefault(key, {"name": row["instance"], "master": row["master"], "terminals": []})
        if instance["name"] != row["instance"] or instance["master"] != row["master"]:
            raise LvsError("ambiguous trusted instance identity")
        instance["terminals"].append({"name": row["terminal"], "net": row["net"], "io_type": row["io_type"]})
    layer_numbers = {"met1": 68, "met2": 69, "met3": 70, "met4": 71, "met5": 72}
    shapes = {row["id"]: [] for row in bterms}
    for row in data["shapes"]:
        if row.get("endpoint") not in shapes:
            continue
        endpoint = endpoints[row["endpoint"]]
        box = row["box"]
        if (row["kind"] != "pin" or row["net"] != endpoint["net"]
                or row["layer"] not in layer_numbers or not isinstance(box, list) or len(box) != 4
                or any(type(value) is not int for value in box) or box[0] >= box[2] or box[1] >= box[3]):
            raise LvsError("unsupported trusted top-pin geometry")
        shapes[endpoint["id"]].append({"layer": layer_numbers[row["layer"]], "box": box})
    groups = []
    ports = []
    for key in sorted({row["net"] for row in bterms}):
        pins = bterms_by_net[key]
        terms = iterms_by_net[key]
        groups.append({"name": key, "ports": [row["name"] for row in pins],
                       "terminals": [{field: row[field] for field in ("instance", "master", "terminal")} for row in terms]})
        for pin in pins:
            if not shapes[pin["id"]]:
                raise LvsError("trusted top port has no pin geometry")
            ports.append({"name": pin["name"], "net": key, "io_type": pin["io_type"],
                          "unused_input": pin["io_type"] == "INPUT" and not terms and len(pins) == 1,
                          "shapes": shapes[pin["id"]]})
    contract = {"schema_version": 1, "top": top, "port_map_sha256": expected_sha,
                "odb_sha256": odb_sha, "dbu_per_micron": data["dbu_per_micron"], "ports": ports, "nets": groups,
                "instances": [instances[key] for key in sorted(instances)]}
    with Path(target).open("x") as stream:
        json.dump(contract, stream, indent=2)
        stream.write("\n")
    return contract


def prepare_reference_identity(contract, parsed, reference_cdl, contract_path, workdir):
    """Prove raw writer membership before native SPICE decodes instance names."""
    expected = {row["name"].upper(): row for row in contract["instances"]}
    actual = {}
    for row in parsed["top_instances"]:
        key = row["name"].upper()
        if key in actual or key not in expected or row["master"].upper() != expected[key]["master"].upper():
            raise LvsError("raw CDL and ODB instance identity mismatch")
        actual[key] = row
    filler_masters = {"sky130_fd_sc_hd__fill_" + str(width) for width in (1, 2, 4, 8)}
    filler_pins = ["VGND", "VNB", "VPB", "VPWR"]
    omitted = []
    for key, row in expected.items():
        master = parsed["masters"].get(row["master"].lower())
        if master is None or sorted(pin.upper() for pin in master["pin_names"]) != sorted(
                pin["name"].upper() for pin in row["terminals"]):
            raise LvsError("complete ODB and CDL master pin membership differs")
        if key in actual:
            continue
        if (row["master"].lower() not in filler_masters or master["devices"] != 0 or master["children"]
                or sorted(pin.upper() for pin in master["pin_names"]) != filler_pins
                or any(pin["io_type"] != "INOUT" for pin in row["terminals"])):
            raise LvsError("CDL omitted an instance other than a proven empty filler")
        omitted.append({"name": row["name"], "master": row["master"],
                        "pins": filler_pins, "raw_cdl_absent": True, "master_device_count": 0})
    probe = Path(workdir) / "instance_names.cdl"
    cards = [".SUBCKT IC_ATLAS_INSTANCE_NAMES ROOT"]
    cards.extend("X" + row["name"] + " P" + str(index) + " IC_ATLAS_NAME_CELL"
                 for index, row in enumerate(contract["instances"]))
    cards.extend([".ENDS IC_ATLAS_INSTANCE_NAMES", ".SUBCKT IC_ATLAS_NAME_CELL A",
                  "R1 A INTERNAL 1", ".ENDS IC_ATLAS_NAME_CELL"])
    raw_ports = [row["name"] for row in contract["ports"]]
    if sorted(name.upper() for name in raw_ports) != sorted(
            name.upper() for name in parsed["masters"][contract["top"].lower()]["pin_names"]):
        raise LvsError("raw CDL and ODB port membership differs")
    cards.append(".SUBCKT IC_ATLAS_PORT_NAMES " + " ".join(raw_ports))
    cards.append(".ENDS IC_ATLAS_PORT_NAMES")
    with probe.open("x") as stream:
        stream.write("\n".join(cards) + "\n")
    identity = {"schema_version": 1, "reference_sha256": digest(reference_cdl),
                "contract_sha256": digest(contract_path), "name_probe_sha256": digest(probe),
                "raw_cdl_instances": list(actual.values()), "omitted_fillers": omitted}
    with (Path(workdir) / "reference_identity.json").open("x") as stream:
        json.dump(identity, stream, indent=2)
        stream.write("\n")
    return identity


def validate_pin_proofs(report):
    """Bind canonical pin coverage to the saved native pin or net comparison."""
    pins = report.get("top_pin_pairs")
    if not isinstance(pins, list):
        raise LvsError("invalid_native_top_pin_pairs")
    for kind in ("pin", "net"):
        rows = report.get("raw_top_" + kind + "_pairs")
        count = report.get("raw_top_" + kind + "_pair_count")
        if not isinstance(rows, list) or type(count) is not int or count != len(rows):
            raise LvsError("invalid_raw_native_" + kind + "_coverage")
        for row in rows:
            if (not isinstance(row, dict) or not isinstance(row.get("status"), str)
                    or type(row.get("matched")) is not bool or row["matched"] != (row["status"] == "Match")):
                raise LvsError("invalid_raw_native_" + kind + "_status")
            for side in ("layout", "reference"):
                item = row.get(side)
                if kind == "pin":
                    identity = row.get(side + "_id")
                    if not ((item is None and identity is None) or
                            (isinstance(item, str) and item and type(identity) is int and identity >= 0)):
                        raise LvsError("invalid_raw_native_pin_identity")
                elif item is not None and (not isinstance(item, dict)
                        or set(item) != {"index", "name", "cluster_id"}
                        or type(item["index"]) is not int or item["index"] < 0
                        or not isinstance(item["name"], str)
                        or type(item["cluster_id"]) is not int or item["cluster_id"] < 0):
                    raise LvsError("invalid_raw_native_net_identity")
    raw_pins, raw_nets = report["raw_top_pin_pairs"], report["raw_top_net_pairs"]
    for pin in pins:
        if not isinstance(pin, dict):
            raise LvsError("invalid_native_top_pin_pairs")
        for side in ("layout", "reference"):
            net = pin.get(side + "_net")
            if (not isinstance(net, dict) or set(net) != {"index", "name", "cluster_id"}
                    or type(net["index"]) is not int or net["index"] < 0
                    or not isinstance(net["name"], str)
                    or type(net["cluster_id"]) is not int or net["cluster_id"] < 0):
                raise LvsError("invalid_saved_pin_net_identity")
        proof = pin.get("proof")
        if proof is None and pin.get("matched") is False and pin.get("status") == "Unproven":
            continue
        if (not isinstance(proof, dict) or set(proof) != {"kind", "index"}
                or proof["kind"] not in ("pin", "net") or type(proof["index"]) is not int
                or proof["index"] < 0):
            raise LvsError("missing_native_top_pin_proof")
        rows = raw_pins if proof["kind"] == "pin" else raw_nets
        if proof["index"] >= len(rows):
            raise LvsError("native_top_pin_proof_out_of_range")
        raw = rows[proof["index"]]
        if raw["matched"] is not True or raw["status"] != "Match":
            raise LvsError("native_top_pin_proof_not_matched")
        if proof["kind"] == "pin":
            for side in ("layout", "reference"):
                if (raw.get(side + "_id") != pin.get(side + "_id")
                        or type(raw.get(side + "_id")) is not int
                        or not isinstance(raw.get(side), str) or not isinstance(pin.get(side), str)
                        or raw[side].upper() != pin[side].upper()):
                    raise LvsError("native_top_pin_proof_identity_mismatch")
        else:
            matches = [row for row in raw_nets if row.get("layout") == pin["layout_net"]
                       and row.get("reference") == pin["reference_net"]]
            if (len(matches) != 1 or raw.get("layout") != pin["layout_net"]
                    or raw.get("reference") != pin["reference_net"]):
                raise LvsError("native_top_pin_net_proof_identity_mismatch")


def parse_lvs_result(log: str, rc: int, artifacts: dict, read_artifact=None):
    """Validate the native-database readback and its binding to saved artifacts."""
    reasons = []
    markers = [line[len(MARKER):] for line in log.splitlines() if line.startswith(MARKER)]
    if len(markers) != 1 or markers[0] not in ("true", "false"):
        reasons.append("missing_or_ambiguous_compare_marker")
    compared = markers == ["true"]
    if type(rc) is not int or rc != 0:
        reasons.append("klayout_nonzero_exit")
    if not compared:
        reasons.append("compare_did_not_match")
    report = {}
    artifact_info = {}
    artifact_bytes = {}
    validated = False
    try:
        for name in ("database", "extracted", "verification", "ports"):
            path = artifacts[name]
            if read_artifact is None:
                path = regular_input(path)
                raw = path.read_bytes()
            else:
                raw = read_artifact(path)
            artifact_bytes[name] = raw
            artifact_info[name] = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
        if len({row["path"] for row in artifact_info.values()}) != 4:
            raise LvsError("native_artifact_paths_are_not_distinct")
        report = json.loads(artifact_bytes["verification"], object_pairs_hook=_unique_object)
        if type(report) is not dict or type(report.get("schema_version")) is not int or report["schema_version"] != 2:
            raise LvsError("invalid_native_readback_schema")
        if (report.get("report_sha256") != artifact_info["database"]["sha256"]
                or report.get("extracted_sha256") != artifact_info["extracted"]["sha256"]
                or report.get("port_binding_sha256") != artifact_info["ports"]["sha256"]):
            raise LvsError("native_readback_artifact_hash_mismatch")
        top = artifacts["top"]
        if not isinstance(top, str) or not top or report.get("top") != top:
            raise LvsError("native_readback_top_mismatch")
        for name in ("layout", "reference", "saved_extracted"):
            stats = report.get(name)
            actual_top = stats.get("top") if isinstance(stats, dict) else None
            if (not isinstance(actual_top, str) or (actual_top != top if name == "layout" else actual_top.lower() != top.lower())
                    or not all(_positive_int(stats.get(k)) for k in
                               ("circuits", "top_pins", "reachable_circuits", "reachable_devices"))
                    or stats["reachable_circuits"] > stats["circuits"]
                    or type(stats.get("reachable_subcircuits")) is not int
                    or stats["reachable_subcircuits"] < 0):
                raise LvsError("empty_or_invalid_%s_hierarchy" % name)
        for key in ("circuits", "top_pins", "reachable_circuits", "reachable_devices", "reachable_subcircuits"):
            if report["layout"][key] != report["saved_extracted"][key]:
                raise LvsError("saved_extracted_hierarchy_mismatch")
        pairs = report.get("circuit_pairs")
        if (not isinstance(pairs, list) or not pairs
                or type(report.get("circuit_pair_count")) is not int
                or report["circuit_pair_count"] != len(pairs)):
            raise LvsError("invalid_circuit_pair_coverage")
        all_match = all(isinstance(p, dict) and p.get("matched") is True
                        and p.get("status") == "Match"
                        and isinstance(p.get("layout"), str) and p["layout"]
                        and isinstance(p.get("reference"), str) and p["reference"] for p in pairs)
        top_match = any(isinstance(p, dict) and p.get("layout") == top
                        and isinstance(p.get("reference"), str) and p["reference"].lower() == top.lower()
                        and p.get("matched") is True for p in pairs)
        if not all_match or not top_match or report.get("all_circuits_match") is not True or report.get("top_pair_matches") is not True:
            reasons.append("native_database_circuit_mismatch")
        if all_match:
            for side in ("layout", "reference"):
                names = [p[side].lower() for p in pairs]
                if len(set(names)) != len(names) or len(names) != report[side]["circuits"]:
                    raise LvsError("incomplete_or_duplicate_native_circuit_pairs")
        pin_pairs = report.get("top_pin_pairs")
        if not isinstance(pin_pairs, list) or type(report.get("top_pin_pair_count")) is not int or report["top_pin_pair_count"] != len(pin_pairs):
            raise LvsError("invalid_native_top_pin_pairs")
        validate_pin_proofs(report)
        pin_match = bool(pin_pairs) and all(
            isinstance(p, dict) and p.get("matched") is True and p.get("status") == "Match"
            and isinstance(p.get("layout"), str) and p["layout"]
            and isinstance(p.get("reference"), str) and p["reference"]
            and p["layout"].lower() == p["reference"].lower()
            and type(p.get("layout_id")) is int and p["layout_id"] >= 0
            and type(p.get("reference_id")) is int and p["reference_id"] >= 0 for p in pin_pairs)
        if pin_match:
            for side in ("layout", "reference"):
                ids = [p[side + "_id"] for p in pin_pairs]
                names = [p[side].lower() for p in pin_pairs]
                pin_match = pin_match and len(set(ids)) == len(ids) == report[side]["top_pins"] and len(set(names)) == len(names)
        if not pin_match:
            reasons.append("native_top_pin_identity_or_coverage_mismatch")
        binding = report.get("port_binding")
        if (not isinstance(binding, dict) or binding.get("passed") is not True
                or binding.get("complete") is not True or binding.get("top") != top
                or type(binding.get("schema_version")) is not int or binding["schema_version"] != 1
                or binding != json.loads(artifact_bytes["ports"], object_pairs_hook=_unique_object)
                or binding.get("binding_method") not in ("complete_existing_native_pins", "physical_marker_to_existing_cluster")
                or binding.get("ground_nets") != artifacts["ground_nets"]
                or binding.get("final_external_pin_membership_exact") is not True
                or type(binding.get("external_port_count")) is not int
                or binding["external_port_count"] != report["layout"]["top_pins"]):
            raise LvsError("invalid_physical_top_port_binding")
        if artifacts.get("port_contract") is not None:
            contract = artifacts["port_contract"]
            if binding.get("port_map_sha256") != contract["port_map_sha256"] or binding.get("odb_sha256") != contract["odb_sha256"]:
                raise LvsError("foreign_trusted_top_port_binding")
            by_name = {row["name"].upper(): row for row in contract["ports"]}
            for row in binding.get("ports", []):
                expected = by_name.get(str(row.get("reference_name", "")).upper())
                if expected is None or (row.get("unused_input") is True and
                        (expected["unused_input"] is not True or row.get("cluster_id") != 0)):
                    raise LvsError("invalid_unused_input_binding")
        bound = report.get("bound_pins")
        ports = binding.get("ports")
        if (not isinstance(ports, list) or not isinstance(bound, list)
                or len(ports) != binding["external_port_count"] or len(bound) != len(ports)):
            raise LvsError("incomplete_physical_top_port_binding")
        transport_fields = {"runtime_layout_pin_id", "runtime_reference_pin_id", "reference_pin_id", "reference_name"}
        if any(isinstance(row, dict) and transport_fields.intersection(row) for row in bound):
            if not all(isinstance(row, dict) and transport_fields <= row.keys() for row in bound):
                raise LvsError("incomplete_saved_top_pin_identity_transport")
        for row, native in zip(ports, bound):
            if (not isinstance(row, dict) or not isinstance(native, dict)
                    or not isinstance(row.get("reference_name"), str)
                    or type(row.get("layout_pin_id")) is not int
                    or type(row.get("reference_pin_id")) is not int
                    or type(native.get("layout_pin_id")) is not int or native["layout_pin_id"] < 0
                    or not isinstance(native.get("name"), str)
                    or native["name"].upper() != row["reference_name"].upper()
                    or native.get("net_name") != row.get("net_name")):
                raise LvsError("physical_top_port_binding_native_identity_mismatch")
            transported = "runtime_layout_pin_id" in native or artifacts.get("port_contract") is not None
            if transported:
                if (type(native.get("runtime_layout_pin_id")) is not int
                        or native["runtime_layout_pin_id"] != row["layout_pin_id"]
                        or type(native.get("runtime_reference_pin_id")) is not int
                        or native["runtime_reference_pin_id"] != row["reference_pin_id"]
                        or type(native.get("reference_pin_id")) is not int or native["reference_pin_id"] < 0
                        or not isinstance(native.get("reference_name"), str)
                        or native["reference_name"].upper() != row["reference_name"].upper()):
                    raise LvsError("invalid_saved_top_pin_identity_transport")
                saved_reference_id = native["reference_pin_id"]
            else:
                if native["layout_pin_id"] != row["layout_pin_id"]:
                    raise LvsError("unproven_saved_top_pin_identity_transport")
                saved_reference_id = row["reference_pin_id"]
            if pin_match and not any(p["layout_id"] == native["layout_pin_id"]
                    and p["reference_id"] == saved_reference_id
                    and p["reference"].upper() == row["reference_name"].upper()
                    and p["layout_net"] == native.get("layout_net")
                    and p["reference_net"] == native.get("reference_net")
                    and p["layout_net"]["name"] == native["net_name"] for p in pin_pairs):
                raise LvsError("physical_top_port_binding_pair_mismatch")
        if len({row["layout_pin_id"] for row in ports}) != len(ports):
            raise LvsError("duplicate_physical_top_port_binding")
        if len({row["layout_pin_id"] for row in bound}) != len(bound):
            raise LvsError("duplicate_saved_top_pin_binding")
        if any("runtime_reference_pin_id" in row for row in bound):
            if (len({row.get("reference_pin_id") for row in bound}) != len(bound)
                    or len({row["reference_pin_id"] for row in ports}) != len(ports)):
                raise LvsError("duplicate_reference_top_pin_binding")
        validated = True
    except (KeyError, TypeError, ValueError, OSError) as exc:
        reasons.append(str(exc))
    return {"passed": not reasons, "complete": validated and len(markers) == 1
            and markers[0] in ("true", "false") and type(rc) is int
            and ((compared and rc == 0) or (not compared and rc != 0)),
        "checks": {"device_lvs": not reasons}, "reasons": reasons,
        "artifacts": artifact_info, "comparison": report}


def _execute(argv, cwd, timeout):
    return subprocess.run(argv, cwd=cwd, capture_output=True,
                          timeout=timeout, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))


def _text(value):
    return value.decode(errors="replace") if isinstance(value, bytes) else (value or "")


def _save_logs(path, stdout, stderr):
    path.with_suffix(".stdout").write_bytes(stdout if isinstance(stdout, bytes) else (stdout or "").encode())
    path.with_suffix(".stderr").write_bytes(stderr if isinstance(stderr, bytes) else (stderr or "").encode())
    text = _text(stdout) + "\n" + _text(stderr)
    path.write_text(text)
    return text


def run_lvs(config: dict, gds: Path, reference_cdl: Path, workdir: Path, run_command=None):
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=False)
    result = {"schema_version": 1, "passed": False, "complete": False,
              "top": config.get("top"), "gds_sha256": None, "reference_cdl_sha256": None,
              "checks": {"device_lvs": False}, "artifacts": {}, "reasons": [], "commands": []}
    execute = run_command or _execute
    active_log = workdir / "lvs.log"
    active_command = None
    try:
        gds, reference_cdl = regular_input(gds), regular_input(reference_cdl)
        original_cdl = reference_cdl
        if not isinstance(config.get("top"), str) or not config["top"].strip():
            raise LvsError("explicit top is required")
        grounds = config.get("ground_nets")
        if (not isinstance(grounds, list) or not grounds
                or any(not isinstance(name, str) or not name or not name.isascii() or any(ch.isspace() for ch in name) for name in grounds)
                or len({name.upper() for name in grounds}) != len(grounds)):
            raise LvsError("explicit, unique ground_nets are required")
        result["ground_nets"] = grounds
        port_contract = None
        supplied = [config.get(key) for key in ("port_map", "port_map_sha256", "odb_sha256")]
        if any(value is not None for value in supplied):
            if any(value is None for value in supplied):
                raise LvsError("port-map requires geometry and ODB SHA256 identities")
            port_contract = prepare_port_contract(*supplied, config["top"], workdir / "port_contract.json")
            result.update(port_map_sha256=supplied[1], odb_sha256=supplied[2])
        timeout = config.get("timeout", 600)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise LvsError("timeout must be finite and positive")
        deadline = time.monotonic() + timeout
        def remaining(command):
            budget = deadline - time.monotonic()
            if budget <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            return budget
        result.update(gds_sha256=digest(gds), reference_cdl_sha256=digest(reference_cdl))
        masters = regular_input(config.get("masters", ""))
        result["masters_sha256"] = digest(masters)
        reference_cdl = workdir / "reference.cdl"
        reference_identity = {} if port_contract is not None else None
        result["reference_hierarchy"] = assemble_reference(original_cdl, masters, reference_cdl, config["top"], reference_identity)
        if port_contract is not None:
            result["reference_identity"] = prepare_reference_identity(
                port_contract, reference_identity, reference_cdl, workdir / "port_contract.json", workdir)
        result["effective_reference_cdl_sha256"] = digest(reference_cdl)
        result["deck"] = prepare_lvs_deck(Path(config["deck"]), workdir / "device.lylvs")
        database, extracted = workdir / "comparison.lvsdb", workdir / "extracted.cir"
        verification = workdir / "native_readback.json"
        ports = workdir / "port_binding.json"
        variables = ["-rd", "in_gds=" + str(gds), "-rd", "cdl_file=" + str(reference_cdl),
                     "-rd", "report_file=" + str(database), "-rd", "target_netlist=" + str(extracted),
                     "-rd", "expected_top=" + config["top"],
                     "-rd", "ground_port_names=" + json.dumps(grounds),
                     "-rd", "port_binding_file=" + str(ports)]
        if port_contract is not None:
            variables += ["-rd", "trusted_port_contract=" + str(workdir / "port_contract.json"),
                          "-rd", "trusted_reference_identity=" + str(workdir / "reference_identity.json"),
                          "-rd", "instance_name_probe=" + str(workdir / "instance_names.cdl")]
        command = [str(config.get("klayout", "klayout")), "-b", *variables, "-r", str(workdir / "device.lylvs")]
        active_command = command
        process = execute(command, cwd=workdir, timeout=remaining(command))
        log = _save_logs(active_log, process.stdout, process.stderr)
        result["commands"].append({"argv": command, "returncode": process.returncode})
        probe = workdir / "read_native.py"
        probe.write_text(PROBE_SCRIPT)
        probe_cmd = [str(config.get("klayout", "klayout")), "-b", *variables,
                     "-rd", "verification_file=" + str(verification), "-r", str(probe)]
        if database.is_file() and extracted.is_file():
            active_log = workdir / "read_native.log"
            active_command = probe_cmd
            checked = execute(probe_cmd, cwd=workdir, timeout=remaining(probe_cmd))
            _save_logs(active_log, checked.stdout, checked.stderr)
            result["commands"].append({"argv": probe_cmd, "returncode": checked.returncode})
            if checked.returncode != 0:
                raise LvsError("native_database_readback_failed")
        verdict = parse_lvs_result(log, process.returncode,
                                   {"database": database, "extracted": extracted,
                                    "verification": verification, "ports": ports,
                                    "ground_nets": grounds, "top": config["top"], "port_contract": port_contract})
        result.update(verdict)
        if (digest(gds) != result["gds_sha256"] or digest(original_cdl) != result["reference_cdl_sha256"]
                or digest(reference_cdl) != result["effective_reference_cdl_sha256"]
                or digest(masters) != result["masters_sha256"]):
            raise LvsError("input_changed_during_lvs")
        if port_contract is not None and digest(config["port_map"]) != result["port_map_sha256"]:
            raise LvsError("port_map_changed_during_lvs")
    except (LvsError, ET.ParseError, OSError, subprocess.TimeoutExpired, ValueError) as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            _save_logs(active_log, exc.stdout, exc.stderr)
            result["commands"].append({"argv": active_command, "returncode": None, "timed_out": True})
            result["timed_out"] = True
        result.update(passed=False, complete=False, checks={"device_lvs": False})
        result["reasons"].append(str(exc))
    for name in ("lvs.log", "lvs.stdout", "lvs.stderr", "read_native.log", "read_native.stdout",
                 "read_native.stderr", "reference.cdl", "device.lylvs", "read_native.py", "port_binding.json", "port_contract.json",
                 "reference_identity.json", "instance_names.cdl"):
        path = workdir / name
        if path.is_file() and not path.is_symlink():
            result["artifacts"][name] = {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size}
    (workdir / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("deck", "gds", "cdl", "output", "top"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--klayout", default="klayout")
    parser.add_argument("--masters", required=True, help="Self-contained standard-cell CDL appended to --cdl")
    parser.add_argument("--ground-net", dest="ground_nets", action="append", required=True)
    parser.add_argument("--port-map")
    parser.add_argument("--port-map-sha256")
    parser.add_argument("--odb-sha256")
    parser.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args()
    try:
        result = run_lvs(vars(args), Path(args.gds), Path(args.cdl), Path(args.output))
    except (OSError, ValueError) as exc:
        print(json.dumps({"schema_version": 1, "passed": False, "complete": False, "error": str(exc)}))
        return 2
    print(json.dumps(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
