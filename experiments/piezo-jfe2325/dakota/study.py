"""Run one Dakota study from Python, through Dakota's own library API.

Dakota 6.16 (conda-forge, pinned in nix/) ships `dakota.environment`, a
Python module that runs Dakota inside this process:

    study = dakota.environment.study(callbacks={'piezo': fn}, input_string=text)
    study.execute()

With `interface python analysis_driver = 'piezo'` and `batch`, Dakota hands
`fn` a list of evaluations at a time (one dict each: variable values and
labels, the active set) and takes back a list of {'fns': [...]}. Here each
evaluation becomes one job (a design plus the corners to run it at), the
whole batch goes on a queue at once (dispatch.py), and the worst cases over
corners go back to Dakota. Every evaluation is written to the store
(store.py), and an evaluation already in the store for this study is not
simulated again.

Dakota runs in a temporary folder, so the files it writes on its own
(LHS_*.out, JEGA's logs) never land in the repository; its console output
is kept with the run in the store, then the folder is removed.

Response descriptors are metric names the simulator returns, optionally
suffixed _max or _min to take the worst case over corners (noise_uv_max,
vds_sat_min). A neg_ prefix negates the value, so Dakota (which minimizes)
can maximize it: neg_swing_v_max is minus the worst corner's swing.
Variable suffixes: _k is x1e3, _p is x1e-12, _log is 10**value; a
<part>_ratio variable sets <part> to the nearest buildable value to ratio x
its base part (moga.py).
"""
import json, math, os, shutil, sys, tempfile, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import dispatch, store  # noqa: E402

NOT_RUN = -1.0   # a check the sample never reached (it stopped at an earlier failure)


def load_dakota():
    """Import dakota.environment from the Dakota install at $DAKOTA_ENV.

    conda-forge puts `dakota.environment` in share/dakota/Python/dakota/,
    beside a regular `dakota` package in site-packages, so it is added to
    that package's search path rather than found through PYTHONPATH."""
    prefix = os.environ.get('DAKOTA_ENV', sys.prefix)
    import dakota
    extra = os.path.join(prefix, 'share', 'dakota', 'Python', 'dakota')
    if extra not in dakota.__path__:
        dakota.__path__.append(extra)
    import dakota.environment as env
    return env


def to_design(var, fixed=None, ratios=None, keep_temp=True):
    """Dakota's variables -> the part values the simulator takes."""
    design = dict(fixed or {})
    for k, v in var.items():
        if k.endswith('_k'):
            design[k[:-2]] = v * 1e3
        elif k.endswith('_p'):
            design[k[:-2]] = v * 1e-12
        elif k.endswith('_log'):
            design[k[:-4]] = 10 ** v
        elif keep_temp or k != 'temp':
            design[k] = v
    for name, (base, series_vals, _doc) in (ratios or {}).items():
        r = design.pop(name + '_ratio', None)
        if r is not None:
            target = r * design[base]
            design[name] = min(series_vals, key=lambda x: abs(x - target))
    return design


def aggregate(result, wanted):
    """The simulator's per-corner metrics -> one value per response
    descriptor (worst case over corners). None if the job failed."""
    per = [c['metrics'] for c in result['corners']]
    if len(per) == 1 and per[0].get('fail_check'):
        # the sample stopped at its first failed requirement: report what was
        # measured and mark the rest as not run
        def val(m, k):
            v = m.get(k)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else NOT_RUN
        return [val(per[0], n) for n in wanted]
    if not all(m.get('ok') for m in per):
        return None
    out = []
    for name in wanted:
        if name.startswith('neg_'):
            inner = name[4:]
            base = inner[:-4] if inner.endswith(('_max', '_min')) else inner
            # worst case of the positive quantity, then negated
            out.append(-min(m[base] for m in per) if inner.endswith('_max') else
                       -max(m[base] for m in per))
            continue
        if name.endswith('_max') and name[:-4] in per[0]:
            out.append(max(m[name[:-4]] for m in per))
        elif name.endswith('_min') and name[:-4] in per[0]:
            out.append(min(m[name[:-4]] for m in per))
        else:
            out.append(per[0][name])
    return out


def variables(p):
    """One evaluation's variables from Dakota's dict, by label."""
    v = {}
    for vals, labels in (('cv', 'cv_labels'), ('div', 'div_labels'), ('drv', 'drv_labels')):
        v.update(zip(p[labels], [float(x) for x in p[vals]]))
    return v


