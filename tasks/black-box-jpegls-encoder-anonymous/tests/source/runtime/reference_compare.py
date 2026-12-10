"""Compare every defined reference bit on the complete public output schema.

The reference defines only binary 0/1 bits; reference x/z are undefined.
Candidate x/z cannot satisfy a binary reference bit. No output is excluded.
"""
from itertools import zip_longest
from pathlib import Path

FORMAT = 'chip-defined-public-output-bit-comparison-v1'
REFERENCE_DEFINED_SYMBOLS = '01'


def _words(line, outputs, *, prefix, trusted):
    fields=line.split()
    if prefix:
        if not fields or fields.pop(0) != 'C':
            raise ValueError('reference output row requires literal C' if trusted else 'observed output prefix differs')
    if len(fields)!=len(outputs):raise ValueError('public output field count differs')
    for word,(name,width) in zip(fields,outputs.items()):
        if len(word)!=width or set(word)-set('01xz'):
            raise ValueError('invalid full-width four-state public output '+name)
    return fields


def compare_native_outputs(observed_path,gold_path,outputs,expected_samples,*,observed_prefix=False):
    """Gold has C+binary words; the native common driver emits words without C.

    Malformed trusted gold raises ValueError. Invalid/short/long candidate output
    fails the whole case. All reference rows and output ports are inspected.
    """
    if type(expected_samples)is not int or expected_samples<=0:raise ValueError('positive trusted complete sample count required')
    if not isinstance(outputs,dict) or not outputs or any(type(w)is not int or w<1 for w in outputs.values()):
        raise ValueError('explicit complete ordered public output schema required')
    first=None;gold_count=observed_count=defined_bits=0
    with Path(gold_path).open(encoding='ascii') as gold,Path(observed_path).open(encoding='ascii') as observed:
        for sample,(reference_line,candidate_line) in enumerate(zip_longest(gold,observed)):
            if reference_line is None:
                observed_count+=1
                if first is None:first={'sample':sample,'reason':'extra observed sample'}
                continue
            reference=_words(reference_line,outputs,prefix=True,trusted=True)
            gold_count+=1
            defined_bits+=sum(c in REFERENCE_DEFINED_SYMBOLS for word in reference for c in word)
            if candidate_line is None:
                if first is None:first={'sample':sample,'reason':'missing observed sample'}
                continue
            observed_count+=1
            try:candidate=_words(candidate_line,outputs,prefix=observed_prefix,trusted=False)
            except ValueError as error:
                if first is None:first={'sample':sample,'reason':str(error)}
                continue
            for name,reference_word,candidate_word in zip(outputs,reference,candidate):
                for offset,(expected,actual) in enumerate(zip(reference_word,candidate_word)):
                    if expected in REFERENCE_DEFINED_SYMBOLS and actual!=expected and first is None:
                        first={'sample':sample,'port':name,'bit':outputs[name]-1-offset,
                               'expected':expected,'actual':actual,'reason':'defined reference bit differs'}
    if gold_count!=expected_samples:raise ValueError('trusted gold does not contain the complete declared sample count')
    return {'format':FORMAT,'passed':first is None and observed_count==expected_samples,
            'expected_samples':expected_samples,'observed_samples':observed_count,
            'defined_reference_bits':defined_bits,'public_output_count':len(outputs),
            'reference_defined_symbols':REFERENCE_DEFINED_SYMBOLS,'first_mismatch':first}
