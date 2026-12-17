"""One SQLite file holds every study's runs and evaluations.

    results/studies.sqlite
      runs   one row per run of a study: its name, the Dakota input it ran,
             the run manifest (commit, seed, tool versions), Dakota's own
             console output, the coverage report and the exit code
      evals  one row per evaluation: the design, the corners' raw metrics
             (the simulator's whole result), the response values Dakota got
             back, and a key that identifies the job

A study and its variants are rows, not folders: `moga_t3` and `moga_t11`
are two values of the `study` column. Nothing else is written to disk.

The key is a hash of (simulator, design, corners). An evaluation whose key
is already stored for the same study is not simulated again, so a study
that was interrupted is resumed by running the same command again: Dakota
replays the same seeds and every evaluation already done is answered from
here. That takes the place of Dakota's restart file.

    python3 dakota/store.py list [--db PATH]
    python3 dakota/store.py evals <study> [--db PATH]     # one JSON line per evaluation
    python3 dakota/store.py import <study> <old run folder> [--db PATH]
"""
import hashlib, json, os, sqlite3, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.environ.get('PZ_DB', os.path.join(ROOT, 'results', 'studies.sqlite'))

SCHEMA = '''
CREATE TABLE IF NOT EXISTS runs (
  run_id     INTEGER PRIMARY KEY,
  study      TEXT NOT NULL,
  started    REAL,
  finished   REAL,
  exit_code  INTEGER,
  dakota_input TEXT,
  manifest   TEXT,
  dakota_log TEXT,
  coverage   TEXT
);
CREATE TABLE IF NOT EXISTS evals (
  id         INTEGER PRIMARY KEY,
  run_id     INTEGER NOT NULL REFERENCES runs(run_id),
  study      TEXT NOT NULL,
  eval_id    INTEGER,
  key        TEXT NOT NULL,
  design     TEXT NOT NULL,
  result     TEXT,
  responses  TEXT,
  failed     INTEGER NOT NULL DEFAULT 0,
  elapsed_s  REAL,
  t          REAL
);
CREATE INDEX IF NOT EXISTS evals_study_key ON evals(study, key);
CREATE INDEX IF NOT EXISTS evals_study_eval ON evals(study, eval_id);
'''


def connect(db=None):
    """Open the store (made on first use). WAL lets a reader look at a study
    while another process is writing to it."""
    db = db or DEFAULT_DB
    os.makedirs(os.path.dirname(os.path.abspath(db)), exist_ok=True)
    con = sqlite3.connect(db, timeout=60)
    con.execute('PRAGMA journal_mode=WAL')
    con.executescript(SCHEMA)
    return con


def job_key(sim, design, corners):
    """Same simulator, design and corners -> same key (and the same result,
    since the simulations are deterministic)."""
    blob = json.dumps({'sim': sim, 'design': design, 'corners': corners}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def start_run(con, study, dakota_input, manifest):
    cur = con.execute('INSERT INTO runs (study, started, dakota_input, manifest) VALUES (?, ?, ?, ?)',
                      (study, time.time(), dakota_input, json.dumps(manifest)))
    con.commit()
    return cur.lastrowid


def finish_run(con, run_id, exit_code, dakota_log, coverage, manifest=None):
    con.execute('UPDATE runs SET finished = ?, exit_code = ?, dakota_log = ?, coverage = ? WHERE run_id = ?',
                (time.time(), exit_code, dakota_log, coverage, run_id))
    if manifest is not None:
        con.execute('UPDATE runs SET manifest = ? WHERE run_id = ?', (json.dumps(manifest), run_id))
    con.commit()


def cached(con, study, key):
    """The stored simulator result for this job, or None. A stored failure
    (no result) is not reused: it is simulated again."""
    row = con.execute('SELECT result FROM evals WHERE study = ? AND key = ? AND result IS NOT NULL '
                      'ORDER BY id DESC LIMIT 1', (study, key)).fetchone()
    return json.loads(row[0]) if row else None


def add_eval(con, run_id, study, eval_id, key, design, result, responses, failed):
    elapsed = result.get('elapsed_s') if result else None
    con.execute('INSERT INTO evals (run_id, study, eval_id, key, design, result, responses, failed, elapsed_s, t) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (run_id, study, eval_id, key, json.dumps(design), json.dumps(result) if result else None,
                 json.dumps(responses), int(failed), elapsed, time.time()))


