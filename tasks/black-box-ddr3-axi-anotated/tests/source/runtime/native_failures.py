"""Recognize diagnosed frontend rejection without hiding abnormal native exits."""
from pathlib import Path
import json,re
def diagnosed_frontend_rejection(log):
    log=Path(log);receipt=Path(str(log)+'.runtime.json')
    if not log.is_file()or not receipt.is_file():return False
    actual=json.loads(receipt.read_text());code=actual.get('exit_code')
    return (type(code)is int and code==1 and actual.get('timed_out')is False
            and actual.get('owned_process_tree_reaped')is True and actual.get('cleanup_errors')==[]
            and re.search(r'^ERROR:',log.read_text(errors='replace'),re.MULTILINE)is not None)
