# Policy Evaluation Verification

Verifies the FP16 and fixed-point Policy Evaluation
golden models in `sw/golden.py`.

Methods:
- Hand derived examples
- Analytic (linear algebra) solutions
- FP16 bit exact finite iteration comparisons
- I16/I32 fixed point rounding and saturation checks

Run:
python verification/policy_eval/verify_policy_independent.py

Result: all verification checks passed
