"""Literal execution of spec Sections 5, 11.5, 11.6: CU semantics, lanes, fmt, SAT, ACCR, SLAST, AGU, SW0/SW1,
flat SPM, gather, PACK16, column store, TS skip/inv, HS column prefix read. Not a reuse of the earlier mapping model."""
import numpy as np, random, struct
f16=np.float16
M16=0xFFFF; M32=0xFFFFFFFF
def s16(x): x&=M16; return x-65536 if x&0x8000 else x
def s32(x): x&=M32; return x-(1<<32) if x&0x80000000 else x
def lanes(w): return w&M16,(w>>16)&M16
def word(l0,l1): return (l0&M16)|((l1&M16)<<16)
def h2f(b): return np.frombuffer(struct.pack('<H',b&M16),dtype=f16)[0]
def f2h(v): return struct.unpack('<H',f16(v).tobytes())[0]
I32,I16,F16=0,1,2
class KM: 
    def __init__(s,sat=1,q=0): s.sat=sat; s.q=q
def isat(v,bits,sat):
    lo,hi=-(1<<(bits-1)),(1<<(bits-1))-1
    if sat: return max(lo,min(hi,v))
    return ((v-lo)&((1<<bits)-1))+lo
def fop(op,a,b):
    with np.errstate(all='ignore'):
        x=h2f(a); y=h2f(b)
        if op=='ADD': return f2h(f16(x+y))
        if op=='SUB': return f2h(f16(x-y))
        if op=='MUL': return f2h(f16(x*y))
        if op in('MAX','MIN'):
            if np.isnan(x) and np.isnan(y): return 0x7E00
            if np.isnan(x): return b&M16
            if np.isnan(y): return a&M16
            if x==y:
                pos=(a if not(a&0x8000) else b)&M16; neg=(a if (a&0x8000) else b)&M16
                return pos if op=='MAX' else neg
            return (a if (x>y)==(op=='MAX') else b)&M16
        if op=='ABS': return a&0x7FFF
        if op=='COPY': return a&M16
    raise Exception(op)
def iop(op,a,b,bits,km):
    if op=='ADD': return isat(a+b,bits,km.sat)
    if op=='SUB': return isat(a-b,bits,km.sat)
    if op=='MUL':
        p=a*b
        if km.q>0: p=(p+(1<<(km.q-1)))>>km.q
        return isat(p,bits,km.sat)
    if op=='MAX': return max(a,b)
    if op=='MIN': return min(a,b)
    if op=='COPY': return a
    if op=='ABS': return isat(abs(a),bits,km.sat)
    raise Exception(op)
def ew(fmt,op,a,b,km):
    """Element-wise ALU op on 32-bit words a,b."""
    if op=='COPY': return a&M32
    if fmt==I32: return iop(op,s32(a),s32(b),32,km)&M32
    la,ha=lanes(a); lb,hb=lanes(b)
    if fmt==I16: return word(iop(op,s16(la),s16(lb),16,km),iop(op,s16(ha),s16(hb),16,km))
    return word(fop(op,la,lb),fop(op,ha,hb))
def cmpgt(fmt,in0,in1,in2,in3):
    if fmt==I32: return (in2 if s32(in0)>s32(in1) else in3)&M32
    l=[]
    for k in (0,1):
        g=lambda w:lanes(w)[k]
        if fmt==I16: c=s16(g(in0))>s16(g(in1))
        else: c=bool(h2f(g(in0))>h2f(g(in1)))
        l.append(g(in2) if c else g(in3))
    return word(*l)
def hmax(fmt,y):
    if fmt==I32: return y
    l,h=lanes(y)
    m=max(s16(l),s16(h))&M16 if fmt==I16 else fop('MAX',l,h)
    return word(m,m)
# ---------------- Nussinov, Section 11.5 as written -----------------
COMP={('A','U'),('U','A'),('G','C'),('C','G'),('G','U'),('U','G')}
SYM={'A':0,'C':1,'G':2,'U':3}
def golden(x,L):
    n=len(x); N=[[0]*(n+2) for _ in range(n+2)]
    for d in range(1,n):
        for i in range(n-d):
            j=i+d; inner=N[i+1][j-1] if i+1<=j-1 else 0
            best=inner+(1 if (j-i>L and (x[i],x[j]) in COMP) else 0)
            for k in range(i,j): best=max(best,N[i][k]+N[k+1][j])
            N[i][j]=best
    return N
def col_base(j):
    h=j//2
    return h*(h+1) if j%2==0 else (h+1)*(h+1)
