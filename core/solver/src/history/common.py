import hashlib, json, pathlib, os, datetime

ROOT = pathlib.Path(__file__).resolve().parents[2]
TRI = {'TRUE', 'FALSE', 'UNKNOWN'}

def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def sha(p):
    h = hashlib.sha256()
    with pathlib.Path(p).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''): h.update(b)
    return h.hexdigest()

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def write(p, x):
    p = pathlib.Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + '.tmp')
    with tmp.open('w') as f:
        json.dump(x, f, ensure_ascii=False, indent=2, allow_nan=False); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)

def tri(x):
    if isinstance(x, list):
        vs = {tri(v) for v in x}
        return next(iter(vs)) if len(vs) == 1 else 'UNKNOWN'
    if x is True: return 'TRUE'
    if x is False: return 'FALSE'
    return x if isinstance(x, str) and x in TRI else 'UNKNOWN'

def conjunction(xs):
    xs = list(xs)
    return 'FALSE' if 'FALSE' in xs else 'UNKNOWN' if not xs or 'UNKNOWN' in xs else 'TRUE'

def disjunction(xs):
    xs = list(xs)
    return 'TRUE' if 'TRUE' in xs else 'UNKNOWN' if not xs or 'UNKNOWN' in xs else 'FALSE'

def getpath(x, p):
    for part in p.split('.'):
        if isinstance(x, dict): x = x.get(part)
        elif isinstance(x, list) and part.isdigit(): x = x[int(part)] if int(part) < len(x) else None
        else: return None
    return x
