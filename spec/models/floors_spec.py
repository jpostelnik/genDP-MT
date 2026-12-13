import numpy as np
src=open('pe_numerics.py').read().split("cases=[(")[0]
exec(src)
f16=np.float16
def run_spec(idx,w,R,kmax=60000):
    """Normative order: acc starts at R(s), then acc += round(w*v) in entry order. Stops when Delta==0."""
    S=len(R); D=idx.shape[1]; W=w.astype(f16); Rv=R.astype(f16); V=np.zeros(S,f16)
    for k in range(1,kmax+1):
        acc=Rv.copy()
        for d in range(D): acc=(acc+(W[:,d]*V[idx[:,d]]).astype(f16)).astype(f16)
        dl=float(np.max(np.abs((acc-V).astype(f16)))); V=acc
        if dl==0: return V.astype(np.float64),k,'delta0'
    return V.astype(np.float64),kmax,'KMAX'
for name,(idx,w,R) in [('grid32 g=0.99',gridworld(32,0.99)),('rand g=0.9',randmdp(1024,8,0.9)),('rand g=0.99',randmdp(1024,8,0.99)),('rand g=0.999',randmdp(1024,8,0.999))]:
    Vs=exact(idx,w,R); sc=np.max(np.abs(Vs)); V,k,st=run_spec(idx,w,R)
    print(f"{name:15} sweeps={k:6d} {st} floor={np.max(np.abs(V-Vs))/sc:.2e}")
cnt=0;mx=0
for seed in range(30):
    for g in (0.9,0.99,0.999):
        idx,w,R=randmdp(256,6,g,seed); V,k,st=run_spec(idx,w,R,30000); cnt+= st=='KMAX'; mx=max(mx,k)
print('90 runs: never delta0 =',cnt,'max sweeps',mx)
idx,w,R=randmdp(256,8,0.999,3); R=np.full(256,100.0)
Wf=w.astype(f16); Rv=R.astype(f16); V=np.zeros(256,f16)
with np.errstate(all='ignore'):
    for k in range(1,60000):
        acc=Rv.copy()
        for d in range(8): acc=(acc+(Wf[:,d]*V[idx[:,d]]).astype(f16)).astype(f16)
        V=acc
        if not np.all(np.isfinite(V.astype(np.float32))): print('overflow at sweep',k); break
