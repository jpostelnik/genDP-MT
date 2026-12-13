# Nussinov Verification

Verifies the Nussinov golden model in `sw/golden.py`
using a brute force checker rather than dynamic programming.

Tests:
- 6 hand verified examples
- 4,092 exhaustive short sequence cases
- 200 randomized longer sequence cases
- Every relevant DP table entry

Run:
python verification/nussinov/verify_nussinov_independent.py

Result: 
- 4,298 cases passed
- no mismatches
