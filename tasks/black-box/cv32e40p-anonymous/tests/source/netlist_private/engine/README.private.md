# Fixed-library netlist verification

`netlist_intake.py` checks the submitted netlist against the port and cell contracts in the trusted configuration. An accepted result records paths and SHA-256 digests for the emitted functional and physical views.

    python3 -B netlist_intake.py --config TRUSTED.json --source-root SUBMISSION --file SUBMISSION/design.v --work INTAKE_WORK --result INTAKE.json

The functional view preserves explicit flip-flop initialization. The physical view supplies the mapped graph for area and timing measurement. After all functional cases pass, run the area and timing measurement against the accepted intake record.

    python3 -B direct_ad.py --config TRUSTED.json --intake INTAKE.json --work AD_WORK --result AD.json
