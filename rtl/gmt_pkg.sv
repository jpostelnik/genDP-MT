// GenDP-MT package: parameters (spec 3.2), encodings (spec 5, 6), shared types.
// Override any configuration parameter with a define: -DGMT_N_PE=4, -DGMT_L1_WAYS=8, and so on.
`ifndef GMT_N_PE
`define GMT_N_PE 64
`endif
`ifndef GMT_N_CTX
`define GMT_N_CTX 2
`endif
`ifndef GMT_L1_WAYS
`define GMT_L1_WAYS 4
`endif
`ifndef GMT_MSHR_PER_BANK
`define GMT_MSHR_PER_BANK 8
`endif
`ifndef GMT_HS_QUEUE
`define GMT_HS_QUEUE 8
`endif
`ifndef GMT_HS_PF_LINES
`define GMT_HS_PF_LINES 32
`endif
`ifndef GMT_SQ_PF_LINES
`define GMT_SQ_PF_LINES 4
`endif
`ifndef GMT_SPM_BANK_WORDS
`define GMT_SPM_BANK_WORDS 512
`endif
`ifndef GMT_LINK_DEPTH
`define GMT_LINK_DEPTH 20
`endif
`ifndef GMT_SQ_DEPTH
`define GMT_SQ_DEPTH 16
`endif
`ifndef GMT_LOOP_WORDS
`define GMT_LOOP_WORDS 6144
`endif
`ifndef GMT_CTRL_WORDS
`define GMT_CTRL_WORDS 256
`endif
`ifndef GMT_AC_CTRL_WORDS
`define GMT_AC_CTRL_WORDS 512
`endif
package gmt_pkg;
  // ---- Section 3.2 parameters
  parameter int N_PE          = `GMT_N_PE;
  parameter int N_CTX         = `GMT_N_CTX;
  parameter int N_BANK        = N_PE / 4;
  // Slices (spec/batched.md): the chain splits into N_SLICE arrays of SL_PE PEs that run their own
  // tasks when MODE.SPLIT is set, and joins into one array when it is clear. Each slice banks N_CTX
  // contexts; the host and L1 see N_SLICE * N_CTX, at most 8 (IRQ_STATUS has 8 bits of each kind).
`ifdef GMT_N_SLICE
  parameter int N_SLICE       = `GMT_N_SLICE;
`else
  parameter int N_SLICE       = (N_PE >= 16) ? ((8 / N_CTX < 4) ? 8 / N_CTX : 4) : 1;
`endif
  parameter int SL_PE         = N_PE / N_SLICE;
  parameter int SL_BANK       = N_BANK / N_SLICE;
  parameter int NG_CTX        = N_SLICE * N_CTX;
  // Default: 64 KB per bank up to 16 PEs, then 256 KB in all. At 64 PEs 16 KB banks lost nothing
  // against 64 KB (spec/pe64-evaluation.md Section 4).
`ifdef GMT_L1_BANK_BYTES
  parameter int L1_BANK_BYTES = `GMT_L1_BANK_BYTES;
`else
  parameter int L1_BANK_BYTES = (N_BANK > 4) ? 262144 / N_BANK : 65536;
`endif
  parameter int L1_WAYS       = `GMT_L1_WAYS;
  parameter int L1_LINE_BYTES = 64;
  parameter int MSHR_PER_BANK = `GMT_MSHR_PER_BANK;
  // Default: 2 per PE, at least 32. Each POA PE stores to its own row, so the lines in flight grow
  // with N_PE; 32 entries made POA 4x slower at 64 PEs (spec/pe64-evaluation.md Section 5).
`ifdef GMT_WCB_ENTRIES
  parameter int WCB_ENTRIES   = `GMT_WCB_ENTRIES;
`else
  parameter int WCB_ENTRIES   = (2 * N_PE > 32) ? 2 * N_PE : 32;
