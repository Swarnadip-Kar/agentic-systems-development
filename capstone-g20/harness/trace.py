import json
import os

class TraceWriter:
    def __init__(self, filepath):
        self.filepath = filepath
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

    def write_record(self, run=None, case=None, variant=None, step=None, event=None):
        record = {}
        if run is not None:
            record['run'] = run
        if case is not None:
            record['case'] = case
        if variant is not None:
            record['variant'] = variant
        if step is not None:
            record['step'] = step
        if event is not None:
            record['event'] = event

        with open(self.filepath, 'a') as f:
            f.write(json.dumps(record) + '\n')

class TraceReader:
    def __init__(self, filepath):
        self.filepath = filepath

    def read_records(self):
        with open(self.filepath, 'r') as f:
            for line in f:
                yield json.loads(line.strip())
