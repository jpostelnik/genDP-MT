"""Executable check of the proposed linear-array Nussinov mapping.
Golden A: bifurcation recurrence. Golden B: independent Wikipedia-form recurrence.
Mapped: strip + column-stream dataflow with 2 rows/PE, 16-bit pairs, saturating add,
-32768 neutral padding, and deliberately random garbage in unwritten row-store cells."""
import random, sys
NEG=-32768
def sat(x): return max(-32768,min(32767,x))
COMP={('A','U'),('U','A'),('G','C'),('C','G'),('G','U'),('U','G')}
def s(a,b): return 1 if (a,b) in COMP else 0

def golden_bif(x,L):
    n=len(x); N=[[0]*(n+2) for _ in range(n+2)]
    for d in range(1,n):
        for i in range(n-d):
            j=i+d
            inner=N[i+1][j-1] if i+1<=j-1 else 0
            best=inner+(s(x[i],x[j]) if j-i>L else 0)
            for k in range(i,j): best=max(best,N[i][k]+N[k+1][j])
            N[i][j]=best
    return N
def golden_wiki(x,L):
    n=len(x)
    M=[[0]*(n+2) for _ in range(n+2)]
    def g(i,j): return M[i][j] if i<=j else 0
    for d in range(1,n):
        for i in range(n-d):
            j=i+d; best=g(i,j-1)
            for k in range(i,j):
                if j-k>L and s(x[k],x[j]):
                    best=max(best,g(i,k-1)+g(k+1,j-1)+1)
            M[i][j]=best
    return M

def mapped(x,L,P,rng):
    n=len(x); R=2*P; npad=-(-n//R)*R
    col={}          # col[j][q]=(lo,hi): lo=row 2q, hi=row 2q+1
    words_streamed=0
    for b in range(npad//R-1,-1,-1):
        i_top=b*R; i_bot=i_top+R-1
        rows=[(i_bot-2*p,i_bot-2*p-1) for p in range(P)]   # (i0 odd, i1 even)
        rs=[[[ (rng.randint(-32768,32767),rng.randint(-32768,32767)) for _ in range(npad//2+2)] for c in range(2)] for p in range(P)]
        def rs_set(p,c,k,v):
            q=(k+1)//2; lo,hi=rs[p][c][q]
            rs[p][c][q]=(v,hi) if k%2 else (lo,v)
        prev=[NEG]*P      # lo lane of last word consumed in previous column
        prevN0=[NEG]*P
        for j in range(i_top,n):
            stream=[]
            if j>i_bot:
                for q in range(j//2,(i_bot+1)//2-1,-1):
                    stream.append(col[j][q])
            words_streamed+=len(stream)
            new_prev=[None]*P; new_prevN0=[None]*P
            for p,(i0,i1) in enumerate(rows):
                d0=(s(x[i0],x[j]) if (i0<n and j-i0>L) else 0)
                d1=(s(x[i1],x[j]) if (i1<n and j-i1>L) else 0)
                t0=max(prev[p],0)+d0
                t1=max(prevN0[p],0)+d1
                acc=[[t0,t0],[t1,t1]]     # ACCR preloaded with the pair term
                q=j//2 if j>i_bot else (i_bot-1)//2   # AGU start: first word actually received
                for w in stream:
                    for c in (0,1):
                        lo,hi=rs[p][c][q]
                        acc[c][0]=max(acc[c][0],sat(lo+w[0]))
                        acc[c][1]=max(acc[c][1],sat(hi+w[1]))
                    q-=1
                N0=max(acc[0])
                N1=max(max(acc[1]),N0 if i0<=j else NEG)
                v0=NEG if i0>j else (0 if i0==j else N0)
                v1=NEG if i1>j else (0 if i1==j else N1)
                rs_set(p,0,j,v0); rs_set(p,1,j,v1)
                last=stream[-1] if stream else None
                new_prev[p]=last[0] if last else NEG
                new_prevN0[p]=v0
                stream=stream+[(v1,v0)]
            for p,(i0,i1) in enumerate(rows):
                if i1<=j:
                    col.setdefault(j,{})[i1//2]=stream[len(stream)-P+p]
            prev=new_prev; prevN0=new_prevN0
    return col,words_streamed

def get(col,i,j):
    lo,hi=col[j][i//2]
    return hi if i%2 else lo

rng=random.Random(570); bad=0; cases=0; wiki_bad=0
for trial in range(400):
    n=rng.choice([1,2,3,5,8,13,17,31,32,33,47,64,65,90])
    P=rng.choice([1,2,3,4,8,16]); L=rng.choice([0,1,3])
    x=[rng.choice('ACGU') for _ in range(n)]
    G=golden_bif(x,L); W=golden_wiki(x,L)
    if n>1 and G[0][n-1]!=W[0][n-1]: wiki_bad+=1
    col,_=mapped(x,L,P,rng)
    cases+=1; ok=True
    for j in range(n):
        for i in range(j+1):
            if get(col,i,j)!=G[i][j]: ok=False
    if not ok:
        bad+=1
        if bad<=3: print('MISMATCH n',n,'P',P,'L',L,''.join(x))
print(f'cases={cases} mapped_mismatch={bad} golden_vs_wiki_mismatch={wiki_bad}')
