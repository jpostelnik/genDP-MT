// FP16 oracle test (spec 14.1): compare gmt_f16_add and gmt_f16_mul with native _Float16.
// Hardware binary16 arithmetic on arm64 is IEEE round-to-nearest-even; sw/check_f16_oracle.py
// cross-checks this oracle against NumPy float16.
#include "Vf16_wrap.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <vector>
static inline uint16_t bits(_Float16 f){uint16_t u;memcpy(&u,&f,2);return u;}
static inline _Float16 flt(uint16_t u){_Float16 f;memcpy(&f,&u,2);return f;}
static inline bool isnan16(uint16_t u){return (u&0x7c00)==0x7c00 && (u&0x3ff);}
static uint64_t st=88172645463325252ull;
static inline uint64_t rnd(){st^=st<<13;st^=st>>7;st^=st<<17;return st;}
int main(int argc,char**argv){
  long n = argc>1? atol(argv[1]) : 10000000;
  FILE* dump = argc>2 ? fopen(argv[2],"wb") : nullptr;   // sample for the NumPy cross-check
  Vf16_wrap d; long bad=0,done=0;
  std::vector<uint16_t> sp={0,0x8000,1,0x8001,0x3ff,0x83ff,0x400,0x8400,0x7bff,0xfbff,0x7c00,0xfc00,0x7e00,0xfe00,0x7c01,0xfc01,0x7d00,0x3c00,0xbc00,0x3800,0x3555,0x0200,0x0001,0x4000,0x7800};
  auto check=[&](uint16_t a,uint16_t b){
    d.a=a; d.b=b; d.eval();
    uint16_t ea=bits(flt(a)+flt(b)), es=bits(flt(a)-flt(b)), em=bits(flt(a)*flt(b));
    if(isnan16(ea))ea=0x7e00; if(isnan16(es))es=0x7e00; if(isnan16(em))em=0x7e00;
    done++;
    if(dump && done<=4000000){uint16_t r[5]={a,b,d.radd,d.rsub,d.rmul};fwrite(r,2,5,dump);}
    if(d.radd!=ea||d.rsub!=es||d.rmul!=em){ if(bad<10)printf("a=%04x b=%04x add %04x/%04x sub %04x/%04x mul %04x/%04x\n",a,b,d.radd,ea,d.rsub,es,d.rmul,em); bad++; }
  };
  for(auto a:sp)for(auto b:sp)check(a,b);
  for(int a=0;a<65536;a+=1)for(auto b:sp){check(a,b);check(b,a);}
  for(long i=0;i<n;i++){uint64_t r=rnd();uint16_t a=r,b=r>>16;
    if((r>>32&7)==0){a=(a&0x83ff)|(((r>>40)&3)<<10);}          // subnormal-heavy
    if((r>>32&7)==1){b=(a&0xfc00)|(b&0x3ff);}                  // same exponent, cancellation
    check(a,b);}
  if(dump)fclose(dump);
  printf("f16: %ld pairs, %ld mismatches\n",done,bad);
  return bad!=0;
}
