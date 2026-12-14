"""Pure public-pin shell for the private fixed-cell model."""
import re


def render(interface):
    seen = set()
    for group in ('inputs', 'outputs'):
        assert isinstance(interface[group], dict) and interface[group]
        for pin, width in interface[group].items():
            assert re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', pin) and pin not in seen
            assert type(width) is int and width > 0
            seen.add(pin)
    width = sum(interface['inputs'].values())
    lines = ['`timescale 1fs/1fs', 'module public_pin_model;',
             'integer got,op; time tick,cursor; event settled;',
             f'reg [{width-1}:0] payload;',
             f'function automatic [{width-1}:0] initial_word;',
             f'reg [{width-1}:0] word;', 'begin',
             'if(!$value$plusargs("PUBLIC_INITIAL_WORD=%b",word)) $fatal(1,"initial public word absent");',
             'initial_word=word; end endfunction']
    shift = width
    for pin, bits in interface['inputs'].items():
        shift -= bits
        lines.append(f'reg [{bits-1}:0] {pin} = (initial_word() >> {shift});')
    for pin, bits in interface['outputs'].items():
        lines.append(f'wire [{bits-1}:0] {pin};')
    pins = [*interface['inputs'], *interface['outputs']]
    sample = ('$display("CPROBE -15 %0d ' + ' '.join('%b' for _ in interface['outputs']) +
              '",cursor,' + ','.join(interface['outputs']) + '); $fflush();')
    lines += ['dut model(' + ','.join('.'+pin+'('+pin+')' for pin in pins) + ');',
              'initial begin cursor=0;',
              '$chip_power_settle(settled); @settled;', sample,
              'forever begin', 'got=$fscanf(32\'h80000000,"%d %d %b",op,tick,payload);',
              'if(got==-1) $finish;', 'if(got!=3) $fatal(1,"invalid public operation");',
              'if(tick<cursor) $fatal(1,"backward time");',
              'if(tick>cursor) #(tick-cursor); cursor=tick;',
              'if(op==0) begin', '{'+','.join(interface['inputs'])+'}=payload;',
              'end else if(op!=1 && op!=2) $fatal(1,"unknown public operation");',
              '$chip_power_settle(settled); @settled;', sample,
              'end end endmodule', '']
    return '\n'.join(lines)
