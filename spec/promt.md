Goal: Create an accelrator based of gen-dp with the addition of Nussinov (RNA secondary structure prediction) and Policy Evaluation

Requirements:
  - Should be writen in system verilog
  - we should use one PE array
  - We should be able to dynamicaly switch between differnt dynamic programs
  - Allow for corse multithreading between DPs
  - Sram L1 memory and able to access L2 of chip
  - Allow for Int16/Int32/Float16 sized inputs
  - Add digrams for how this entire device works

Motivation:
    Gen-dp proves that there are differnt possible dynmaic programs for genomic processing. These have been proven as sepreate genomic dynmaic programs but we would like to have it as one device that can switch between.

Instructions
  1. Start by doing external research on GEN-db, course multithread,  Nussinov (RNA secondary structure prediction) and Policy Evaluation
  3. Generate the specification in spec/spec.md in this directory
  4. Validate the specification (scan for ambiguity, missing instructions, logical holes, etc.)
