import os
import pya

out_dir = os.environ.get('NANO_OUT', '/app/out')
report = pya.ReportDatabase()
report.load(out_dir + '/drc.rdb')
print('DRC items:', report.num_items())
if report.num_items():
    for category in report.each_category():
        if category.num_items():
            print(category.name(), category.num_items())
    raise RuntimeError('GDS DRC violations')
