# gmt_skid.sv

A two-entry elastic register slice. Every output is a flop, so it isolates timing on both sides without
losing throughput.

- **Spec:** 13.5.
- **Instantiated by:** `gmt_axi_m`, `gmt_l1_inq`. **Parameter:** `W`, data width.

## Ports

`s_valid_i`, `s_ready_o`, `s_data_i` upstream. `m_valid_o`, `m_ready_i`, `m_data_o` downstream.
`buf_v_o`, `buf_o` show the second entry, so `gmt_l1_inq` can tell what its slices hold.

## How it works

Normally data passes through the output register. If the output stalls in the cycle a word arrives, the
word goes to `buf_q`, and `s_ready_o` falls. When the output drains, `buf_q` moves up and `s_ready_o`
rises. Two entries are enough because `s_ready_o` is registered and lags by one cycle.

**Tested by:** `tb/leaf/tb_fifo.cpp`, against a shadow queue, including that the output holds under stall.
