"""Audited projections. Full F identity always uses the unmodified five fields."""
import copy, re
from decimal import Decimal, InvalidOperation
from .common import digest, conjunction

ALIASES = {'Network.Netem': 'netem', 'Network.Bandwidth': 'bandwidth', 'Network.Delay': 'delay'}

def duration_ms(v):
    if isinstance(v, (int, float)): return float(v)
    if not isinstance(v, str): return None
    m = re.fullmatch(r'([+-]?[0-9]+(?:\.[0-9]+)?)(ms|s|us|ns)', v)
    if not m: return None
    return float(Decimal(m[1]) * {'ms': Decimal(1), 's': Decimal(1000), 'us': Decimal('.001'), 'ns': Decimal('.000001')}[m[2]])

def number(v):
    try: return float(Decimal(str(v))) if not isinstance(v, bool) else None
    except (ValueError, InvalidOperation): return None

def bindings(f):
    """Same-member correlation: never zip unrelated identity arrays or flatten Time."""
    t = f.get('T', {}); out = []
    def add(x, role, parent=None):
        parent = parent or {}; y = dict(parent); y.update(x)
        ident = dict(role=role, namespace=y.get('namespace'), pod_uid=y.get('pod_uid', y.get('uid')),
                     pod=y.get('pod', y.get('pod_name')), container=y.get('container', y.get('container_name', y.get('name') if role == 'source' else None)),
                     cid=y.get('cid'), node=y.get('node'), node_uid=y.get('node_uid'),
                     netns=y.get('netns'), mntns=y.get('mntns'), pins=[])
        # 'name' means container only inside the explicit containers array.
        for pin in t.get('runtime_process_pins', []):
            if ident['cid'] and pin.get('cid') == ident['cid']: ident['pins'].append(copy.deepcopy(pin))
        if y.get('runtime_pin'): ident['pins'].append(copy.deepcopy(y['runtime_pin']))
        out.append(ident)
    if isinstance(t.get('source'), dict):
        add(t['source'], 'source')
        if isinstance(t.get('peer'), dict): add(t['peer'], 'peer')
    elif isinstance(t.get('containers'), list):
        for c in t['containers']:
            add(dict(c, container=c.get('container', c.get('container_name', c.get('name')))), 'source', {k:v for k,v in t.items() if k != 'containers'})
    elif isinstance(t.get('members'), list):
        for c in t['members']: add(c, 'source')
    elif isinstance(t, dict): add(t, 'source')
    return out

def attach_topology(bs, topology):
    pods = {p['pod_uid']: p for p in topology.get('pods', [])}; known_services = {s['name'] for s in topology.get('services', [])}
    for b in bs:
        p = pods.get(b['pod_uid']); b['services'] = []; b['service_basis'] = 'UNKNOWN'
        if p:
            for s in topology.get('services', []):
                sel = s.get('selector')
                if sel and all(p.get('labels', {}).get(k) == v for k, v in sel.items()): b['services'].append(s['name'])
            b['service_basis'] = 'EXACT_HISTORICAL_POD_UID_IN_CACHED_TOPOLOGY'
        elif b.get('container') in known_services:
            b['services'] = [b['container']]; b['service_basis'] = 'DECLARED_COMPONENT_NAME_ONLY_NOT_CURRENT_MEMBERSHIP'
        if not p: b['cached_generation_match'] = 'FALSE' if b['pod_uid'] else 'UNKNOWN'
        elif not b['cid'] or not b['container']: b['cached_generation_match'] = 'UNKNOWN'
        else:
            b['cached_generation_match'] = 'TRUE' if any(c.get('name') == b['container'] and c.get('cid') == b['cid'] for c in p.get('containers', [])) else 'FALSE'
        b['fresh_runtime_admission'] = 'UNKNOWN'  # A cached snapshot never authorizes injection.
    return bs

def project(f, topology):
    t, p, w = f.get('T', {}), f.get('P', {}), f.get('W', {})
    bs = attach_topology(bindings(f), topology)
    src = [b for b in bs if b['role'] == 'source']; peers = [b for b in bs if b['role'] == 'peer']
    result = dict(action=ALIASES.get(f.get('A'), f.get('A')), F_content_key=digest(f),
                  W_key=digest(w), D_key=digest(f.get('D')), target_members=bs,
                  source_services=sorted({s for b in src for s in b['services']}),
                  peer_services=sorted({s for b in peers for s in b['services']}),
                  direction=t.get('direction'), address_kind=t.get('address_kind'),
                  protocol=t.get('protocol'), cached_generation_match=conjunction(b['cached_generation_match'] for b in bs),
                  fresh_runtime_admission='UNKNOWN')
    # Scalar fields are available only for a genuinely single member. Multi-target
    # queries use target_member or exact target_members; no first-container shortcut.
    for role, group in [('source', src), ('peer', peers)]:
        if len(group) == 1:
            for k in ['pod_uid', 'cid', 'container', 'namespace', 'node', 'netns', 'mntns']:
                result[role + '_' + k] = group[0].get(k)
            if len(group[0]['services']) == 1: result[role + '_service'] = group[0]['services'][0]
    a = result['action']
    if a in ['netem', 'delay', 'loss', 'corrupt', 'duplicate', 'bandwidth']:
        delay = p.get('delay', {}); loss = p.get('loss', {}); bw = p.get('bandwidth', {})
        result['delay_ms'] = duration_ms(delay.get('latency')) if isinstance(delay, dict) else None
        result['loss_percent'] = number(loss.get('loss')) if isinstance(loss, dict) else number(loss)
        rate = bw.get('rate') if isinstance(bw, dict) else None
        result['rate_mbit'] = number(rate[:-4]) if isinstance(rate, str) and rate.endswith('mbit') else None
        if a=='netem' and isinstance(f.get('P'),dict):
            # Netem optional sub-actions: a complete declaration with no loss
            # configuration does not denote an unknown loss dose. It denotes no
            # selected loss sub-action. Malformed *present* values stay UNKNOWN.
            result['known_absent_parameters']=[k for k,node in [('delay_ms','delay'),('loss_percent','loss')] if node not in p]
    if a == 'HTTP.Delay':
        result.update(delay_ms=number(p.get('delay_ms')), port=p.get('port'), method=p.get('method'), path=p.get('path'), phase=p.get('target'))
    if a == 'DNS.Error':
        ps = p.get('patterns'); result['rule_qname'] = ps[0] if isinstance(ps, list) and len(ps) == 1 else None
        result['query_qname'] = w.get('qname')
    if a == 'TimeOffset':
        result['offset_ms'] = duration_ms(p.get('timeOffset')); result['clockIds'] = p.get('clockIds')
    if a in ['IO.Delay', 'IOChaos.latency', 'IOChaos.fault', 'IOChaos.attrOverride', 'IOChaos.mistake']:
        result.update(io_operation=w.get('operation'), read_mode=w.get('read_mode'),
                      file_path=t.get('file_path', t.get('io', {}).get('application_path')), delay_ms=number(p.get('delay_ms')))
    return result
