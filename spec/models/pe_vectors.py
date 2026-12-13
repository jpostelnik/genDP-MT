import numpy as np
src=open('pe_numerics.py').read().split("cases=[(")[0]
exec(src)
f16=np.float16
def run_hw(fmt,idx,w,R,theta,kmax):
    """Exact spec order: acc starts at R, then acc += round(w*v) in entry order. Jacobi sweeps."""
    S=len(R); D=idx.shape[1]
    W=w.astype(f16); Rv=R.astype(f16); V=np.zeros(S,f16)
    for k in range(1,kmax+1):
        acc=Rv.copy()
        for d in range(D): acc=(acc+(W[:,d]*V[idx[:,d]]).astype(f16)).astype(f16)
        dl=np.max(np.abs((acc-V).astype(f16))); V=acc
        if dl<theta: return V,k
    return V,kmax
idx,w,R=gridworld(4,1.0)
V,k=run_hw('F16',idx,w,R,f16(1e-3),5000)
print('grid4 FP16 spec-order sweeps',k); print(np.round(V.astype(float).reshape(4,4),3))
Vq,kq,st=run('Q16',idx,w,R,1e-3,5000); print('grid4 Q16.16 sweeps',kq,st); print(np.round(Vq.reshape(4,4),3))
print('exact:'); print(np.round(exact(idx,w,R).reshape(4,4),3))
print('--- sweep cost, P=16 ---')
for S,D,vpw,lab in [(256,4,2,'F16'),(1024,4,2,'F16'),(1024,8,2,'F16'),(2048,8,2,'F16 excl'),(512,4,1,'I32'),(1024,8,1,'I32 excl')]:
    P=16; SP_=-(-S//P); row=D+5+(1 if vpw==1 else 0)
    T=S//vpw+SP_*row+3*P+32
    print(f"{lab:9} S={S:5d} D={D} T_sweep={T:6d} nnz/cycle={S*D/T:5.2f} of {P}")
