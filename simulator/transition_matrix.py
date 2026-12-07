"""Run both shared touchscreen transition witnesses against one extracted binary."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

PROFILES = ('melodee', 'sloop', 'skiff', 'x0x', 'zaaggenz-native',
            'xenoresonator-native', 'grimoire-native', 'voxform-native', 'glossolalia-native')
EDITORS = ('chrono', 'eco')


def transition_matrix(binary: Path) -> dict:
    binary = binary.resolve()
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    modes = PROFILES + EDITORS
    profile_pairs = {(a, b) for a in PROFILES for b in PROFILES}
    editor_pairs = {(a, b) for a in modes for b in modes
                    if a != b and (a in EDITORS or b in EDITORS)}
    result = {'binary_sha256': digest, 'physical': 'NOT RUN', 'arms': {}}
    with tempfile.TemporaryDirectory(prefix='CYD transition receipts ') as temporary:
        for name, script, expected in (
            ('registry', 'touch_pair_witness.py', profile_pairs),
            ('editors', 'editor_transition_witness.py', editor_pairs),
        ):
            receipt = Path(temporary) / (name + '.json')
            subprocess.run([sys.executable, str(Path(__file__).with_name(script)),
                            str(binary), str(receipt)], check=True, timeout=180, stdout=sys.stderr)
            data = json.loads(receipt.read_text(encoding='utf-8'))
            rows = data if name == 'registry' else data['rows']
            if name == 'editors' and data['binary_sha256'] != digest:
                raise RuntimeError('Editor binary identity mismatch')
            pairs = {(row['source'], row['destination']) for row in rows}
            if len(rows) != len(expected) or pairs != expected or any(row['result'] != 'PASS' for row in rows):
                raise RuntimeError(f'Incomplete {name} transition matrix')
            result['arms'][name] = rows
    result['result'] = 'PASS'
    return result