def run(name, dakota_input, sim, fail_values, corners=None, fixed=None, ratios=None, files=None,
        mode='local', workers=None, db=None, seed=11, check=True):
    """Run one study and store every evaluation under `name`.

    dakota_input  the Dakota input text; its interface block must be
                  `python analysis_driver = 'piezo'` with `batch`
    corners       list of corners to run every design at (optimization);
                  None: each evaluation is one Monte Carlo sample, and a
                  variable named temp sets its temperature
    fixed         part values added to every evaluation's design
    fail_values   the response values Dakota gets for a failed evaluation
                  (what `failure_capture recover` used to give)
    files         {name: text} written next to Dakota before it starts
                  (e.g. a seeds file the input refers to)
    Returns the run id in the store."""
    import manifest, preflight
    if check:
        rc = preflight.check(dakota_input, sim, corners=corners, name=name)
        if rc:
            raise SystemExit(f'{name}: preflight refused the run')
    con = store.connect(db)
    run_id = store.start_run(con, name, dakota_input, manifest.collect(name, dakota_input, sim, mode))
    counter = {'n': 0, 'reused': 0, 'failed': 0, 't0': time.time()}

    def say(msg):
        print(f'[{name}] {msg}', flush=True)

    with dispatch.backend(mode, workers, seed) as (q, tmp):

        def evaluate(batch):
            """Dakota's callback: a list of evaluations -> a list of responses."""
            single = isinstance(batch, dict)
            batch = [batch] if single else list(batch)
            todo, jobs = [], []
            for p in batch:
                counter['n'] += 1
                var = variables(p)
                if corners is None:          # Monte Carlo: one sample, temperature from the sample
                    design = to_design(var, fixed, ratios, keep_temp=False)
                    cs = [{'name': 'sample', 'temp': var.get('temp', 25.0), 'process': {}}]
                else:
                    design = to_design(var, fixed, ratios)
                    cs = corners
                key = store.job_key(sim, design, cs)
                job = {'id': f'{name}-{counter["n"]}-{uuid.uuid4().hex[:8]}', 'sim': sim,
                       'design': design, 'corners': cs}
                todo.append((counter['n'], p, key, job))
                hit = store.cached(con, name, key)
                if hit is not None:
                    job['cached'] = hit
                    counter['reused'] += 1
                else:
                    jobs.append(job)
            results = dispatch.run_batch(q, jobs) if jobs else {}
            out = []
            for eval_id, p, key, job in todo:
                result = job.pop('cached', None) or results.get(job['id'])
                labels = list(p['function_labels'])
                try:
                    vals = aggregate(result, labels) if result else None
                except KeyError:
                    vals = None              # a metric missing: the evaluation failed
                failed = vals is None
                if failed:
                    counter['failed'] += 1
                    vals = list(fail_values)
                store.add_eval(con, run_id, name, eval_id, key, job['design'], result,
                               dict(zip(labels, vals)), failed)
                out.append({'fns': [float(v) for v in vals]})
            con.commit()
            say(f"{counter['n']} evaluations ({counter['reused']} from the store, {counter['failed']} failed), "
                f"{time.time() - counter['t0']:.0f} s")
            return out[0] if single else out

        cwd = os.getcwd()
        work = tempfile.mkdtemp(prefix=f'dakota-{name}-')
        rc = 0
        try:
            os.chdir(work)
            for fname, text in (files or {}).items():
                open(fname, 'w').write(text)
            env = load_dakota()
            study = env.study(callbacks={'piezo': evaluate}, input_string=dakota_input)
            study.execute()
        except Exception as e:  # noqa: BLE001
            rc = 1
            say(f'Dakota stopped: {e}')
        finally:
            os.chdir(cwd)
            log = ''
            for fname in ('dakota.out', 'dakota.err'):
                p = os.path.join(work, fname)
                if os.path.exists(p) and os.path.getsize(p):
                    log += f'==> {fname} <==\n' + open(p, errors='replace').read()
            log += dispatch.logs(tmp)
            shutil.rmtree(work, ignore_errors=True)
    coverage = preflight.report_text(name, store.evals(name, db, run_id))
    print(coverage)
    store.finish_run(con, run_id, rc, log, coverage)
    con.close()
    say(f'run {run_id} stored in {db or store.DEFAULT_DB} (exit {rc})')
    if rc:
        raise SystemExit(rc)
    return run_id


def environment_block():
    """The environment block: Dakota's console output goes to dakota.out and
    dakota.err, which are kept with the run in the store. (No tabular file:
    every evaluation is in the store.)"""
    return ['environment', "  output_file = 'dakota.out'", "  error_file = 'dakota.err'"]


def interface_block(batch_size):
    """The interface block every study uses: Dakota calls evaluate() above."""
    return ['interface',
            '  python',
            "    analysis_driver = 'piezo'",
            f'  batch size = {batch_size}']
