import importlib.util,re
src=open('nussinov_strip.py').read().split("def mapped(")[0]
exec(src)
print('--- col_base closed form ---')
def cb(j):
    h=j//2
    return h*(h+1) if j%2==0 else (h+1)*(h+1)
acc=0; ok=True
for j in range(0,5000):
    ok&= cb(j)==acc; acc+=j//2+1
print('closed form ok:',ok,' words n=510:',cb(510),' bytes:',cb(510)*4,' n=1022 bytes:',cb(1022)*4)
print('--- Nussinov conformance vectors (AU,GC,GU score 1) ---')
for x,L in [('GGGAAAUCC',0),('GGGAAAUCC',3),('GCAUCUAUGC',0),('GCAUCUAUGC',3),('AAAA',0),('A',0),('ACGU',0),('GGGGAAAACCCC',3)]:
    G=golden_bif(list(x),L); print(f"{x:14} L={L}  N[0][n-1]={G[0][len(x)-1]}")
import random
r=random.Random(1); x=''.join(r.choice('ACGU') for _ in range(64)); 
print('rand64 seed1:',x,'L=3 ->',golden_bif(list(x),3)[0][63])
