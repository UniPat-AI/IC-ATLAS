"""Private, bijective pin-name adapter around the unchanged native backend."""
import json
from output_qualification import qualify_outputs
from pathlib import Path
RECORD=json.loads(Path(__file__).with_name('pin-aliases.json').read_text())
INTERFACE=RECORD['interface']
PUBLIC_TO_LEGACY=RECORD['public_to_legacy']
LEGACY_TO_PUBLIC=RECORD['legacy_to_public']

class AliasSimulation:
    def __init__(self,engine):
        self.engine=engine
    def __getattr__(self,name):
        return getattr(self.engine,name)
    def __setattr__(self,name,value):
        if name == "engine":
            object.__setattr__(self,name,value)
        else:
            setattr(self.engine,name,value)
    @property
    def snapshot(self):
        return self.convert(self.engine.snapshot)
    @staticmethod
    def validate_initial(pins):
        if not isinstance(pins,dict) or set(pins)!=set(INTERFACE['inputs']):
            raise ValueError('initial_pins must give every public input an explicit four-state value: '+', '.join(INTERFACE['inputs']))
        return AliasSimulation.validate_public(pins)
    @staticmethod
    def validate_public(pins):
        if not isinstance(pins,dict):
            raise ValueError('pins must be an object')
        values={}
        for name,value in pins.items():
            if name not in INTERFACE['inputs']:
                raise ValueError('only public input pins may be driven')
            width=INTERFACE['inputs'][name]
            if type(value) is int and 0<=value<1<<width:
                bits=format(value,'0%db'%width)
            elif isinstance(value,str) and len(value)==width and not(set(value.lower())-set('01xz')):
                bits=value.lower()
            else:
                raise ValueError('input must be a fitting integer or full-width string of 0/1/x/z')
            values[PUBLIC_TO_LEGACY[name]]=bits
        return values
    @staticmethod
    def convert(snapshot):
        return {**snapshot,'outputs':qualify_outputs({LEGACY_TO_PUBLIC[name]:value for name,value in snapshot['outputs'].items()})}
    def validate_pins(self,pins):
        return self.validate_public(pins)
    def drive(self,pins):
        return self.convert(self.engine.drive(self.validate_public(pins)))
    def advance_fs(self,fs):
        return self.convert(self.engine.advance_fs(fs))
    def read(self):
        return self.convert(self.engine.read())
    def close(self):
        return self.engine.close()
