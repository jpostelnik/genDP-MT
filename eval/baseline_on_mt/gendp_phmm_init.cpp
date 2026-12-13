// Row-0 value of GenDP's PairHMM: init = Upper_LOG2_accurate_phmm(2^127 / len_hap). The two functions below are copied
// verbatim from GenDP's gendp/phmm.cpp (lines 115-125) and the call from phmm_simulate (lines 132-133); nothing else.
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#define NUM_INTEGER_BITS 5
#define NUM_FRACTION_BITS 16
int Float2Fix_phmm(float exact_value) {
    if (exact_value == - std::numeric_limits<float>::infinity())
        return -pow(2, NUM_FRACTION_BITS+NUM_INTEGER_BITS);
    int result = (int)ceil(exact_value * pow(2, NUM_FRACTION_BITS));
        return result;
}
int Upper_LOG2_accurate_phmm(float num){
    float numLog2 = log(num) / log(2);
    int result = Float2Fix_phmm(numLog2);
    return result;
  }
int main(int argc, char** argv) {
    float INITIAL_CONDITION = (float)pow(2, 127);
    int len_hap = atoi(argv[1]);
    printf("%d\n", Upper_LOG2_accurate_phmm(INITIAL_CONDITION / len_hap));
}