`endif
  parameter int HS_QUEUE      = `GMT_HS_QUEUE;
  parameter int HS_PF_LINES   = `GMT_HS_PF_LINES;
  parameter int SQ_PF_LINES   = `GMT_SQ_PF_LINES;
  parameter int SPM_BANK_WORDS = `GMT_SPM_BANK_WORDS;
  parameter int LINK_DEPTH    = `GMT_LINK_DEPTH;
  parameter int SQ_DEPTH      = `GMT_SQ_DEPTH;
  parameter int LOOP_WORDS    = `GMT_LOOP_WORDS;
  parameter int CTRL_WORDS    = `GMT_CTRL_WORDS;     // per PE; the largest program uses 132
  parameter int AC_CTRL_WORDS = `GMT_AC_CTRL_WORDS;  // in the AC
  parameter int COMP_WORDS    = 32;
  parameter int LUT_ENTRIES   = 256;
  parameter int AXI_DATA_W    = 128;
  parameter int ADDR_W        = 32;
  parameter int T_TAIL        = 16;
  parameter int SWITCH_LAT    = 16;
  parameter logic [3:0] AXI_CACHE = 4'b1111;

  // ---- derived widths
  parameter int CTX_W   = (N_CTX > 1) ? $clog2(N_CTX) : 1;
  parameter int GCTX_W  = (NG_CTX > 1) ? $clog2(NG_CTX) : 1;
  parameter int SL_W    = (N_SLICE > 1) ? $clog2(N_SLICE) : 1;
  parameter int PE_W    = (N_PE > 1) ? $clog2(N_PE) : 1;
  parameter int BANK_B  = (N_BANK > 1) ? $clog2(N_BANK) : 0;  // address bits
  parameter int BANK_W  = (N_BANK > 1) ? $clog2(N_BANK) : 1;  // index width
  parameter int BANK_C_W = $clog2(N_BANK + 1);                // a count of banks
  parameter int L1_SETS = L1_BANK_BYTES / (L1_LINE_BYTES * L1_WAYS);
  parameter int SET_W   = $clog2(L1_SETS);
  parameter int L1_TAG_W = 32 - 6 - BANK_B - SET_W;
  parameter int WAY_W   = $clog2(L1_WAYS);
  parameter int LINE_W  = 26;                       // addr[31:6]
  parameter int MSHR_W  = $clog2(MSHR_PER_BANK);
  parameter int WCB_W   = $clog2(WCB_ENTRIES);
  parameter int SQ_SLOTS = SQ_DEPTH / 4;            // 16-byte beats per read queue
  parameter int SQ_SLOT_W = $clog2(SQ_SLOTS);
  parameter int SQ_CNT_W = $clog2(SQ_DEPTH + 1);
  parameter int SQ_WP_W  = $clog2(SQ_DEPTH);
  parameter int SPM_A_W  = $clog2(SPM_BANK_WORDS);
  parameter int CTRL_A_W = $clog2(CTRL_WORDS);
  parameter int AC_CTRL_A_W = $clog2(AC_CTRL_WORDS);
  parameter int CODE_WORDS = (CTRL_WORDS > AC_CTRL_WORDS) ? CTRL_WORDS : AC_CTRL_WORDS;
  parameter int LD_A_W   = $clog2((CODE_WORDS > LUT_ENTRIES) ? CODE_WORDS : LUT_ENTRIES);  // loader
  parameter int COMP_A_W = $clog2(COMP_WORDS);
  parameter int LOOP_A_W = $clog2(LOOP_WORDS);
  parameter int LINK_P_W = $clog2(LINK_DEPTH);
  parameter int LINK_C_W = $clog2(LINK_DEPTH + 1);
  parameter int HSQ_W    = $clog2(HS_QUEUE);
  parameter int HSQ_C_W  = $clog2(HS_QUEUE + 1);
  // L1 requesters: group ports, then per slice HS plus AC, then TS
  parameter int N_REQ  = N_BANK + 2 * N_SLICE;
  parameter int REQ_W  = $clog2(N_REQ + 1);
  parameter int RTAG_W = 6;       // requester-private tag
  // AXI ids: reads 0..N_BANK-1 banks, N_BANK loader. Writes 0 WCB, 1 loader.
  parameter int AXI_ID_W = 5;
  parameter int N_RDC = N_BANK + 1;

  typedef logic [CTX_W-1:0] ctx_t;    // a context within a slice
  typedef logic [GCTX_W-1:0] gctx_t;  // a context as the host and L1 see it: slice * N_CTX + context
  // Modules convert with local functions gctx(s, c) and lctx(g): Yosys cannot call package functions.


  // ---- Section 4.1 formats
  parameter logic [1:0] FMT_I32 = 2'd0, FMT_I16 = 2'd1, FMT_F16 = 2'd2, FMT_I8 = 2'd3;

  // ---- Section 4.2 KMODE
  typedef struct packed {
    logic [3:0] lshift;
    logic [4:0] qshift;
    logic       sat;
  } kmode_t;

  // ---- Section 5.4 compute operations
  parameter logic [4:0] OP_ADD = 5'd0, OP_SUB = 5'd1, OP_MUL = 5'd2, OP_CARRY = 5'd3,
    OP_BORROW = 5'd4, OP_MAX = 5'd5, OP_MIN = 5'd6, OP_LSH16 = 5'd7, OP_RSH16 = 5'd8,
    OP_COPY = 5'd9, OP_MATCH = 5'd10, OP_LOG2 = 5'd11, OP_LOGSUM = 5'd12, OP_CMPGT = 5'd13,
    OP_CMPEQ = 5'd14, OP_NOP = 5'd15, OP_ACC = 5'd17, OP_HMAX = 5'd18, OP_PACK = 5'd19,
    OP_ABS = 5'd20;

  // ---- Section 5.5 operand addresses
  parameter logic [5:0] A_ZERO = 6'd32, A_SIN = 6'd33, A_SP0 = 6'd34, A_SP1 = 6'd35, A_SQ = 6'd36,
    A_SGW = 6'd37, A_SGV = 6'd38, A_SLAST = 6'd39, A_ACC0 = 6'd40, A_ACC1 = 6'd41, A_PEID = 6'd42,
    A_SW0 = 6'd43, A_SW1 = 6'd44;

  // ---- Section 5.2 compute slot
  typedef struct packed {
    logic [1:0] fmt;
    logic [4:0] op0;
    logic [4:0] op1;
    logic [4:0] op2;
    logic [5:0] in0;
    logic [5:0] in1;
    logic [5:0] in2;
    logic [5:0] in3;
    logic [5:0] in4;
    logic [5:0] in5;
    logic [5:0] out;
  } slot_t;
  parameter int SLOT_W = 59;

  // ---- Section 6.4 control operations
  parameter logic [4:0] C_ADD = 5'd0, C_SUB = 5'd1, C_ADDI = 5'd2, C_LUI = 5'd3, C_LI = 5'd4,
    C_MV = 5'd5, C_REP = 5'd6, C_CWAIT = 5'd7, C_BNE = 5'd8, C_BEQ = 5'd9, C_BGE = 5'd10,
    C_BLT = 5'd11, C_JMP = 5'd12, C_CSET = 5'd13, C_NOP = 5'd14, C_HALT = 5'd15, C_SYNC = 5'd17,
    C_YIELD = 5'd18, C_PESTART = 5'd19, C_PEWAIT = 5'd20, C_HS = 5'd21, C_TS = 5'd22,
    C_AND = 5'd23, C_SRLI = 5'd24;

  // ---- Section 6.5 locators
  parameter logic [3:0] L_RF = 4'd0, L_ARF = 4'd1, L_SPM = 4'd2, L_LUT = 4'd3, L_LINK = 4'd4,
    L_SQ = 4'd5, L_SQCFG = 4'd6, L_PECSR = 4'd7, L_HEAD = 4'd9, L_TAIL = 4'd10, L_LOOP = 4'd11,
    L_MEM = 4'd12, L_ACSR = 4'd13;

  // ---- Section 9.8 fault codes
  parameter logic [3:0] F_NONE = 4'd0, F_ILLEGAL_CTRL = 4'd1, F_ILLEGAL_COMP = 4'd2, F_WINDOW = 4'd3,
    F_AXI_ERR = 4'd4, F_WATCHDOG = 4'd5, F_IMAGE = 4'd6, F_ABORT = 4'd7;

  // ---- Section 10.2 context states
  parameter logic [3:0] CS_FREE = 4'd0, CS_LOADING = 4'd1, CS_READY = 4'd2, CS_RUNNING = 4'd3,
    CS_BLOCKED = 4'd4, CS_DRAIN = 4'd5, CS_DONE = 4'd6, CS_FAULT = 4'd7;

  // ---- scheduler and loader state machines
  typedef enum logic [2:0] { S_IDLE, S_RUN, S_WAIT, S_FLIP } sw_e;
  typedef enum logic [3:0] {
    L_IDLE, L_DESC, L_CHECK, L_HDR, L_HCHK, L_LOAD, L_DRAIN, L_FIN, L_FAIL, L_ST_AW, L_ST_W, L_ST_B
  } ld_e;

  // ---- control engine: one MV slot as seen by the PE or AC environment
  typedef struct packed {
    logic        valid;
    logic [3:0]  dst;
    logic [3:0]  src;
    logic [31:0] maddr;
    logic [5:0]  rreg;
    logic [1:0]  half;
    logic        fwd;
  } mv_t;

  // ---- L1 request and response
  typedef struct packed {
    logic              write;
    logic              pf;
    logic [31:0]       addr;
    logic [31:0]       wdata;
    logic [3:0]        be;
    gctx_t             ctx;
    logic [RTAG_W-1:0] tag;
  } l1_req_t;
  parameter int L1_REQ_W = 2 + 32 + 32 + 4 + GCTX_W + RTAG_W;

  typedef struct packed {
    gctx_t             ctx;
    logic [RTAG_W-1:0] tag;
    logic [127:0]      data;
  } l1_rsp_t;
  parameter int L1_RSP_W = GCTX_W + RTAG_W + 128;

endpackage
