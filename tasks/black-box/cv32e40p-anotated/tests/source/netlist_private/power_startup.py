"""Initialize P external drivers from the existing first event before processes."""
import hashlib
import importlib.util
import json
from pathlib import Path

RULE = 'chip-power-first-event-declaration-startup-v1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    return dict(path=str(Path(path).resolve(strict=True)), sha256=sha(path))


def need(ok, message):
    if not ok:
        raise ValueError(message)


def derive(event_source, interface_path, policy_path):
    policy = json.loads(Path(policy_path).read_text())
    interface = json.loads(Path(interface_path).read_text())
    need(policy['rule'] == RULE and policy['event_source_sha256'] == sha(event_source)
         and policy['interface_sha256'] == sha(interface_path), 'startup source mismatch')
    need(policy['drivers'] == [dict(name=k, width=v) for k, v in interface['inputs'].items()],
         'startup inventory differs from ordered complete input interface')
    spec = importlib.util.spec_from_file_location('_startup_original_event_source', event_source)
    event = importlib.util.module_from_spec(spec); spec.loader.exec_module(event)
    original = event.testbench(interface)
    width = sum(interface['inputs'].values())
    # Reading the same immutable first complete event promotes the existing constructor
    # value; it never consumes, skips, delays, or replaces the ordinary replay stream.
    header = f'''function [{width - 1}:0] cp_startup_read;
string cp_path;
integer cp_fd,cp_got,cp_op;
reg [63:0] cp_tick;
reg [{width - 1}:0] cp_word;
begin
if(!$value$plusargs("INPUT=%s",cp_path))$fatal(1,"startup input absent");
cp_fd=$fopen(cp_path,"r");
if(!cp_fd)$fatal(1,"startup input open failed");
cp_got=$fscanf(cp_fd,"%d %d %h\\n",cp_op,cp_tick,cp_word);
$fclose(cp_fd);
if(cp_got!=3 || cp_op!=0 || cp_tick!=0 || (^cp_word)===1'bx)$fatal(1,"startup must equal existing binary first input at zero");
cp_startup_read=cp_word;
end
endfunction
reg [{width - 1}:0] cp_startup_word = cp_startup_read();
'''
    anchor = 'module cp_netlist_events;\n'
    need(original.count(anchor) == 1, 'original event module anchor differs')
    output = original.replace(anchor, anchor + header, 1)
    changes = []
    offset = width
    for name, bits in interface['inputs'].items():
        before = f'reg [{bits - 1}:0] {name};'
        after = before[:-1] + f' = cp_startup_word[{offset - 1}:{offset - bits}];'
        need(output.count(before) == 1, 'original external declaration differs')
        output = output.replace(before, after, 1); changes.append((before, after)); offset -= bits
    restored = output.replace(header, '', 1)
    for before, after in changes:
        restored = restored.replace(after, before, 1)
    need(restored == original, 'P startup changed original procedural events')
    return output, dict(format=RULE, event_source=ref(event_source), interface=ref(interface_path),
        policy=ref(policy_path), transform=ref(__file__),
        original_testbench_sha256=hashlib.sha256(original.encode()).hexdigest(),
        declaration_count=len(changes), initial_values='exact existing first complete D event',
        original_procedural_events_byte_identical=True, absolute_time_shift_fs=0,
        added_cycles=0, internal_state_writes=0)


def record(event_source, interface, policy, generated, receipt):
    text, proof = derive(event_source, interface, policy)
    need(Path(generated).read_text() == text, 'compiled P testbench differs from deterministic derivation')
    proof['generated_driver'] = ref(generated)
    Path(receipt).write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n')
    return proof


def verify(event_source, interface, policy, generated, receipt):
    text, expected = derive(event_source, interface, policy)
    expected['generated_driver'] = ref(generated)
    need(Path(generated).read_text() == text and json.loads(Path(receipt).read_text()) == expected,
         'P startup testbench or receipt failed independent regeneration')
    return expected


def verify_first_event(interface, execution):
    interface = json.loads(Path(interface).read_text())
    events = json.loads(Path(execution['normalized_source_events']['path']).read_text())
    need(sha(execution['normalized_source_events']['path']) == execution['normalized_source_events']['sha256']
         and sha(execution['stimulus']['path']) == execution['stimulus']['sha256'],
         'actual first event source changed')
    first = events['events'][0]
    need(first[0] == 'D' and first[1] == 0 and events['input_port_order'] == list(interface['inputs']),
         'original first D must precede samples at model time zero; future input must not be preloaded')
    word = 0
    for value, bits in zip(first[2], interface['inputs'].values()):
        need(type(value) is int and 0 <= value < 2 ** bits, 'binary original initial input required')
        word = (word << bits) | value
    with Path(execution['stimulus']['path']).open() as stream:
        fields = stream.readline().split()
    need(len(fields) == 3 and fields[:2] == ['0', '0'] and int(fields[2], 16) == word,
         'declaration-time first input differs from actual complete original first D')
    return dict(first_payload_sha256=hashlib.sha256(fields[2].encode()).hexdigest(),
                source_events_sha256=execution['normalized_source_events']['sha256'],
                stimulus_sha256=execution['stimulus']['sha256'], exact_first_D=True)
