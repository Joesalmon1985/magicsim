import json,zlib,collections
S='./'
X=json.load(open(S+'sight-new1.json',encoding='utf-8')); M=json.load(open('../CommanderAILab-rounds/runs/tr-s01/manifest.json',encoding='utf-8'))
deal={}
for r in('tr-r25','tr-s01'):
    for c in json.load(open(f'../CommanderAILab-rounds/runs/{r}/manifest.json',encoding='utf-8'))['cells']: deal[r,c['id']]=c['game_seed']
out=[]
for x in X:
    s=deal[x['round'],x['cell']]; half='open' if zlib.crc32(str(s).encode())%2==0 else 'closed'; out.append(dict(round=x['round'],cell=x['cell'],name=x['name'],half=half,before=x['sees']))
print(collections.Counter((o['half'],o['before']) for o in out)); print(collections.Counter((o['half'],o['name']) for o in out if o['before'] in('nothing','loop set-up')))
json.dump(out,open('../CommanderAILab-v11/docs/architecture-review/rca/missed-wins-split.json','w'),indent=0)
