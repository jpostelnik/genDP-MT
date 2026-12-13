import numpy as np, importlib.util, sys
spec=importlib.util.spec_from_file_location('m','pe_numerics.py')
src=open('pe_numerics.py').read().split("cases=[(")[0]
exec(src)
f16=np.float16
def floor_run(mode,idx,w,R,kmax=60000):
    """theta=0: run until the iterate stops changing (or repeats), to expose the precision floor."""
    V,k,st=run(mode,idx,w,R,1e-12,kmax)
    return V,k,st
def tb(g): return 1/(1-g) if g<1 else float('inf')
print(f"{'case':18}{'mode':10}{'sweeps':>7} {'stop':>9} {'floor.err':>10}")
for name,(idx,w,R) in [('grid32 g=0.99',gridworld(32,0.99)),('rand1024 g=0.9',randmdp(1024,8,0.9)),
                       ('rand1024 g=0.99',randmdp(1024,8,0.99)),('rand1024 g=0.999',randmdp(1024,8,0.999))]:
    Vs=exact(idx,w,R); sc=np.max(np.abs(Vs))
    for mode in ['F16','F16accF32','Q16','Q20','I16']:
        V,k,st=floor_run(mode,idx,w,R)
        print(f"{name:18}{mode:10}{k:7d} {st:>9} {np.max(np.abs(V-Vs))/sc:10.2e}")
    # weight-quantization-only effect: exact solve with quantized weights
    for lab,wq in [('w=FP16',w.astype(f16).astype(np.float64)),('w=Q1.15',np.round(w*32768)/32768)]:
        Vq=exact(idx,wq,R); print(f"{name:18}{lab:10}{'-':>7} {'exact':>9} {np.max(np.abs(Vq-Vs))/sc:10.2e}   (weights rounded, arithmetic exact)")
print('--- stopping-rule error at theta=1e-3 with Q20 (precision floor is small) ---')
for name,(idx,w,R),g in [('rand g=0.9',randmdp(1024,8,0.9),0.9),('rand g=0.99',randmdp(1024,8,0.99),0.99),('rand g=0.999',randmdp(1024,8,0.999),0.999)]:
    Vs=exact(idx,w,R); V,k,st=run('Q20',idx,w,R,1e-3,60000)
    print(f"{name:14} sweeps={k:6d} abs.err={np.max(np.abs(V-Vs)):.3e}  bound theta*g/(1-g)={1e-3*g/(1-g):.3e}")
print('--- FP16 overflow: reward 100 per step ---')
for g in [0.99,0.999]:
    idx,w,R=randmdp(256,8,g,3); R=np.full(256,100.0)
    V,k,st=run('F16',idx,w,R,1e-3,60000); print(f"g={g}: true V ~ {100/(1-g):.0f}, FP16 max finite 65504 -> stop={st} sweeps={k}")
print('--- FP16 limit-cycle check: does stagnation always reach delta=0? ---')
cnt=0;tot=0;mx=0
for seed in range(30):
    for g in (0.9,0.99,0.999):
        idx,w,R=randmdp(256,6,g,seed); V,k,st=run('F16',idx,w,R,1e-12,30000); tot+=1; cnt+= st=='KMAX'; mx=max(mx,k)
print(f"runs={tot} never_reached_delta0={cnt} max_sweeps={mx}")
