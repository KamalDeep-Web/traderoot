import sys
sys.path.insert(0, r'D:/P. Dict/Mrket/Trade')
from scripts.build_code_index import search_code
import json

try:
    res = search_code('build index', k=1)
    print('OK', json.dumps(res[:1], indent=2))
except Exception as e:
    print('ERROR', str(e))
