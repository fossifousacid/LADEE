"""What one study run used: which code (git commit, and whether the tree had
uncommitted changes), which Dakota input and seed, which tool versions, which
version of SPEC.md, and when it started. dakota/study.py stores it with the
run in the store; `python3 dakota/store.py list` shows it.
"""
import datetime, hashlib, os, platform, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sh(cmd, env=None):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=20, cwd=ROOT, env=env).stdout.strip()
    except Exception:
        return ''


def sha(path):
    try:
        return hashlib.sha256(open(path, 'rb').read()).hexdigest()
    except OSError:
        return None


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def dakota_exe():
    """The Dakota binary: $DAKOTA, else $DAKOTA_ENV/bin/dakota, else dakota on PATH."""
    if os.environ.get('DAKOTA'):
        return os.environ['DAKOTA']
    if os.environ.get('DAKOTA_ENV'):
        return os.path.join(os.environ['DAKOTA_ENV'], 'bin', 'dakota')
    return 'dakota'


def collect(name, text, sim, mode):
    """The manifest of a run of study `name` with Dakota input `text`."""
    seed = re.search(r'\bseed\s*=\s*(\d+)', text)
    sys.path.insert(0, os.path.join(ROOT, 'dakota'))
    import dispatch
    sim_py, sim_env = dispatch.sim_python(), dispatch.sim_env()   # the simulator's interpreter, not Dakota's
    commit = sh('git rev-parse HEAD')
    return {
        'study': name, 'study_sha256': hashlib.sha256(text.encode()).hexdigest(),
        'seed': int(seed.group(1)) if seed else None,
        'sim': sim, 'mode': mode,
        'git_commit': commit or None,
        'git_dirty': bool(sh('git status --porcelain')) if commit else None,
        'spec_file': 'SPEC.md', 'spec_sha256': sha(os.path.join(ROOT, 'SPEC.md')),
        'spec_commit': sh('git log -1 --format=%H -- SPEC.md') or None,
        'versions': {
            'dakota': (sh(f'{dakota_exe()} -v') or '').splitlines()[0:1],
            'ngspice': [l for l in sh('ngspice -v').splitlines() if 'ngspice' in l.lower()][:1],
            'python': sh(f'{sim_py} -c "import platform;print(platform.python_version())"', sim_env),
            'numpy': sh(f'{sim_py} -c "import numpy;print(numpy.__version__)"', sim_env),
        },
        'host': platform.node(), 'started': now(),
    }
