import json
p='memory/project_brain.json'
with open(p,'r',encoding='utf-8') as f:
    data=json.load(f)
tr=data.get('modules',{}).get('token_registry',{})
out={}
for k,v in tr.items():
    out[k]={'spot_token':v.get('spot_token'),'futures_token':v.get('futures_token'),'option_tokens_count':len(v.get('option_tokens',[]))}
print(json.dumps({'token_registry_summary':out},indent=2))
