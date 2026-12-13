
## N_PE = 16, L2 latency = 1 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 79159 | 0.7% | 67.0% | 1 |
| policy F16 | 22214 | 7.4% | 25.4% | 1 |
| policy I32 | 13813 | 11.1% | 14.9% | 1 |
| bsw | 14501 | 0.8% | 56.5% | 1 |
| pairhmm | 28056 | 0.7% | 65.9% | 1 |
| chain | 256046 | 2.9% | 23.8% | 1 |
| poa | 106058 | 0.1% | 15.8% | 1 |

Upper bound on two-context gain, N_PE = 16, L2 latency = 1 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.007 | 1.022 | 1.023 | 1.007 | 1.007 | 1.025 | 1.003 |
| policy F16 | 1.022 | 1.080 | 1.097 | 1.051 | 1.038 | 1.034 | 1.014 |
| policy I32 | 1.023 | 1.097 | 1.125 | 1.062 | 1.043 | 1.035 | 1.014 |
| bsw | 1.007 | 1.051 | 1.062 | 1.008 | 1.007 | 1.029 | 1.002 |
| pairhmm | 1.007 | 1.038 | 1.043 | 1.007 | 1.007 | 1.028 | 1.002 |
| chain | 1.025 | 1.034 | 1.035 | 1.029 | 1.028 | 1.030 | 1.021 |
| poa | 1.003 | 1.014 | 1.014 | 1.002 | 1.002 | 1.021 | 1.001 |

## N_PE = 16, L2 latency = 50 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 79031 | 1.2% | 67.1% | 1 |
| policy F16 | 22409 | 8.5% | 25.2% | 1 |
| policy I32 | 13771 | 10.3% | 14.9% | 1 |
| bsw | 14708 | 2.1% | 55.7% | 1 |
| pairhmm | 28301 | 1.5% | 65.4% | 1 |
| chain | 268344 | 6.9% | 22.7% | 1 |
| poa | 106345 | 0.3% | 15.8% | 1 |

Upper bound on two-context gain, N_PE = 16, L2 latency = 50 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.012 | 1.029 | 1.026 | 1.014 | 1.013 | 1.059 | 1.007 |
| policy F16 | 1.029 | 1.093 | 1.101 | 1.064 | 1.048 | 1.076 | 1.018 |
| policy I32 | 1.026 | 1.101 | 1.115 | 1.065 | 1.046 | 1.051 | 1.015 |
| bsw | 1.014 | 1.064 | 1.065 | 1.022 | 1.018 | 1.055 | 1.006 |
| pairhmm | 1.013 | 1.048 | 1.046 | 1.018 | 1.015 | 1.068 | 1.006 |
| chain | 1.059 | 1.076 | 1.051 | 1.055 | 1.068 | 1.074 | 1.053 |
| poa | 1.007 | 1.018 | 1.015 | 1.006 | 1.006 | 1.053 | 1.003 |

## N_PE = 16, L2 latency = 200 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 82532 | 2.9% | 64.2% | 1 |
| policy F16 | 22813 | 9.8% | 24.7% | 1 |
| policy I32 | 14331 | 13.1% | 14.3% | 1 |
| bsw | 15684 | 5.9% | 52.2% | 1 |
| pairhmm | 29372 | 4.0% | 63.0% | 1 |
| chain | 305994 | 18.4% | 19.9% | 1 |
| poa | 107256 | 1.2% | 15.7% | 1 |

Upper bound on two-context gain, N_PE = 16, L2 latency = 200 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.030 | 1.046 | 1.046 | 1.035 | 1.033 | 1.177 | 1.020 |
| policy F16 | 1.046 | 1.109 | 1.125 | 1.089 | 1.070 | 1.075 | 1.028 |
| policy I32 | 1.046 | 1.125 | 1.151 | 1.103 | 1.075 | 1.047 | 1.027 |
| bsw | 1.035 | 1.089 | 1.103 | 1.062 | 1.049 | 1.051 | 1.018 |
| pairhmm | 1.033 | 1.070 | 1.075 | 1.049 | 1.042 | 1.096 | 1.018 |
| chain | 1.177 | 1.075 | 1.047 | 1.051 | 1.096 | 1.225 | 1.161 |
| poa | 1.020 | 1.028 | 1.027 | 1.018 | 1.018 | 1.161 | 1.012 |

