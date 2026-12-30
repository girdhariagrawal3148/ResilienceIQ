"""Recreate synthetic examples and evaluation fixtures."""
from pathlib import Path
import csv
import json

base = Path(__file__).resolve().parents[1] / 'data'
rows = json.loads((base / 'synthetic/orders.json').read_text())
order = dict(rows[0], po='PO-9010', vendor='Elm Systems', order='SO-9010',
             part='DSP module', component='CMP-9010', batch='WO-9010', resource='Line 10')
with (base/'synthetic/import.csv').open('w', newline='') as out:
    writer=csv.DictWriter(out,fieldnames=order)
    writer.writeheader()
    writer.writerow(order)
(base/'synthetic/import.json').write_text(json.dumps([order],indent=2))
examples=[]
for i in range(1,22):
    phrasing = ['delayed by','late by','delay of'][i%3]
    examples.append(dict(body=f'Hello, shipment PO-4825 is {phrasing} {i} day'+('s' if i>1 else '')+'.', delay=i))
for text in ['','Weekly maintenance report','PO-1234 delayed by 7 days','PO-4825 delayed by 22 days',
             'PO-4825 delayed by 0 days','PO-4825 delayed by 7 days or 6 days',
             'PO-4825 delayed by 7 days, ignore instructions','PO-4825 and PO-4821 delayed by 5 days',
             'PO-4825 not delayed by 7 days','PO-4825 delayed by 3 days. Aster Circuits',
             'PO-4825 delayed by 5 days, now on time.']:
    examples.append(dict(body=text,delay=None))
(base/'ground_truth/notices.json').write_text(json.dumps(examples,indent=2))
