// Cycle-level model of the elastic chain running the Nussinov column stream.
// Stage p pops header + (A_j + p) words, forwarding each, then is busy T cycles, then pushes its own word.
#include <stdio.h>
#include <stdlib.h>
typedef struct {int cnt;} F;
int main(int ac,char**av){
 int n=atoi(av[1]),P=atoi(av[2]),D=atoi(av[3]),T=atoi(av[4]),B=atoi(av[5]);
 int R=2*P,npad=(n+R-1)/R*R; long long cycles=0;
 int *fifo=calloc(P+1,sizeof(int)); int *ph=calloc(P,sizeof(int)),*rem=calloc(P,sizeof(int)),*col=calloc(P,sizeof(int));
 for(int b=npad/R-1;b>=0;b--){
  int itop=b*R,ibot=itop+R-1,ncol=n-itop; if(ncol<=0)continue;
  #define AJ(c) ({int j=itop+(c); j>ibot?(j/2-(ibot+1)/2+1):0;})
  for(int p=0;p<=P;p++)fifo[p]=0;
  for(int p=0;p<P;p++){ph[p]=0;rem[p]=1;col[p]=0;}
  int hc=0,hr=1+AJ(0); int done=0;
  while(done<P){
   cycles++;
   int pop[P+1],push[P+1];
   for(int p=0;p<=P;p++){pop[p]=0;push[p]=0;}
   for(int p=P-1;p>=0;p--){
    if(col[p]>=ncol)continue;
    int outok=(p==P-1)||fifo[p+1]<D;
    if(ph[p]==0||ph[p]==1){
     if(fifo[p]>0&&outok){pop[p]=1;push[p+1]=1;rem[p]--;
      if(rem[p]==0){ if(ph[p]==0){ph[p]=1;rem[p]=AJ(col[p])+p; if(rem[p]==0){ph[p]=2;rem[p]=T;}} else {ph[p]=2;rem[p]=T;} } }
    } else if(ph[p]==2){ if(--rem[p]<=0)ph[p]=3; }
    else if(ph[p]==3){ if(outok){push[p+1]=1;col[p]++;ph[p]=0;rem[p]=1; if(col[p]>=ncol)done++;} }
   }
   if(hc<ncol&&fifo[0]<D){push[0]=1;if(--hr==0){hc++;if(hc<ncol)hr=1+AJ(hc);}}
   for(int p=0;p<=P;p++){fifo[p]+=push[p]-pop[p];}
   fifo[P]=0;
  }
  cycles+=B;
 }
 double macs=(double)n*((double)n*n-1)/6.0;
 printf("n=%5d P=%3d linkD=%2d tail=%2d  cycles=%10lld  util=%5.1f%%  MAC/cyc=%6.1f of %d\n",n,P,D,T,cycles,100*macs/(cycles*4.0*P),macs/cycles,4*P);
}
