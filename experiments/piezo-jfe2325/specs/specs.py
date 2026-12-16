"""The one list of requirements (specs.json) and how a measured value is judged.

Every sim, the Dakota driver and the preflight gate read limits from here, so
a limit lives in exactly one place. A limit is only ever filled in from the
user's own words; until then it is None and the preflight gate blocks runs
that need it. 'proposed' values are suggestions shown in reports, never used
to pass or fail anything.
"""
import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get('PZ_SPECS', os.path.join(HERE, 'specs.json'))

# which kinds of measurement each simulator produces
SIM_KINDS = {'v4': {'design', 'perf'}, 'v4stab': {'design', 'stab'}, 'v4full': {'design', 'perf', 'stab'}}


def load(path=PATH):
    return json.load(open(path))['specs']


def conditions(path=PATH):
    """Test conditions shared by several specs; any with 'pending' questions block runs."""
    return json.load(open(path)).get('conditions', {})


def judge(spec, value):
    """'pass', 'fail', 'no_limit' or 'missing' for one measured value."""
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return 'missing'
    lim = spec['limit']
    if lim is None:
        return 'no_limit'
    s = spec['sense']
    if s == 'min':
        return 'pass' if value >= lim else 'fail'
    if s == 'max':
        return 'pass' if value <= lim else 'fail'
    return 'pass' if abs(value - lim) < 1e-9 * max(1.0, abs(lim)) else 'fail'


def first_fail(m, kinds, specs=None, missing_fails=True):
    """First spec of the given kinds (in file order) that the metrics m fail,
    as (spec id, metric, value), else None. A spec with no limit never fails
    here: the preflight gate stops runs that need it before they start."""
    for sp in specs or load():
        if not set(sp['sims']) & set(kinds):
            continue
        v = m.get(sp['metric'])
        j = judge(sp, v)
        if j == 'fail' or (j == 'missing' and missing_fails and sp['limit'] is not None):
            return sp['id'], sp['metric'], v
    return None


def evaluate(m, specs=None):
    """{spec id: judgement} for every spec whose metric is in m (or 'not_run')."""
    out = {}
    for sp in specs or load():
        out[sp['id']] = judge(sp, m[sp['metric']]) if sp['metric'] in m else 'not_run'
    return out