## N_PE = 16, L2 latency = 800 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 168423 | 24.0% | 31.5% | 1 |
| policy F16 | 34652 | 36.9% | 16.3% | 1 |
| policy I32 | 19436 | 34.0% | 10.6% | 1 |
| bsw | 19884 | 24.6% | 41.2% | 1 |
| pairhmm | 34772 | 16.5% | 53.2% | 1 |
| chain | 456594 | 45.3% | 13.4% | 1 |
| poa | 112567 | 5.0% | 14.9% | 1 |

Upper bound on two-context gain, N_PE = 16, L2 latency = 800 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.316 | 1.206 | 1.115 | 1.118 | 1.206 | 1.369 | 1.196 |
| policy F16 | 1.206 | 1.586 | 1.559 | 1.480 | 1.364 | 1.076 | 1.143 |
| policy I32 | 1.115 | 1.559 | 1.514 | 1.413 | 1.295 | 1.043 | 1.102 |
| bsw | 1.118 | 1.480 | 1.413 | 1.326 | 1.241 | 1.044 | 1.086 |
| pairhmm | 1.206 | 1.364 | 1.295 | 1.241 | 1.197 | 1.076 | 1.083 |
| chain | 1.369 | 1.076 | 1.043 | 1.044 | 1.076 | 1.828 | 1.247 |
| poa | 1.196 | 1.143 | 1.102 | 1.086 | 1.083 | 1.247 | 1.052 |

## N_PE = 64, L2 latency = 1 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 39160 | 0.8% | 48.4% | 1 |
| policy F16 | 17852 | 11.1% | 7.9% | 1 |
| policy I32 | 12501 | 10.2% | 4.2% | 1 |
| bsw | 17431 | 1.2% | 47.0% | 1 |
| pairhmm | 32189 | 0.9% | 57.3% | 1 |
| chain | 447965 | 1.6% | 13.6% | 1 |
| poa | 109992 | 0.1% | 15.3% | 1 |

Upper bound on two-context gain, N_PE = 64, L2 latency = 1 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.008 | 1.042 | 1.031 | 1.009 | 1.008 | 1.016 | 1.003 |
| policy F16 | 1.042 | 1.124 | 1.120 | 1.066 | 1.047 | 1.020 | 1.017 |
| policy I32 | 1.031 | 1.120 | 1.114 | 1.052 | 1.036 | 1.019 | 1.012 |
| bsw | 1.009 | 1.066 | 1.052 | 1.012 | 1.010 | 1.016 | 1.003 |
| pairhmm | 1.008 | 1.047 | 1.036 | 1.010 | 1.009 | 1.016 | 1.003 |
| chain | 1.016 | 1.020 | 1.019 | 1.016 | 1.016 | 1.016 | 1.013 |
| poa | 1.003 | 1.017 | 1.012 | 1.003 | 1.003 | 1.013 | 1.001 |

## N_PE = 64, L2 latency = 50 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 39528 | 1.0% | 47.9% | 1 |
| policy F16 | 18090 | 11.3% | 7.8% | 1 |
| policy I32 | 12558 | 12.0% | 4.1% | 1 |
| bsw | 17782 | 2.3% | 46.1% | 1 |
| pairhmm | 32434 | 1.5% | 56.9% | 1 |
| chain | 460260 | 1.6% | 13.3% | 1 |
| poa | 110232 | 0.3% | 15.2% | 1 |

