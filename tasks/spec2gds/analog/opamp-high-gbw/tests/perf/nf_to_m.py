#!/usr/bin/env python3
"""Retain the existing folded-FET conversion with typed native-port lineage."""
import hashlib
import json
from pathlib import Path
import re
import sys

FET = re.compile(r'sky130_fd_pr__(n|p)fet', re.I)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def signature(rows):
    graph = []
    for row in rows:
        tokens = row.split()
        if not tokens or tokens[0].startswith(('*', '$')):
            continue
        head = tokens[0].lower()
        if head.startswith('x'):
            end = next((i for i, token in enumerate(tokens) if '=' in token or token.lower() == 'params:'), len(tokens))
            graph.append(tokens[:end])
        elif head[:1] in ('r', 'c'):
            graph.append(tokens[:3])
        elif head.startswith('.'):
            graph.append(tokens)
        else:
            graph.append(tokens)
    return hashlib.sha256(json.dumps(graph, separators=(',', ':')).encode()).hexdigest()


def convert(source, destination):
    text = re.sub(r'\n\+\s*', ' ', source.read_text())
    original = text.splitlines()
    output, changes = [], []
    for number, line in enumerate(original):
        if not line[:1].upper() == 'X' or not FET.search(line):
            output.append(line)
            continue
        tokens = line.split()
        values = {}
        for i, token in enumerate(tokens):
            if '=' in token:
                key, value = token.split('=', 1)
                values[key.lower()] = (i, value)
        if 'nf' not in values or 'w' not in values:
            output.append(line)
            continue
        try:
            nf = int(float(values['nf'][1])); width = float(values['w'][1])
        except ValueError:
            output.append(line)
            continue
        if nf <= 1:
            output.append(line)
            continue
        multiplier = 1
        if 'm' in values:
            try:
                multiplier = int(float(values['m'][1]))
            except ValueError:
                multiplier = 1
        before = list(tokens)
        tokens[values['w'][0]] = f'w={width / nf:g}'
        tokens[values['nf'][0]] = 'nf=1'
        if 'm' in values:
            tokens[values['m'][0]] = f'm={multiplier * nf}'
        else:
            tokens.append(f'm={multiplier * nf}')
        output.append(' '.join(tokens))
        changes.append({'logical_line':number + 1, 'instance':tokens[0],
                        'before_tokens':before,'after_tokens':tokens,'changed_parameter_keys':['w','nf','m']})
    before_graph, after_graph = signature(original), signature(output)
    if before_graph != after_graph:
        raise ValueError('Folded-FET conversion changed a terminal, model or directive')
    destination.write_text('\n'.join(output) + '\n')
    record = {'schema':'spec-gds-nf-to-m-typed-transform-v1','source':str(source),
        'source_sha256':sha(source),'destination':str(destination),'destination_sha256':sha(destination),
        'source_terminal_model_graph_sha256':before_graph,'destination_terminal_model_graph_sha256':after_graph,
        'terminal_node_model_graph_unchanged':True,'folded_device_changes':changes,
        'existing_conversion_formula_unchanged':True,'reference_graph_used':False}
    receipt = Path(str(destination)+'.transform.json')
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    interface = Path(str(source)+'.interface.json')
    if interface.is_file():
        proof = json.loads(interface.read_text())
        if proof['extracted_spice_sha256'] != sha(source):
            raise ValueError('Native interface proof does not bind transform input')
        derived = dict(proof)
        derived.update(extracted_spice=str(destination), extracted_spice_sha256=sha(destination),
            source_native_interface_proof=proof,
            derivation={'kind':'nf_to_m','source_interface_proof_sha256':sha(interface),
                'source_native_spice_sha256':sha(source),'transform_receipt_sha256':sha(receipt),
                'terminal_node_model_graph_unchanged':True})
        Path(str(destination)+'.interface.json').write_text(json.dumps(derived,indent=2)+'\n')
    print(f'nf_to_m: expanded {len(changes)} folded fet lines -> {destination}')
    return record


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: nf_to_m.py native.spice dut.spice')
    convert(Path(sys.argv[1]),Path(sys.argv[2]))
