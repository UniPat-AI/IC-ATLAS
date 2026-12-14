"""Bind immutable native X/R/C topology through safe SPICE node symbols.

Physical ports may be a proven native quotient. Same-net omitted ports share
one ammeter; their individual branch currents are not identifiable. The common
namespace helper audits exact ordered terminals, models, parameters and R/C.
"""
import hashlib
from pathlib import Path
import sys

from gds_interface import bind_gds_netlist as original_bind, audit_control  # noqa: F401


def bind_gds_netlist(source, destination, ports, *, instance_path, wrapper='sgds_interface',
                     interface_mapping=None, forbidden_nodes=(), zero_node_proof=None):
    source, destination = Path(source), Path(destination)
    ports = list(ports)
    if interface_mapping is None:
        exported = list(ports)
        physical_to_exported = dict(zip(ports, ports))
    else:
        if (interface_mapping['schema'] != 'ams.spec-gds.native-interface-map.v1'
                or set(interface_mapping['declared_ports']) != set(ports)
                or interface_mapping['extracted_spice_sha256'] != hashlib.sha256(source.read_bytes()).hexdigest()):
            raise ValueError('Interface quotient does not bind this actual native extraction')
        exported = list(interface_mapping['exported_ports'])
        physical_to_exported = dict(interface_mapping['physical_to_exported'])
        if (set(physical_to_exported) != set(ports)
                or set(physical_to_exported.values()) != set(exported)):
            raise ValueError('Incomplete physical-to-exported interface proof')
    probe = destination.with_suffix('.unshielded.spice')
    metadata = original_bind(source, probe, exported, instance_path=instance_path, wrapper=wrapper)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from physical_checks.spice_namespace import namespace_native_spice
    simulation_copy = destination.with_suffix('.interface_source.spice')
    namespace = namespace_native_spice(source, simulation_copy,
                                      expected_ports=metadata['extracted_port_order'],
                                      namespace='sgds', forbidden_nodes=forbidden_nodes,
                                      zero_node_proof=zero_node_proof)
    formal_map = namespace['formal_map']
    binding = original_bind(simulation_copy, destination, [formal_map[p] for p in exported],
                            instance_path=instance_path, wrapper=wrapper)
    for channel, representative in zip(binding['channels'], exported):
        covered = [p for p in ports if physical_to_exported[p] == representative]
        channel.update(port='+'.join(covered), covered_ports=covered,
                       exported_port=representative,
                       individual_alias_currents_identifiable=len(covered) == 1)
    binding.update(schema='ams.spec-gds.port-meter-interface.v2',
                   input_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                   native_top=metadata['native_top'], public_port_order=ports,
                   wrapper_port_order=exported,
                   native_exported_port_order=metadata['extracted_port_order'],
                   physical_to_exported=physical_to_exported,
                   physical_to_spice_formal={p: formal_map[physical_to_exported[p]] for p in ports},
                   native_interface_proof=interface_mapping,
                   simulation_formal_copy_sha256=hashlib.sha256(simulation_copy.read_bytes()).hexdigest(),
                   native_node_to_spice_symbol=namespace['node_map_casefold'],
                   namespace=namespace, SPICE_node_symbols_namespaced=True,
                   GDS_geometry_or_labels_changed=False, internal_nodes_renamed=True,
                   actual_source_unchanged=True)
    return binding