Upper bound on two-context gain, N_PE = 64, L2 latency = 50 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.010 | 1.044 | 1.038 | 1.014 | 1.012 | 1.016 | 1.005 |
| policy F16 | 1.044 | 1.127 | 1.131 | 1.073 | 1.052 | 1.020 | 1.019 |
| policy I32 | 1.038 | 1.131 | 1.137 | 1.068 | 1.046 | 1.019 | 1.015 |
| bsw | 1.014 | 1.073 | 1.068 | 1.023 | 1.018 | 1.016 | 1.006 |
| pairhmm | 1.012 | 1.052 | 1.046 | 1.018 | 1.015 | 1.016 | 1.006 |
| chain | 1.016 | 1.020 | 1.019 | 1.016 | 1.016 | 1.016 | 1.013 |
| poa | 1.005 | 1.019 | 1.015 | 1.006 | 1.006 | 1.013 | 1.003 |

## N_PE = 64, L2 latency = 200 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 40963 | 2.3% | 46.3% | 1 |
| policy F16 | 18493 | 13.4% | 7.7% | 1 |
| policy I32 | 13063 | 15.1% | 4.0% | 1 |
| bsw | 18590 | 5.4% | 44.1% | 1 |
| pairhmm | 33279 | 3.7% | 55.4% | 1 |
| chain | 497910 | 8.8% | 12.3% | 1 |
| poa | 113292 | 1.0% | 14.8% | 1 |

Upper bound on two-context gain, N_PE = 64, L2 latency = 200 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.024 | 1.061 | 1.057 | 1.034 | 1.030 | 1.082 | 1.014 |
| policy F16 | 1.061 | 1.155 | 1.164 | 1.104 | 1.077 | 1.037 | 1.028 |
| policy I32 | 1.057 | 1.164 | 1.177 | 1.104 | 1.074 | 1.026 | 1.025 |
| bsw | 1.034 | 1.104 | 1.104 | 1.057 | 1.045 | 1.037 | 1.017 |
| pairhmm | 1.030 | 1.077 | 1.074 | 1.045 | 1.038 | 1.067 | 1.016 |
| chain | 1.082 | 1.037 | 1.026 | 1.037 | 1.067 | 1.097 | 1.079 |
| poa | 1.014 | 1.028 | 1.025 | 1.017 | 1.016 | 1.079 | 1.010 |

## N_PE = 64, L2 latency = 800 cycles, one context

| kernel | cycles | idle (no bundle issued) | compute util | switches |
|---|---|---|---|---|
| nussinov | 108998 | 18.3% | 17.4% | 1 |
| policy F16 | 20429 | 19.2% | 6.9% | 1 |
| policy I32 | 14947 | 24.3% | 3.5% | 1 |
| bsw | 21520 | 15.8% | 38.1% | 1 |
| pairhmm | 36879 | 11.5% | 50.0% | 1 |
| chain | 648810 | 30.0% | 9.4% | 1 |
| poa | 419892 | 31.8% | 4.0% | 1 |

Upper bound on two-context gain, N_PE = 64, L2 latency = 800 (row kernel + column kernel):

| | nussinov | policy F16 | policy I32 | bsw | pairhmm | chain | poa |
|---|---|---|---|---|---|---|---|
| nussinov | 1.224 | 1.187 | 1.137 | 1.197 | 1.198 | 1.168 | 1.260 |
| policy F16 | 1.187 | 1.237 | 1.271 | 1.212 | 1.166 | 1.031 | 1.049 |
| policy I32 | 1.137 | 1.271 | 1.320 | 1.239 | 1.178 | 1.023 | 1.036 |
| bsw | 1.197 | 1.212 | 1.239 | 1.188 | 1.150 | 1.033 | 1.051 |
| pairhmm | 1.198 | 1.166 | 1.178 | 1.150 | 1.129 | 1.057 | 1.088 |
| chain | 1.168 | 1.031 | 1.023 | 1.033 | 1.057 | 1.429 | 1.443 |
| poa | 1.260 | 1.049 | 1.036 | 1.051 | 1.088 | 1.443 | 1.467 |
