"""Instrument resolver for Angel One instrument master.

Functions:
- load_instrument_master(url=None, force_download=False)
- resolve_index_tokens(indices=None)
- resolve_futures_tokens(index_name)
- resolve_option_chain_tokens(index_name)

Cache file: memory/instrument_master.json
Updates `modules.token_registry` in `memory/project_brain.json` via ProjectBrain.
"""
from pathlib import Path
import os
import requests
import json
from datetime import datetime
from typing import List, Dict, Any, Optional

from brain.memory_manager import get_memory_path, save_json, load_json
from brain.project_brain import ProjectBrain

REPO_ROOT = Path(__file__).resolve().parents[2]
MEMORY_INSTRUMENT_FILE = get_memory_path('instrument_master.json')

# Candidate URLs (try env var first)
DEFAULT_INSTRUMENT_MASTER_URL = 'https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json'


def _get_instrument_master_url():
    return os.environ.get('ANGELONE_INSTRUMENT_MASTER_URL') or DEFAULT_INSTRUMENT_MASTER_URL


def _attempt_download(url: str, timeout=30) -> Optional[Any]:
    if not url:
        return None
    try:
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            # fallback to text
            return resp.text
    except Exception:
        return None


def load_instrument_master(url: Optional[str] = None, force_download: bool = False):
    """Load instrument master: check cache first, otherwise download from configured URL.
    Returns parsed JSON (list/dict) or None on failure."""
    # Use existing cache if present
    if MEMORY_INSTRUMENT_FILE.exists() and not force_download:
        data = load_json(MEMORY_INSTRUMENT_FILE.name, default=None)
        if data is not None:
            return data

    source_url = url or _get_instrument_master_url()
    if not source_url:
        return None

    data = _attempt_download(source_url)
    if not data:
        return None

    # save as JSON if possible, else save raw text under key '_raw'
    if isinstance(data, (dict, list)):
        save_json(MEMORY_INSTRUMENT_FILE.name, data)
        return data
    else:
        try:
            parsed = json.loads(data)
            save_json(MEMORY_INSTRUMENT_FILE.name, parsed)
            return parsed
        except Exception:
            save_json(MEMORY_INSTRUMENT_FILE.name, {'_raw': data, 'fetched_at': datetime.utcnow().isoformat() + 'Z'})
            return {'_raw': data}


def _normalize_record(rec: dict) -> dict:
    # Try to map common keys to canonical names
    mapping = {}
    for k in rec.keys():
        lk = k.lower()
        if 'symbol' in lk or 'tradingsymbol' in lk or 'trad' in lk:
            mapping['symbol'] = rec[k]
        if 'token' in lk or 'instrument_token' in lk:
            mapping['token'] = rec[k]
        if 'expiry' in lk or 'expiry_dt' in lk or 'expiry_date' in lk:
            mapping['expiry'] = rec[k]
        if 'instrumenttype' in lk or 'type' == lk:
            mapping['instrument_type'] = rec[k]
        if 'segment' in lk:
            mapping['segment'] = rec[k]
        if 'name' in lk:
            mapping['name'] = rec[k]
        if 'exchange' in lk:
            mapping['exchange'] = rec[k]
        if 'instrument_type' in lk:
            mapping['instrument_type'] = rec[k]
        if 'strike' in lk:
            mapping['strike'] = rec[k]
        if 'series' in lk:
            mapping['series'] = rec[k]
    # include original
    mapping['_raw'] = rec
    return mapping


def _match_index_symbol(symbol: str, index_name: str) -> bool:
    # simple matching heuristics
    if not symbol:
        return False
    s = symbol.upper()
    iname = index_name.upper()
    # prefer prefix match
    if s.startswith(iname):
        return True
    # allow contains match, e.g., 'NIFTY50' vs 'NIFTY'
    if iname in s:
        return True
    if iname.replace(' ', '') in s.replace(' ', ''):
        return True
    return False


