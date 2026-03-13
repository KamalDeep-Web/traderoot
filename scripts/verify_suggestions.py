import json
from collections import defaultdict

path = "./logs/trades.jsonl"
required = [
    'suggestion_id', 'symbol', 'side', 'entry_price', 'stop_loss', 'target_price',
    'risk_reward_ratio', 'strategy_confidence', 'strategy_name', 'timestamp', 'valid_until', 'suggestion_state'
]

c = defaultdict(int)
missing_examples = []
max_examples = 5
try:
    with open(path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                c['invalid_json_lines'] += 1
                continue
            et = d.get('_type') or d.get('event_type') or 'Unknown'
            c[f'type::{et}'] += 1
            if et == 'TradeSuggestionEvent':
                c['suggestions'] += 1
                miss = []
                for fld in required:
                    if fld not in d or d.get(fld) in (None, '', []):
                        miss.append(fld)
                if miss:
                    c['suggestions_with_missing_fields'] += 1
                    if len(missing_examples) < max_examples:
                        missing_examples.append({'line_no': i+1, 'missing': miss, 'record': d})
            elif et == 'MissedTradeEvent':
                c['missed'] += 1
            elif et == 'FillEvent':
                c['executed'] += 1
except FileNotFoundError:
    print(f'Log file not found: {path}')
    raise SystemExit(1)

print('Verification summary:')
print('  Suggestions:', c.get('suggestions',0))
print('  Missed trades:', c.get('missed',0))
print('  Executed (fills):', c.get('executed',0))
print('  Suggestions with missing required fields:', c.get('suggestions_with_missing_fields',0))
print('  Invalid JSON lines:', c.get('invalid_json_lines',0))

if missing_examples:
    print('\nExamples of suggestions missing fields:')
    for ex in missing_examples:
        print(f"- Line {ex['line_no']}: missing={ex['missing']}")
        # print limited payload keys
        keys = list(ex['record'].keys())[:20]
        preview = {k: ex['record'][k] for k in keys}
        print('  preview keys:', list(preview.keys()))

print('\nDone')
