import numpy as np
f16=np.float16; f32=np.float32; f64=np.float64
def gridworld(W,gamma,seed_term=True):
    # equiprobable policy, reward -1, terminal corners (0 and W*W-1); Sutton-Barto Example 4.1 when W=4
    S=W*W; idx=np.zeros((S,4),np.int64); w=np.zeros((S,4)); R=np.zeros(S)
    term={0,S-1}
    for s in range(S):
        if s in term: idx[s]=s; continue
        r,c=divmod(s,W)
        for a,(dr,dc) in enumerate([(-1,0),(1,0),(0,1),(0,-1)]):
            rr,cc=r+dr,c+dc
            if not(0<=rr<W and 0<=cc<W): rr,cc=r,c
            idx[s,a]=rr*W+cc; w[s,a]=0.25*gamma
        R[s]=-1
    return idx,w,R
def randmdp(S,deg,gamma,seed=1):
    g=np.random.default_rng(seed); idx=g.integers(0,S,(S,deg)); p=g.dirichlet(np.ones(deg),S)
    return idx,p*gamma,g.uniform(-1,1,S)
def exact(idx,w,R):
    S=len(R); A=np.eye(S)
    for d in range(idx.shape[1]): np.subtract.at(A,(np.arange(S),idx[:,d]),w[:,d])
    return np.linalg.solve(A,R)
def run(mode,idx,w,R,theta,kmax):
    D=idx.shape[1]; S=len(R)
    if mode=='F16':            # all FP16, round after every op
        W=w.astype(f16); Rv=R.astype(f16); V=np.zeros(S,f16)
        for k in range(1,kmax+1):
            acc=np.zeros(S,f16)
            for d in range(D): acc=(acc+(W[:,d]*V[idx[:,d]]).astype(f16)).astype(f16)
            Vn=(Rv+acc).astype(f16); dl=np.max(np.abs((Vn-V).astype(f16))); V=Vn
            if not np.isfinite(float(dl)): return V.astype(f64),k,'NONFINITE'
            if dl<theta: return V.astype(f64),k,'conv'
        return V.astype(f64),kmax,'KMAX'
    if mode=='F16accF32':      # FP16 weights and stored V, FP32 accumulate
        W=w.astype(f16).astype(f32); Rv=R.astype(f16).astype(f32); V=np.zeros(S,f16)
        for k in range(1,kmax+1):
            acc=np.zeros(S,f32)
            for d in range(D): acc=acc+W[:,d]*V[idx[:,d]].astype(f32)
            Vn=(Rv+acc).astype(f16); dl=np.max(np.abs(Vn.astype(f32)-V.astype(f32))); V=Vn
            if not np.isfinite(dl): return V.astype(f64),k,'NONFINITE'
            if dl<theta: return V.astype(f64),k,'conv'
        return V.astype(f64),kmax,'KMAX'
    if mode.startswith('Q'):   # Int32 V in Q(32-F).F, weights Q1.15 in 16 bits, product >>15 with round-to-nearest
        F=int(mode[1:]); sc=1<<F
        Wq=np.round(w*32768).astype(np.int64); Rq=np.round(R*sc).astype(np.int64); V=np.zeros(S,np.int64)
        for k in range(1,kmax+1):
            acc=np.zeros(S,np.int64)
            for d in range(D): acc+= (Wq[:,d]*V[idx[:,d]]+(1<<14))>>15
            Vn=Rq+acc; dl=np.max(np.abs(Vn-V))/sc; V=Vn
            if np.max(np.abs(V))>=2**31: return V/sc,k,'OVERFLOW'
            if dl<theta: return V/sc,k,'conv'
        return V/sc,kmax,'KMAX'
    if mode=='I16':            # Int16 V in Q7.8, Q1.15 weights
        sc=256; Wq=np.round(w*32768).astype(np.int64); Rq=np.round(R*sc).astype(np.int64); V=np.zeros(S,np.int64)
        for k in range(1,kmax+1):
            acc=np.zeros(S,np.int64)
            for d in range(D): acc+= (Wq[:,d]*V[idx[:,d]]+(1<<14))>>15
            Vn=np.clip(Rq+acc,-32768,32767); dl=np.max(np.abs(Vn-V))/sc; V=Vn
            if dl<theta: return V/sc,k,'conv'
        return V/sc,kmax,'KMAX'
cases=[('grid4 g=1.0',gridworld(4,1.0)),('grid32 g=0.9',gridworld(32,0.9)),('grid32 g=0.99',gridworld(32,0.99)),
       ('rand1024 g=0.9',randmdp(1024,8,0.9)),('rand1024 g=0.99',randmdp(1024,8,0.99)),('rand1024 g=0.999',randmdp(1024,8,0.999))]
print(f"{'case':18}{'mode':11}{'sweeps':>7} {'stop':>9} {'rel.err':>10}  maxabs(V*)")
for name,(idx,w,R) in cases:
    Vs=exact(idx,w,R); sc=np.max(np.abs(Vs))
    for mode in ['F16','F16accF32','Q16','I16']:
        V,k,st=run(mode,idx,w,R,1e-3,20000)
        print(f"{name:18}{mode:11}{k:7d} {st:>9} {np.max(np.abs(V-Vs))/sc:10.2e}  {sc:.2f}")
idx,w,R=gridworld(4,1.0); V,k,st=run('F16',idx,w,R,1e-3,20000)
print('grid4 FP16 first row:',np.round(V[:4],2),'exact:',np.round(exact(idx,w,R)[:4],2))