def run_nussinov(x,L,P,rng,SPMW=None):
    n=len(x); R=2*P; npad=-(-n//R)*R
    LUT=[0]*64
    for a in 'ACGU':
        for b in 'ACGU':
            LUT[8*SYM[a]+SYM[b]]=1 if (a,b) in COMP else 0
    km=KM(sat=1)
    NEUT=0x80008000
    sym=[SYM[c] for c in x]+[4]*(npad-n)
    symword=[s|(s<<16) for s in sym]
    colstore=[rng.randint(0,M32) for _ in range(col_base(n)+4)]    # uninitialized L2
    W=npad//2+2
    spm=[[ [rng.randint(0,M32) for _ in range(W)] for _ in range(2)] for _ in range(P)]  # stale data, 2 banks per PE
    for b in range(npad//R-1,-1,-1):
        i_top=b*R; i_bot=i_top+R-1
        base=i_top//2
        # strip start: symbols ascending i, PE p forwards 2(P-1-p) words and keeps 2: r1 then r0
        stream=[symword[i] for i in range(i_top,i_bot+1)]
        pes=[]
        for p in range(P):
            keep=stream[-2:] if 2*(P-1-p)==len(stream)-2 else None
            fw=stream[:2*(P-1-p)]; kept=stream[2*(P-1-p):2*(P-1-p)+2]
            pes.append(dict(r1=kept[0],r0=kept[1],SLAST=NEUT,r9=NEUT,acc=[0,0],r2=0,r4=0,r5=0,r7=0,r8=0,r10=0))
            stream=fw
        assert stream==[]
        for j in range(i_top,n):
            A=(j//2-(i_bot+1)//2+1) if j>i_bot else 0
            inv=max(0,-(-(i_bot-1-j)//2))
            link=[symword[j]]
            off=col_base(j)
            for t in range(A): link.append(colstore[off+t])       # HS reads the column prefix through L1
            for p in range(P):
                pe=pes[p]; i0=i_bot-2*p; i1=i0-1
                out=[]; it=iter(link)
                # constants the control engine prepares (Section 11.5 register roles)
                lim0=0x7FFF if j-i0>L else 0; lim1=0x7FFF if j-i1>L else 0
                dd=lambda i:word((j-i)&M16,(j-i)&M16)
                c=lambda i:(0 if i==j else NEUT)
                # B0 FWD: r2 <- COPY(SIN)
                v=next(it); pe['r2']=v; out.append(v)
                # B1 fmt I32: rX <- MIN(MATCH(r,r2), COPY(lim))
                match=lambda a,bb:LUT[8*(a&7)+(bb&7)]
                pe['r4']=iop('MIN',match(pe['r0'],pe['r2']),lim0,32,km)&M32
                pe['r5']=iop('MIN',match(pe['r1'],pe['r2']),lim1,32,km)&M32
                # B2 I16x2: ACC <- ADD(MAX(SLAST,ZERO),COPY(r4)) ; CU1 uses r9
                pe['acc'][0]=ew(I16,'ADD',ew(I16,'MAX',pe['SLAST'],0,km),pe['r4'],km)
                pe['acc'][1]=ew(I16,'ADD',ew(I16,'MAX',pe['r9'],0,km),pe['r5'],km)
                # B3 LOOP FWD, REPCNT=A+p, AGU start and stride -1, per spec
                rep=A+p; q=(j//2) if j>i_bot else (i_bot-1)//2
                for t in range(rep):
                    w=next(it); pe['SLAST']=w; out.append(w)
                    a0=spm[p][0][q-base]; a1=spm[p][1][q-base]
                    pe['acc'][0]=ew(I16,'MAX',ew(I16,'ADD',w,a0,km),pe['acc'][0],km)
                    pe['acc'][1]=ew(I16,'MAX',ew(I16,'ADD',w,a1,km),pe['acc'][1],km)
                    q-=1
                # B4 HMAX
                r7=hmax(I16,pe['acc'][0]); r8=hmax(I16,pe['acc'][1])
                # B5: r9 <- CMPGT(d0,ZERO,r7,c0); r8 <- MAX(r7,r8)
                pe['r9']=cmpgt(I16,dd(i0),0,r7,c(i0)); r8=ew(I16,'MAX',r7,r8,km)
                # B6: SW0 <- COPY(r9); r10 <- CMPGT(d1,ZERO,r8,c1)
                r10=cmpgt(I16,dd(i1),0,r8,c(i1))
                wq=(j+1)//2-base; lane=0 if j%2==1 else 1
                def sw(bank,val):
                    o=spm[p][bank][wq]; l=lanes(o); v0=lanes(val)[0]
                    spm[p][bank][wq]=word(v0,l[1]) if lane==0 else word(l[0],v0)
                sw(0,pe['r9'])
                # B7: SOUT <- PACK(COPY(r10),COPY(r9)); SW1 <- COPY(r10)
                out.append(word(lanes(r10)[0],lanes(pe['r9'])[0]))
                sw(1,r10)
                assert next(it,None) is None
                link=out
            # tail: TS skips 1+A+inv words, then stores P-inv words to the column store
            words=link[1+A+inv:]
            assert len(words)==P-inv
            if words:
                q_first=(i_bot-1-2*inv)//2
                dst=col_base(j)+j//2-q_first
                for t,w in enumerate(words): colstore[dst+t]=w
    def get(i,j):
        w=colstore[col_base(j)+j//2-i//2]; l=lanes(w)[i%2]; return s16(l)
    return get
rng=random.Random(11); bad=0; T=400
for t in range(T):
    n=rng.choice([1,2,3,5,8,13,17,31,32,33,47,64,65,90]);P=rng.choice([1,2,4,8,16]);L=rng.choice([0,1,3])
    x=[rng.choice('ACGU') for _ in range(n)]
    G=golden(x,L); get=run_nussinov(x,L,P,rng)
    if any(get(i,j)!=G[i][j] for j in range(n) for i in range(j+1)):
        bad+=1
        if bad<4: print('FAIL',n,P,L,''.join(x))
print(f'Nussinov literal spec execution: cases={T} failures={bad}')
for s,L,e in [('A',0,0),('AAAA',0,0),('ACGU',0,2),('GGGAAAUCC',0,3),('GGGAAAUCC',3,3),('GCAUCUAUGC',0,4),('GCAUCUAUGC',3,3),('GGGGAAAACCCC',3,4),
              ('CAGAUUUUCAUAUUAUGCAGAAAAUCUACUUCGCCUGAUACGAGUCGGUUAUCUUCGGAUACUG',3,24)]:
    g=run_nussinov(list(s),L,16,rng)(0,len(s)-1); assert g==e,(s,L,g,e)
print('Nussinov conformance vectors: all pass at N_PE=16')
# ---------------- Policy Evaluation, Section 11.6 as written -----------------
def gridworld(W,gamma):
    S=W*W; idx=np.zeros((S,4),np.int64); w=np.zeros((S,4)); R=np.zeros(S); term={0,S-1}
    for s in range(S):
        if s in term: continue
        r,c=divmod(s,W)
        for a,(dr,dc) in enumerate([(-1,0),(1,0),(0,1),(0,-1)]):
            rr,cc=r+dr,c+dc
            if not(0<=rr<W and 0<=cc<W): rr,cc=r,c
            idx[s,a]=rr*W+cc; w[s,a]=0.25*gamma
        R[s]=-1
    return idx,w,R
def run_pe(idx,w,R,P,theta_bits,kmax,SPMWORDS=4096):
    S=len(R); D=idx.shape[1]
    SP_=-(-S//P); SP_+=SP_%2
    Spad=P*SP_
    # host image: per PE, per row: {R,s} then D x {w,col}
    streams=[[] for _ in range(P)]
    for s in range(Spad):
        p=s//SP_
        if s<S:
            streams[p].append((f2h(R[s])<<16)|s)
            for d in range(D): streams[p].append((f2h(w[s,d])<<16)|int(idx[s,d]))
        else:
            streams[p].append(s)
            for d in range(D): streams[p].append(0)
    km=KM(sat=0)
    vreg=[[0]*(SP_//2) for _ in range(P)]     # V regions in L1, packed
    k=0
    spm=[[0]*SPMWORDS for _ in range(P)]
    while True:
        # broadcast
        b=[wd for p in range(P) for wd in vreg[p]]
        for p in range(P): spm[p][:len(b)]=b
        dmax=[]
        new=[[] for _ in range(P)]
        flags=0
        for p in range(P):
            st=iter(streams[p]); r5=0
            def gather(e):
                wv=(e>>16)&M16; col=e&M16; sw=spm[p][col>>1]; val=lanes(sw)[col&1]
                return word(wv,0),word(val,0)
            for row in range(SP_):
                sgw,sgv=gather(next(st)); acc=sgw; r3=sgv            # B0
                for d in range(D):                                     # B1 LOOP
                    sgw,sgv=gather(next(st))
                    acc=ew(F16,'ADD',ew(F16,'MUL',sgw,sgv,km),acc,km)
                r4=ew(F16,'SUB',acc,r3,km); new[p].append(lanes(acc)[0])   # B2
                r5=ew(F16,'MAX',ew(F16,'ABS',r4,0,km),r5,km)               # B3
            dmax.append(r5)
        red=0
        for p in range(P): red=ew(F16,'MAX',red,dmax[p],km)
        for p in range(P):
            vreg[p]=[word(new[p][2*t],new[p][2*t+1]) for t in range(SP_//2)]
        k+=1
        if red<theta_bits: break
        if k==kmax: break
    V=[]
    for p in range(P):
        for wd in vreg[p]: V+=list(lanes(wd))
    return np.array([float(h2f(v)) for v in V[:S]]),k,red
idx,w,R=gridworld(4,1.0)
th=f2h(1e-3)
outs={}
for P in (4,8,16):
    V,k,red=run_pe(idx,w,R,P,th,5000); outs[P]=V.tobytes()
    print(f'Policy N_PE={P}: sweeps={k} top row={np.round(V[:4],3)}')
print('bit-identical across N_PE:',len(set(outs.values()))==1)
idx,w,R=gridworld(16,0.9)
o={P:run_pe(idx,w,R,P,f2h(1e-2),2000)[:2] for P in (4,16)}
print('grid16 g=0.9: sweeps',{P:o[P][1] for P in o},'identical:',o[4][0].tobytes()==o[16][0].tobytes())
