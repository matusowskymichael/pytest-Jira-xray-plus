"""Run the current independent-case regression against the selected source tree.

The historical 0.x shared-key/comment reproduction remains in Git history.
"""

import os
import subprocess
import sys
from pathlib import Path

source = Path(sys.argv[1]).resolve()
env = {key: value for key, value in os.environ.items() if not key.startswith(('XRAY_', 'PYTEST_'))}
env['PYTHONPATH'] = str(source)
result = subprocess.run([sys.executable, str(Path(__file__).with_name('validate_offline.py')), str(source)], env=env)
raise SystemExit(result.returncode)
