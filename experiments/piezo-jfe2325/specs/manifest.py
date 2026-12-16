#!/usr/bin/env python3
"""Write or finish run_manifest.json for one Dakota run: which code (git
commit, and whether the tree had uncommitted changes), which study file and
seed, which tool versions, which version of SPEC.md, and when it ran.

    python3 specs/manifest.py start <study.in> <sim> <mode>
    python3 specs/manifest.py end <exit code>
Run from inside the run directory.
"""
import datetime, hashlib, json, os, platform, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = 'run_manifest.json'


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=20, cwd=ROOT).stdout.strip()
    except Exception:
        return ''


def sha(path):
    try:
        return hashlib.sha256(open(path, 'rb').read()).hexdigest()
    except OSError:
        return None


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def start(study, sim, mode):
    text = open(study).read()
    seed = re.search(r'\bseed\s*=\s*(\d+)', text)
    dakota = os.environ.get('DAKOTA', 'dakota')
    m = {
        'study': os.path.basename(study), 'study_sha256': sha(study),
        'seed': int(seed.group(1)) if seed else None,
        'sim': sim, 'mode': mode,
        'git_commit': sh('git rev-parse HEAD') or None,
        'git_dirty': bool(sh('git status --porcelain')) if sh('git rev-parse HEAD') else None,
        'spec_file': 'SPEC.md', 'spec_sha256': sha(os.path.join(ROOT, 'SPEC.md')),
        'spec_commit': sh('git log -1 --format=%H -- SPEC.md') or None,
        'versions': {
            'dakota': (sh(f'{dakota} -v') or '').splitlines()[0:1],
            'ngspice': [l for l in sh('ngspice -v').splitlines() if 'ngspice' in l.lower()][:1],
            'python': platform.python_version(),
            'numpy': sh(f'{sys.executable} -c "import numpy;print(numpy.__version__)"'),
        },
        'host': platform.node(), 'started': now(),
    }
    json.dump(m, open(OUT, 'w'), indent=1)


def end(rc):
    m = json.load(open(OUT)) if os.path.exists(OUT) else {}
    m['finished'] = now()
    m['exit_code'] = int(rc)
    if os.path.exists('evals.jsonl'):
        m['evals'] = sum(1 for _ in open('evals.jsonl'))
    json.dump(m, open(OUT, 'w'), indent=1)


if __name__ == '__main__':
    if sys.argv[1] == 'start':
        start(*sys.argv[2:5])
    else:
        end(sys.argv[2])