def evals(study, db=None, run_id=None):
    """Every evaluation of a study (of one run, if run_id is given), oldest
    first, as dicts shaped like the old driver's evals.jsonl lines:
    {'eval', 'design', 'result', 'responses', 'failed', 'run_id'}."""
    con = connect(db)
    q = 'SELECT eval_id, design, result, responses, failed, run_id FROM evals WHERE study = ?'
    args = [study]
    if run_id is not None:
        q += ' AND run_id = ?'
        args.append(run_id)
    out = []
    for eid, d, r, resp, failed, rid in con.execute(q + ' ORDER BY id', args):
        out.append({'eval': eid, 'design': json.loads(d), 'result': json.loads(r) if r else None,
                    'responses': json.loads(resp) if resp else None, 'failed': bool(failed), 'run_id': rid})
    con.close()
    return out


def last_run(study, db=None):
    """The newest run of a study as a dict, or None."""
    con = connect(db)
    con.row_factory = sqlite3.Row
    row = con.execute('SELECT * FROM runs WHERE study = ? ORDER BY run_id DESC LIMIT 1', (study,)).fetchone()
    con.close()
    return dict(row) if row else None


def import_run(study, folder, db=None):
    """Bring an old run folder (dakota/run_study.sh and driver.py's output)
    into the store as one run of `study`: its evals.jsonl, its .in file, its
    run_manifest.json, and every other text file in it (Dakota's .out, .err
    and tables, preflight.txt, coverage.txt...) kept with the run's log."""
    names = sorted(os.listdir(folder))
    ins = [n for n in names if n.endswith('.in')]
    text = open(os.path.join(folder, ins[0])).read() if ins else None
    mpath = os.path.join(folder, 'run_manifest.json')
    manifest = json.load(open(mpath)) if os.path.exists(mpath) else {}
    manifest['imported_from'] = os.path.relpath(os.path.abspath(folder), ROOT)
    con = connect(db)
    run_id = start_run(con, study, text, manifest)
    n = 0
    for line in open(os.path.join(folder, 'evals.jsonl')):
        if not line.strip():
            continue
        e = json.loads(line)
        corners = [c['name'] for c in (e.get('result') or {}).get('corners', [])]
        key = job_key('piezo', e['design'], corners)   # not a live key: imported runs are not reused
        add_eval(con, run_id, study, int(str(e.get('eval') or 0).split(':')[0]), 'imported:' + key,
                 e['design'], e.get('result'), None, e.get('result') is None)
        n += 1
    log, coverage = [], None
    for name in names:
        p = os.path.join(folder, name)
        if name in ('evals.jsonl', 'run_manifest.json') or name in ins or not os.path.isfile(p):
            continue
        body = open(p, errors='replace').read()
        if name == 'coverage.txt':
            coverage = body
        log.append(f'==> {name} <==\n{body}')
    exit_code = manifest.get('exit_code', 0)
    finish_run(con, run_id, exit_code, '\n'.join(log), coverage)
    con.close()
    return run_id, n


def main():
    a = sys.argv[1:]
    db = None
    if '--db' in a:
        i = a.index('--db'); db = a[i + 1]; del a[i:i + 2]
    if not a or a[0] == 'list':
        con = connect(db)
        for study, runs, n, nf in con.execute(
                'SELECT r.study, COUNT(DISTINCT r.run_id), COUNT(e.id), SUM(e.failed) '
                'FROM runs r LEFT JOIN evals e ON e.run_id = r.run_id GROUP BY r.study ORDER BY r.study'):
            print(f'{study:24s} {runs:3d} runs {n:6d} evaluations {nf or 0:5d} failed')
    elif a[0] == 'evals':
        for e in evals(a[1], db):
            print(json.dumps(e))
    elif a[0] == 'import':
        run_id, n = import_run(a[1], a[2], db)
        print(f'imported {n} evaluations of {a[1]} as run {run_id}')
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == '__main__':
    main()
