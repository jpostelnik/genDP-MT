import re,sys
p=sys.argv[1]; t=open(p,encoding='utf8').read(); L=t.split('\n'); issues=[]
def bad(m): issues.append(m)
# 1 ASCII
for i,l in enumerate(L,1):
    for c in l:
        if ord(c)>126 or (ord(c)<32 and c!='\t'): bad(f'non-ASCII line {i}: {c!r}')
if '\t' in t: bad('tab character present')
# 2 headings and section refs
heads=set()
for l in L:
    m=re.match(r'#{2,3} (\d+(?:\.\d+)?)[. ]',l)
    if m: heads.add(m.group(1))
refs=set(re.findall(r'Sections? (\d+(?:\.\d+)?)',t))
for grp in re.findall(r'Sections? ((?:\d+(?:\.\d+)?)(?:(?:, | and |-)\d+(?:\.\d+)?)+)',t):
    refs|=set(re.findall(r'\d+(?:\.\d+)?',grp))
for r in sorted(refs):
    if r not in heads: bad(f'dangling section ref: {r}')
print('headings',len(heads),'section refs',len(refs))
# 3 figures
for n in range(1,13):
    c=len(re.findall(rf'^(?:\s*)Figure {n}:',t,re.M))
    if c!=1: bad(f'Figure {n} caption count {c}')
# 4 tables: consistent column counts
i=0
fence=[False]*len(L); f=False
for q,l in enumerate(L):
    if l.startswith('```'): f=not f
    fence[q]=f
while i<len(L):
    if not fence[i] and L[i].startswith('|') and i+1<len(L) and re.match(r'^\|[-| ]+\|$',L[i+1]):
        n=L[i].count('|')-L[i].count('\\|'); j=i
        while j<len(L) and L[j].startswith('|'):
            s=re.sub(r'`[^`]*`','X',L[j])
            k=s.count('|')
            ns=re.sub(r'`[^`]*`','X',L[i]).count('|')
            if k!=ns: bad(f'table row line {j+1}: {k} pipes vs header {ns}')
            j+=1
        i=j
    else: i+=1
# 5 bit fields
def section(a,b=None):
    s=t.index(a); e=t.index(b,s) if b else len(t); return t[s:e]
def ranges(txt):
    out=[]
    for m in re.finditer(r'^\| (\d+)(?::(\d+))? \|',txt,re.M):
        hi=int(m.group(1)); lo=int(m.group(2)) if m.group(2) else hi; out.append((hi,lo))
    return out
def check(name,rs,width):
    bits=set()
    for hi,lo in rs:
        for b in range(lo,hi+1):
            if b in bits: bad(f'{name}: overlap at bit {b}')
            bits.add(b)
    miss=sorted(set(range(width))-bits)
    print(f'{name}: fields={len(rs)} covered={len(bits)}/{width}',('MISSING '+str(miss)) if miss else 'ok')
    if miss: bad(f'{name} missing bits {miss}')
s52=section('### 5.2','### 5.3')
a,b=s52.split('Slot layout')
check('compute bundle',ranges(a),128)
check('compute slot',ranges(b),59)
s63=section('### 6.3','### 6.4')
parts=re.split(r'\*\*(?:Register|Immediate|Move) form\*\*',s63)
for nm,x in zip(['register form','immediate form','move form'],parts[1:]):
    check(nm,ranges(x.split('How MV finds')[0])+[(31,27)],32)
# 6 opcode tables unique
def codes(txt):
    d={}
    for m in re.finditer(r'^\| (\d+) \| ([A-Z0-9a-z_]+) \|',txt,re.M):
        c=int(m.group(1)); 
        if c in d: bad(f'duplicate code {c}: {d[c]} {m.group(2)}')
        d[c]=m.group(2)
    return d
c54=codes(section('### 5.4','### 5.5')); c64=codes(section('### 6.4','### 6.5')); c65=codes(section('### 6.5','### 6.6').split('ACSR registers')[0])
print('compute ops',len(c54),'control ops',len(c64),'locators',len(c65))
for nm,d,top in [('compute',c54,31),('control',c64,31),('locator',c65,15)]:
    if max(d)>top: bad(f'{nm} code out of range')
# 7 operand addresses all named and in 0..63
s55=section('### 5.5','### 5.6'); ops=re.findall(r'^\| (\d+)(?:-(\d+))? \|',s55,re.M)
seen=[]
for a,b in ops: seen+=list(range(int(a),int(b or a)+1))
if sorted(seen)!=list(range(64)): bad(f'operand map not 0..63: {sorted(set(range(64))-set(seen))}')
print('operand addresses cover 0..63:',sorted(seen)==list(range(64)))
# 8 descriptor and image offsets contiguous
for nm,a,b,size in [('descriptor','### 10.3','Kernel IDs:',64),('image header','### 10.4','Payload:',32),('status','### 10.6','---\n\n## 11',32)]:
    x=section(a,b); offs=[]
    for m in re.finditer(r'^\| 0x([0-9A-F]+)(?:-0x([0-9A-F]+))? \|',x,re.M):
        lo=int(m.group(1),16); hi=int(m.group(2),16) if m.group(2) else lo; offs+=list(range(lo,hi+1,4))
    ok=sorted(offs)==list(range(0,size,4)); print(nm,'offsets contiguous:',ok)
    if not ok: bad(f'{nm} offsets {sorted(offs)}')
# 9 parameters used outside their table
s32=section('### 3.2','### 3.3')
for m in re.finditer(r'^\| `([A-Z_0-9]+)` \|',s32,re.M):
    nm=m.group(1)
    if t.count(nm)<2: bad(f'parameter {nm} never referenced')
# 10 caps names defined: each backticked identifier-like CAPS token must appear in a table row or heading
names=set(re.findall(r'`([A-Z][A-Z0-9_]{2,})`',t))
print('backticked CAPS names',len(names))
und=[]
for n in sorted(names):
    if not re.search(rf'^\|[^\n]*\b{n}\b',t,re.M): und.append(n)
print('CAPS names with no table row:',und)
# 11 stale text
for s in ['at most 8','tag W','tag A','a[rreg]','one byte each','T_TAIL = 14','two copies, Section 5.6 ) ']:
    if s in t: bad(f'stale text: {s}')
# 12 code-block width
inb=False
for i,l in enumerate(L,1):
    if l.startswith('```'): inb=not inb; continue
    if inb and len(l)>88: bad(f'wide code line {i}: {len(l)}')
print('lines',len(L),'bytes',len(t))
print('ISSUES',len(issues))
for x in issues: print(' -',x)
