"""I32 variant (one value per word, PE emits v0 then v1) and F16 variant (weighted scores, -inf neutral, NaN-ignoring MAX)."""
import random, math, numpy as np
src=open('nussinov_strip.py').read().split("def mapped(")[0]
exec(src)
def golden_w(x,L,sc,dt=float):
    n=len(x); N=[[dt(0)]*(n+2) for _ in range(n+2)]
    for d in range(1,n):
        for i in range(n-d):
            j=i+d
            inner=N[i+1][j-1] if i+1<=j-1 else dt(0)
            best=dt(inner+(sc(x[i],x[j]) if j-i>L else dt(0)))
            for k in range(i,j): best=max(best,dt(N[i][k]+N[k+1][j]))
            N[i][j]=best
    return N
def mapped32(x,L,P,rng,sc,NEGV,add,mx,garbage):
    n=len(x); R=2*P; npad=-(-n//R)*R; col={}
    for b in range(npad//R-1,-1,-1):
        i_top=b*R; i_bot=i_top+R-1
        rows=[(i_bot-2*p,i_bot-2*p-1) for p in range(P)]
        rs=[[[garbage() for _ in range(npad+2)] for c in range(2)] for p in range(P)]
        slast=[NEGV]*P; prevN0=[NEGV]*P
        for j in range(i_top,n):
            stream=[col[j][m] for m in range(j,i_bot,-1)] if j>i_bot else []
            for p,(i0,i1) in enumerate(rows):
                d0=sc(x[i0],x[j]) if (i0<n and j-i0>L) else 0
                d1=sc(x[i1],x[j]) if (i1<n and j-i1>L) else 0
                a0=add(mx(slast[p],0),d0); a1=add(mx(prevN0[p],0),d1)
                m=j if j>i_bot else i_bot
                for w in stream:
                    a0=mx(a0,add(rs[p][0][m-1],w)); a1=mx(a1,add(rs[p][1][m-1],w)); m-=1
                # both of this PE's rows see the word from CU0 only after the tail
                N0=a0
                v0=NEGV if i0>j else (0 if i0==j else N0)
                N1=mx(a1,N0)
                v1=NEGV if i1>j else (0 if i1==j else N1)
                rs[p][0][j]=v0; rs[p][1][j]=v1
                if stream: slast[p]=stream[-1]
                prevN0[p]=v0
                stream=stream+[v0,v1]
            for p,(i0,i1) in enumerate(rows):
                base=len(stream)-2*P+2*p
                if i0<=j: col.setdefault(j,{})[i0]=stream[base]
                if i1<=j: col.setdefault(j,{})[i1]=stream[base+1]
    return col
rng=random.Random(7)
# I32 with weighted integer scores
sc_i=lambda a,b:{('G','C'):3,('C','G'):3,('A','U'):2,('U','A'):2,('G','U'):1,('U','G'):1}.get((a,b),0)
s32=lambda v:max(-2**31,min(2**31-1,v))
bad=0
for t in range(300):
    n=rng.choice([1,2,3,5,8,13,17,31,33,47,64,65]);P=rng.choice([1,2,3,4,8]);L=rng.choice([0,1,3])
    x=[rng.choice('ACGU') for _ in range(n)]; G=golden_w(x,L,sc_i,int)
    c=mapped32(x,L,P,rng,sc_i,-2**31,lambda a,b:s32(a+b),max,lambda:rng.randint(-2**31,2**31-1))
    bad+=any(c[j][i]!=G[i][j] for j in range(n) for i in range(j+1))
print('I32 variant, weighted scores: cases 300 mismatches',bad)
# F16 with fractional scores; -inf neutral; MAX ignores NaN; add may yield NaN from garbage +inf
f=np.float16
sc_f=lambda a,b:f({('G','C'):1.5,('C','G'):1.5,('A','U'):1.0,('U','A'):1.0,('G','U'):0.25,('U','G'):0.25}.get((a,b),0))
def fadd(a,b):
    with np.errstate(all='ignore'): return f(f(a)+f(b))
def fmx(a,b):
    a=f(a);b=f(b)
    if np.isnan(a): return b
    if np.isnan(b): return a
    return a if a>b else b
def gF():
    return rng.choice([f(0),f(np.inf),f(-np.inf),f(np.nan),f(rng.uniform(-1000,1000))])
bad=0
for t in range(120):
    n=rng.choice([2,3,5,8,13,17,31,33,47]);P=rng.choice([1,2,3,4,8]);L=rng.choice([0,1,3])
    x=[rng.choice('ACGU') for _ in range(n)]
    G=golden_w(x,L,sc_f,f)
    c=mapped32(x,L,P,rng,sc_f,f(-np.inf),fadd,fmx,gF)
    bad+=any(f(c[j][i])!=G[i][j] for j in range(n) for i in range(j+1))
print('F16 variant, fractional scores, inf/NaN garbage: cases 120 mismatches',bad)
