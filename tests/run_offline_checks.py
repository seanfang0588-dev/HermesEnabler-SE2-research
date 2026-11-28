"""Run diagnostic integration and existing pure-data regression tests on macOS."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
               cwd=root, check=True)
with tempfile.TemporaryDirectory(prefix='bq-recovery-offline-') as tmp:
    binary = Path(tmp) / 'recovery-tests'
    subprocess.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    str(root / 'tests/BQRecoveryValidationTests.c'), '-o', str(binary)],
                   check=True)
    subprocess.run([str(binary)], check=True)
print('PASS: 8 query diagnostic tests, existing layout checks, and C recovery checks.')