def resolve_index_tokens(indices: Optional[List[str]] = None, instrument_master: Optional[Any] = None) -> Dict[str, Any]:
    """Resolve tokens for given indices (defaults from project_brain)."""
    pb = ProjectBrain()
    if not indices:
        brain = pb.load_project_brain() or {}
        indices = brain.get('supported_indices', [])
    # ensure instrument_master loaded
    if instrument_master is None:
        instrument_master = load_instrument_master()
    if not instrument_master:
        return {}
    # instrument_master may be list of records or dict. Try list.
    records = instrument_master if isinstance(instrument_master, list) else instrument_master.get('data') or instrument_master.get('instruments') or []

    # prepare containers
    per_index = {idx: {'spot': [], 'futures': [], 'options': []} for idx in indices}

    # normalize records into a uniform list of rows
    normalized_rows = []
    for rec in records:
        if isinstance(rec, list):
            try:
                r = {'symbol': rec[1], 'token': rec[2], 'exchange': rec[0]}
            except Exception:
                continue
        elif isinstance(rec, dict):
            r = rec
        else:
            continue

        norm = _normalize_record(r)
        sym = (norm.get('symbol') or norm.get('name') or '').strip()
        if not sym:
            continue
        sym_u = sym.upper()
        itype = (norm.get('instrument_type') or norm.get('series') or '').upper()
        exchange = (norm.get('exchange') or '').upper()
        token = norm.get('token') or norm.get('_raw', {}).get('token')
        expiry = norm.get('expiry')

        normalized_rows.append({'symbol': sym, 'sym_u': sym_u, 'itype': itype, 'exchange': exchange, 'token': token, 'expiry': expiry})

    # classify rows per index
    for idx in indices:
        iname = idx.upper().replace(' ', '')
        for row in normalized_rows:
            sym_u = row['sym_u']
            symbol_clean = sym_u.replace(' ', '')
            itype = row['itype']
            exchange = row['exchange']
            token = row['token']
            expiry = row['expiry']
            sym = row['symbol']

            # require that the symbol relates to the index
            if not _match_index_symbol(sym_u, idx):
                continue

            # Spot detection: exchange NSE and normalized symbol equals index name (exclude derivative rows)
            if exchange == 'NSE' and symbol_clean == iname and not any(x in itype for x in ('FUT', 'OPT')):
                per_index[idx]['spot'].append({'symbol': sym, 'token': token, 'expiry': expiry, 'type': itype})
                continue

            # Futures detection
            if ('FUTIDX' in itype or 'FUT' in itype) and sym_u.startswith(idx.upper()):
                per_index[idx]['futures'].append({'symbol': sym, 'token': token, 'expiry': expiry, 'type': itype})
                continue

            # Options detection
            if ('OPTIDX' in itype or 'OPT' in itype) and sym_u.startswith(idx.upper()):
                per_index[idx]['options'].append({'symbol': sym, 'token': token, 'expiry': expiry, 'type': itype})
                continue

            # fallback: CE/PE markers
            if ' CE' in sym_u or ' PE' in sym_u or sym_u.endswith('CE') or sym_u.endswith('PE'):
                per_index[idx]['options'].append({'symbol': sym, 'token': token, 'expiry': expiry, 'type': itype})
                continue

            # otherwise consider as spot-like
            per_index[idx]['spot'].append({'symbol': sym, 'token': token, 'expiry': expiry, 'type': itype})

    # helper to parse expiry
    def _parse_date(d):
        if not d:
            return None
        for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y%m%d'):
            try:
                return datetime.strptime(d, fmt).date()
            except Exception:
                continue
        return None

    today = datetime.utcnow().date()

    # build concise token registry
    token_registry = {}
    for idx in indices:
        spot_token = None
        if per_index[idx]['spot']:
            for s in per_index[idx]['spot']:
                if s.get('token'):
                    spot_token = s['token']
                    break

        # nearest future
        nearest = None
        nearest_date = None
        for f in per_index[idx]['futures']:
            ed = _parse_date(f.get('expiry'))
            if ed and ed >= today:
                if nearest_date is None or ed < nearest_date:
                    nearest_date = ed
                    nearest = f
        futures_token = nearest.get('token') if nearest else None

        option_tokens = [o.get('token') for o in per_index[idx]['options'] if o.get('token')]

        token_registry[idx] = {
            'spot_token': spot_token,
            'futures_token': futures_token,
            'option_tokens': option_tokens,
        }

    # detect VIX
    vix_token = None
    for rec in records:
        if isinstance(rec, list):
            name = (rec[1] if len(rec) > 1 else '')
            tok = rec[2] if len(rec) > 2 else None
        elif isinstance(rec, dict):
            name = (rec.get('symbol') or rec.get('name') or '')
            tok = rec.get('token')
        else:
            continue
        if 'INDIA VIX' in name.upper() or 'VIX' == name.upper() or 'VIX' in name.upper():
            vix_token = tok
            break
    if vix_token:
        token_registry['VIX'] = {'spot_token': vix_token, 'futures_token': None, 'option_tokens': []}

    # persist concise registry
    brain = pb.load_project_brain() or {}
    modules = brain.get('modules', {})
    modules.setdefault('token_registry', {})
    modules['token_registry'].update(token_registry)
    pb.update_project_brain({'modules': modules})

    return token_registry


def resolve_futures_tokens(index_name: str, instrument_master: Optional[Any] = None) -> List[Dict[str, Any]]:
    data = resolve_index_tokens([index_name], instrument_master)
    return data.get(index_name, {}).get('futures', []) if data else []


def resolve_option_chain_tokens(index_name: str, instrument_master: Optional[Any] = None) -> List[Dict[str, Any]]:
    data = resolve_index_tokens([index_name], instrument_master)
    return data.get(index_name, {}).get('options', []) if data else []


if __name__ == '__main__':
    # CLI: load/download master, resolve tokens for indices, print summary
    source = _get_instrument_master_url()
    print('Instrument master source:', source)
    print('Cache location:', str(MEMORY_INSTRUMENT_FILE))
    print('Loading instrument master (uses cache if available)...')
    im = load_instrument_master()
    if not im:
        print('No instrument master available (no cache, download failed).')
    else:
        print('Instrument master loaded (type:', type(im).__name__ + ')')

    pb = ProjectBrain()
    brain = pb.load_project_brain() or {}
    indices = brain.get('supported_indices', [])
    print('Indices to process:', indices)
    resolved = resolve_index_tokens(indices, instrument_master=im)

    # print human-readable validation report
    print('\nRESOLVER_VALIDATION_REPORT\n')
    print('Instrument master source:', source)
    print('Cache:', str(MEMORY_INSTRUMENT_FILE))
    print('\nIndices processed:')
    for idx in indices:
        print('-', idx)

    print('\nResolved tokens:')
    total_options = 0
    for idx in indices:
        info = resolved.get(idx, {})
        spot = info.get('spot_token')
        fut = info.get('futures_token')
        opts = info.get('option_tokens') or []
        total_options += len(opts)
        print(f"{idx} spot: {spot}")
        print(f"{idx} futures: {fut}")
        print(f"{idx} option_count: {len(opts)}")
        print('')

    # VIX
    vix = resolved.get('VIX')
    if vix:
        print('VIX spot:', vix.get('spot_token'))

    print('Total option contracts detected:', total_options)
