import os
from pathlib import Path
import json

from brain.project_brain import ProjectBrain
from engine.data_layer import instrument_resolver as resolver

MEMORY_FILE = resolver.MEMORY_INSTRUMENT_FILE

# 1. Delete cache
try:
    p = Path(str(MEMORY_FILE))
    if p.exists():
        p.unlink()
except Exception as e:
    print('Warning: failed to delete cache:', e)

# 2. Clear previous registry
pb = ProjectBrain()
brain = pb.load_project_brain() or {}
modules = brain.get('modules', {})
modules['token_registry'] = {}
pb.update_project_brain({'modules': modules})

# 3. Download fresh master (force)
source = resolver._get_instrument_master_url()
print('Downloading instrument master from', source)
im = resolver.load_instrument_master(url=source, force_download=True)
if not im:
    print('Failed to download instrument master')
else:
    print('Instrument master downloaded, size:', (len(im) if hasattr(im, '__len__') else 'unknown'))

# 4. Re-run resolution
resolved = resolver.resolve_index_tokens(instrument_master=im)

# 5. Print validation report
print('\nRESOLVER_VALIDATION_REPORT\n')
print('Instrument master source:', source)
print('Cache:', str(MEMORY_FILE))

brain = pb.load_project_brain() or {}
indices = brain.get('supported_indices', [])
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

vix = resolved.get('VIX')
if vix:
    print('VIX spot:', vix.get('spot_token'))

print('Total option contracts detected:', total_options)
