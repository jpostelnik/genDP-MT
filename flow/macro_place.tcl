# ============================================================================
# macro_place.tcl  -- place the memory macros before standard-cell placement
#   Sourced by innovus_pnr_new.tcl after floorPlan; gmt_place_macros does the
#   work. At 64 PEs there are 724 macros (10 per PE, 5 per L1 bank, 2 for the
#   AC's control code, 2 for the loop FIFO), too many for place_opt_design to
#   place well on its own, and the chip is regular enough to place them by rule.
#
#   Every macro (flow/sram/*/*.lef) has its signal pins on its left edge and
#   its power straps (VDDCE, VDDPE, VSSE) running across it on M4, and allows
#   only R0, MX, MY, and R180. So macros are stacked in columns along the left
#   and right edges of a tile, pins facing the tile's logic: MY in a column on
#   the tile's left edge, R0 on its right edge. A tile that needs more than
#   one column per edge gets more, further in.
#
#   Tiles (GMT_MACRO_LAYOUT; default auto: chip if the design has PE and L1
#   bank macros in the ratio the RTL uses, 4 PEs per bank, else grid):
#     chip  gmt_top. A strip down the middle holds the L1: its banks in two
#           columns of N_BANK/2 rows, and the other macros (the AC's control
#           code, the loop FIFO) in a slot at the strip's top. Each side of the
#           strip has N_BANK/2 rows of 4 PE tiles, one row per group of 4 PEs
#           (one L1 port). PEs are in chain order: the chain runs down the left
#           side and back up the right, turning at alternate ends of each row,
#           so PE p and PE p+1 are always next to each other, and PE 0 and the
#           last PE, the chain's two ends at the loop FIFO, are both at the top
#           of the strip. The L1's write-combining buffer (GMT_MACRO_MID), which
#           talks to every bank, has a slot of its own across the middle of the
#           strip, between the upper and lower halves of the banks, sized for its
#           cell area at GMT_MACRO_MID_UTIL. The strip's width is the L1's and
#           the rest of the chip's share of the cell area, or what its macros
#           need if that is more.
#     grid  anything else, such as a block run: one tile per PE, one per L1
#           bank, and one for every other macro, in a grid over the core.
#           gmt_pe and gmt_ac are one tile.
#   Each PE, each bank, and the middle slot's instance get a soft guide
#   (createGuide) over their tile, so the placer puts logic next to its memories.
#   No rows in the channels between macro columns or in the slivers where two
#   halos face each other closer than two halos; gmt_macro_keepouts returns
#   the halos, channels, and slivers for the power stripes to avoid.
#
#   Environment:
#     GMT_MACRO_LAYOUT=auto     auto, chip, or grid
#     GMT_MACRO_HALO="5 2"      keep-out around each macro in um: on its pin
#                               edge (room to reach the pins), on its other
#                               edges. Rows are cut to the same outline.
#     GMT_MACRO_MID=u_l1/u_wcb  chip layout: the instance given the middle slot
#                               ("none" for no slot)
#     GMT_MACRO_MID_UTIL=0.6    its cell area over the slot's area
# ============================================================================

proc mp_env {name default} {
    expr {[info exists ::env($name)] && $::env($name) ne "" ? $::env($name) : $default}
}
set MP_LAYOUT [mp_env GMT_MACRO_LAYOUT auto]
lassign [mp_env GMT_MACRO_HALO "5 2"] MP_HALO_PIN MP_HALO
set MP_MARGIN  $MP_HALO                         ;# macro to tile edge
set MP_GAP     [expr {2.0 * $MP_HALO}]          ;# between macros stacked in a column
set MP_COL_GAP [expr {$MP_HALO_PIN + $MP_HALO + 10.0}] ;# between columns on one edge: halos plus a 10 um channel
set MP_MIN_LOGIC 40.0                           ;# narrowest logic area a guided tile may keep
set MP_MID      [mp_env GMT_MACRO_MID u_l1/u_wcb]
set MP_MID_UTIL [mp_env GMT_MACRO_MID_UTIL 0.6]

# One name from dbGet, which returns a list: a name with brackets in it comes
# back in braces.
proc mp_name {obj} { lindex [dbGet $obj.name] 0 }

# Macro instances: {ptr name cell w h}.
proc mp_macros {} {
    set ms {}
    foreach p [dbGet -e -p2 top.insts.cell.subClass block] {
        lappend ms [list $p [mp_name $p] [dbGet $p.cell.name] \
                        [dbGet $p.cell.size_x] [dbGet $p.cell.size_y]]
    }
    return $ms
}

# Which tile a macro belongs to, from its instance name:
#   {pe p <PE instance>}, {bank b <bank instance>}, or {other 0 {}}.
proc mp_cluster {name} {
    if {[regexp {^(.*?g_pe\[(\d+)\]\.u_pe)/} $name -> h i]}     { return [list pe $i $h] }
    if {[regexp {^(.*?g_bank\[(\d+)\]\.u_bank)/} $name -> h i]} { return [list bank $i $h] }
    return [list other 0 {}]
}

proc mp_snap {v grid origin} { expr {$origin + floor(($v - $origin) / $grid + 1e-6) * $grid} }

# A tile on the site and row grid (so its guide is on the manufacturing grid),
# kept inside the core. Tiles that share an edge still share it.
proc mp_snap_box {box} {
    global SITE_W ROW_H CORE_X0 CORE_Y0 CORE_X1 CORE_Y1
    lassign $box x0 y0 x1 y1
    set r {}
    foreach v [list $x0 $x1] {
        set v [expr {$CORE_X0 + round(($v - $CORE_X0) / $SITE_W) * $SITE_W}]
        lappend r [expr {min(max($v, $CORE_X0), $CORE_X1)}]
    }
    foreach v [list $y0 $y1] {
        set v [expr {$CORE_Y0 + round(($v - $CORE_Y0) / $ROW_H) * $ROW_H}]
        lappend r [expr {min(max($v, $CORE_Y0), $CORE_Y1)}]
    }
    lassign $r a c b d
    return [list $a $b $c $d]
}

# Stack macros in columns along a tile's left and right edges.
#   tile: {x0 y0 x1 y1}. Returns a dict:
#     place   {{ptr x y orient} ...}
#     width   width the columns take, margins included
#     logic   {x0 y0 x1 y1} between the columns
#     channels  {{x0 y0 x1 y1} ...} between two columns on one edge (routing
#             to the inner column's pins) and between two macros stacked in a
#             column: no rows, no power stripes
#   Errors if a macro is taller than the tile or the columns overlap.
proc mp_pack {tile macros} {
    global MP_MARGIN MP_GAP MP_COL_GAP MP_HALO_PIN MP_HALO SITE_W ROW_H CORE_X0 CORE_Y0
    lassign $tile x0 y0 x1 y1
    # Heights in whole rows, so every macro sits on the row grid and the fit
    # is exact: a macro takes ceil(h / row) rows, the gap below it as many as
    # MP_GAP needs.
    set top0  [mp_snap [expr {$y1 - $MP_MARGIN}] $ROW_H $CORE_Y0]
    set avail [expr {$top0 - ($y0 + $MP_MARGIN)}]
    set gq    [expr {ceil($MP_GAP / $ROW_H - 1e-9) * $ROW_H}]
    # Tallest first, then by cell and name, so like macros sit together.
    set ms [lsort -command {apply {{a b} {
        set d [expr {[lindex $b 4] - [lindex $a 4]}]
        if {$d != 0} { return [expr {$d > 0 ? 1 : -1}] }
        set d [string compare [lindex $a 2] [lindex $b 2]]
        if {$d != 0} { return $d }
        set na [lindex $a 1]; set nb [lindex $b 1]
        if {$na eq $nb} { return 0 }
        return [expr {[lindex [lsort -dictionary [list $na $nb]] 0] eq $na ? -1 : 1}]
    }}} $macros]
    # Columns: side (L or R), height used, width, macros top to bottom. Each
    # macro goes in the less full of the newest L and R columns; when neither
    # has room, a new pair opens further in.
    set cols {}
    set open {}
    foreach m $ms {
        set h [expr {ceil([lindex $m 4] / $ROW_H - 1e-9) * $ROW_H}]
        if {$h > $avail + 1e-6} { error "macro [lindex $m 1] ([lindex $m 2], [lindex $m 4] um tall) does not fit a tile [format %.2f $avail] um tall" }
        set best -1
        foreach i $open {
            set u [dict get [lindex $cols $i] used]
            set need [expr {$u == 0 ? $h : $u + $gq + $h}]
            if {$need <= $avail + 1e-6 && ($best < 0 || $u < $bu)} { set best $i; set bu $u }
        }
        if {$best < 0} {
            lappend cols [dict create side L used 0.0 width 0.0 items {}]
            lappend cols [dict create side R used 0.0 width 0.0 items {}]
            set open [list [expr {[llength $cols] - 2}] [expr {[llength $cols] - 1}]]
            set best [lindex $open 0]
        }
        set c [lindex $cols $best]
        set u [dict get $c used]
        dict set c used  [expr {$u == 0 ? $h : $u + $gq + $h}]
        dict set c width [expr {max([dict get $c width], [lindex $m 3])}]
        dict lappend c items $m
        lset cols $best $c
    }
    # x: L columns from the left edge, pins (MY: right edge) on the column's
    # inner side; R columns from the right edge, pins (R0: left edge) inner.
    # y: from the top of the tile down. Snapped to the site and row grid.
    set place {}
    set chans {}
    set xl [expr {$x0 + $MP_MARGIN}]
    set xr [expr {$x1 - $MP_MARGIN}]
    set lx0 $x0; set lx1 $x1
    set nl 0; set nr 0
    foreach c $cols {
        if {![llength [dict get $c items]]} continue
        set cw [dict get $c width]
        if {[dict get $c side] eq "L"} {
            if {$nl} { lappend chans [list [expr {$xl - $MP_COL_GAP}] $y0 $xl $y1] }
            set inner [expr {$xl + $cw}]
            set xl [expr {$inner + $MP_COL_GAP}]
            set lx0 [expr {$inner + $MP_HALO_PIN}]
            incr nl
        } else {
            if {$nr} { lappend chans [list $xr $y0 [expr {$xr + $MP_COL_GAP}] $y1] }
            set inner [expr {$xr - $cw}]
            set xr [expr {$inner - $MP_COL_GAP}]
            set lx1 [expr {$inner - $MP_HALO_PIN}]
            incr nr
        }
        set top $top0
        foreach m [dict get $c items] {
            lassign $m p name cell w h
            set y [expr {$top - ceil($h / $ROW_H - 1e-9) * $ROW_H}]
            if {[dict get $c side] eq "L"} {
                set x [mp_snap [expr {$inner - $w}] $SITE_W $CORE_X0]
                lappend place [list $p $x $y MY]
            } else {
                set x [mp_snap $inner $SITE_W $CORE_X0]
                lappend place [list $p $x $y R0]
            }
            set top [expr {$y - $gq}]
        }
    }
    # The logic area lies between the innermost columns' pin halos.
    if {$lx0 > $lx1 + 1e-6} {
        error "macros overflow a tile [format %.1f [expr {$x1 - $x0}]] um wide (they need [format %.1f [expr {($x1 - $x0) + $lx0 - $lx1}]] um)"
    }
    return [dict create place $place width [expr {($x1 - $x0) - ($lx1 - $lx0)}] logic [list $lx0 $y0 $lx1 $y1] \
                channels $chans]
}

# Width a set of macros needs when packed into a tile of this height.
proc mp_need_width {macros height} {
    if {![llength $macros]} { return 0.0 }
    dict get [mp_pack [list 0.0 0.0 1e6 $height] $macros] width
}

proc mp_sum {l} { set s 0.0; foreach a $l { set s [expr {$s + $a}] }; return $s }

# Cell area under a hierarchical instance, by name (each level compared whole;
# an hInst's own area is that of its floorplan box, not of its cells).
proc mp_hinst_area {path} {
    set h [dbGet top.hInst]
    set sofar ""
    foreach part [split $path /] {
        set sofar [expr {$sofar eq "" ? $part : "$sofar/$part"}]
        set next ""
        foreach c [dbGet -e $h.hInsts] {
            set n [mp_name $c]
            if {$n eq $sofar || $n eq $part} { set next $c; break }
        }
        if {$next eq ""} { return 0.0 }
        set h $next
    }
    return [mp_sum [dbGet -e $h.allTreeInsts.area]]
}

# ---------------- layouts: each returns {{tile macros guide} ...} ----------------

proc mp_layout_grid {core clusters} {
    lassign $core x0 y0 x1 y1
    set n [llength $clusters]
    set W [expr {$x1 - $x0}]; set H [expr {$y1 - $y0}]
    set cols [expr {max(1, int(round(sqrt($n * $W / $H))))}]
    set rows [expr {int(ceil(double($n) / $cols))}]
    set tw [expr {$W / $cols}]; set th [expr {$H / $rows}]
    set out {}
    set i 0
    foreach cl $clusters {
        lassign $cl key guide macros
        set c [expr {$i % $cols}]; set r [expr {$i / $cols}]
        set tile [list [expr {$x0 + $c * $tw}] [expr {$y1 - ($r + 1) * $th}] \
                       [expr {$x0 + ($c + 1) * $tw}] [expr {$y1 - $r * $th}]]
        lappend out [list $tile $macros $guide $key]
        incr i
    }
    puts "INFO: macro layout grid: [llength $clusters] tile(s), $cols x $rows, [format %.1f $tw] x [format %.1f $th] um"
    return $out
}

proc mp_layout_chip {core pes banks others} {
    global MP_MARGIN MP_MIN_LOGIC MP_MID MP_MID_UTIL SITE_W ROW_H CORE_X0
    lassign $core x0 y0 x1 y1
    set W [expr {$x1 - $x0}]; set H [expr {$y1 - $y0}]
    set npe [dict size $pes]; set nbank [dict size $banks]
    set R [expr {$nbank / 2}]
    set G [expr {$npe / $nbank}]

    # Strip width: its share of the cell area, or what its macros need.
    set a_tot [mp_sum [dbGet top.insts.area]]
    set pe0 [lindex [dict get $pes 0] 0]
    set a_pe [mp_hinst_area $pe0]
    if {$a_tot > 0 && $a_pe > 0 && $npe * $a_pe < $a_tot} {
        set ws_area [expr {$W * ($a_tot - $npe * $a_pe) / $a_tot}]
    } else {
        puts "WARN: no cell areas for the PEs ($pe0: $a_pe of $a_tot um2); sizing the strip by its macros alone"
        set ws_area 0.0
    }
    # Top slot: the tallest other macro in whole rows, its margins, and two
    # rows for snapping the slot's edges.
    set hc 0.0
    foreach m $others { set hc [expr {max($hc, (ceil([lindex $m 4] / $ROW_H - 1e-9) + 2) * $ROW_H + 2.0 * $MP_MARGIN)}] }
    # Middle slot: the strip's full width, tall enough for MP_MID's cells at
    # MP_MID_UTIL. Its height and the strip's width depend on each other (the
    # banks get what is left of the height), so iterate.
    set a_mid [expr {$MP_MID eq "none" ? 0.0 : [mp_hinst_area $MP_MID]}]
    if {$MP_MID ne "none" && $a_mid <= 0} { puts "WARN: no cells under $MP_MID; no middle slot" }
    set hm 0.0
    for {set it 0} {$it < 4} {incr it} {
        set rb [expr {($H - $hc - $hm) / $R}]
        set ws_bank 0.0
        dict for {b v} $banks { set ws_bank [expr {max($ws_bank, [mp_need_width [lindex $v 1] $rb] + $MP_MIN_LOGIC)}] }
        set ws_need [expr {max(2.0 * $ws_bank, [mp_need_width $others $hc])}]
        set ws [expr {max($ws_area, $ws_need)}]
        set ws [expr {ceil($ws / (2.0 * $SITE_W)) * 2.0 * $SITE_W}]
        if {$a_mid <= 0} break
        set hm [expr {(ceil($a_mid / $MP_MID_UTIL / $ws / $ROW_H - 1e-9) + 2) * $ROW_H}]
    }
    set tw [expr {($W - $ws) / 2.0 / $G}]
    set rh [expr {double($H) / $R}]
    puts [format "INFO: macro layout chip: %d PEs in %d rows of %d per side, %d banks; strip %.1f um wide (area share %.1f, macros need %.1f), PE tiles %.1f x %.1f um, bank tiles %.1f x %.1f um, top slot %.1f um, middle slot %.1f um (%s, %.0f um2 of cells)" \
              $npe $R $G $nbank $ws $ws_area $ws_need $tw $rh [expr {$ws / 2.0}] $rb $hc $hm $MP_MID $a_mid]
    if {$rb <= 0} { error "the middle slot ([format %.1f $hm] um) leaves no height for the L1 banks" }
    if {$tw <= 0} { error "the L1 strip ([format %.1f $ws] um) leaves no room for PEs in a core [format %.1f $W] um wide" }

    set sx0 [expr {$x0 + $G * $tw}]
    set sx1 [expr {$sx0 + $ws}]
    set sxm [expr {$sx0 + $ws / 2.0}]
    set out {}
    # PE tiles. Row r (from the top) holds group r on the left and group
    # 2R-1-r on the right. Column c counts from the strip outwards.
    for {set r 0} {$r < $R} {incr r} {
        set ty1 [expr {$y1 - $r * $rh}]
        set ty0 [expr {$y1 - ($r + 1) * $rh}]
        foreach side {L R} {
            if {$side eq "L"} {
                set g $r
                set outward [expr {$r % 2 == 0}]           ;# PE 4g at the strip, chain runs outwards
            } else {
                set g [expr {2 * $R - 1 - $r}]
                set outward [expr {($R - 1 - $r) % 2 == 0}]
            }
            for {set k 0} {$k < $G} {incr k} {
                set p [expr {$g * $G + $k}]
                set c [expr {$outward ? $k : $G - 1 - $k}]
                if {$side eq "L"} {
                    set tx1 [expr {$sx0 - $c * $tw}]; set tx0 [expr {$tx1 - $tw}]
                } else {
                    set tx0 [expr {$sx1 + $c * $tw}]; set tx1 [expr {$tx0 + $tw}]
                }
                if {![dict exists $pes $p]} { error "no macros for PE $p" }
                lassign [dict get $pes $p] guide macros
                lappend out [list [list $tx0 $ty0 $tx1 $ty1] $macros $guide pe$p]
            }
        }
    }
    # Bank tiles: row r of the strip, under the top slot; the left one is
    # bank r (next to group r), the right one bank 2R-1-r. The middle slot
    # sits under the first R/2 rows.
    set by1 [expr {$y1 - $hc}]
    set rm [expr {$R / 2}]
    for {set r 0} {$r < $R} {incr r} {
        set ty1 [expr {$by1 - $r * $rb - ($r >= $rm ? $hm : 0.0)}]
        set ty0 [expr {$ty1 - $rb}]
        foreach {b tx0 tx1} [list $r $sx0 $sxm [expr {2 * $R - 1 - $r}] $sxm $sx1] {
            if {![dict exists $banks $b]} { error "no macros for L1 bank $b" }
            lassign [dict get $banks $b] guide macros
            lappend out [list [list $tx0 $ty0 $tx1 $ty1] $macros $guide bank$b]
        }
    }
    if {[llength $others]} {
        lappend out [list [list $sx0 $by1 $sx1 $y1] $others {} top_slot]
    }
    if {$hm > 0} {
        set my1 [expr {$by1 - $rm * $rb}]
        lappend out [list [list $sx0 [expr {$my1 - $hm}] $sx1 $my1] {} $MP_MID mid_slot]
    }
    return $out
}

# Every macro's box grown by its halo, the outline its rows are cut to, and
# the channels with no rows, for keeping power stripes on layers under the
# macros' obstructions out of them while still crossing every row that is left.
# Each macro's halo outline, by orientation (the pin edge is left in R0, MX).
proc mp_halo_boxes {} {
    global MP_HALO_PIN MP_HALO
    set boxes {}
    foreach p [dbGet -e -p2 top.insts.cell.subClass block] {
        lassign [lindex [dbGet $p.box] 0] a b c e
        set pin_left [expr {[dbGet $p.orient] in {R0 MX}}]
        set l [expr {$pin_left ? $MP_HALO_PIN : $MP_HALO}]
        set r [expr {$pin_left ? $MP_HALO : $MP_HALO_PIN}]
        lappend boxes [list [expr {$a - $l}] [expr {$b - $MP_HALO}] [expr {$c + $r}] [expr {$e + $MP_HALO}]]
    }
    return $boxes
}

# Slivers: where two halo outlines face each other closer than two halos
# (stacked macros in a column, macros on either side of a tile edge), the
# strip between them, over the span both share. Snapping to rows leaves
# these 0 to 1.3 um tall: too thin for cells, and a rail or stripe piece
# there reaches nothing.
proc mp_slivers {halos} {
    global MP_HALO
    set lim [expr {2.0 * $MP_HALO}]
    set hs [lsort -real -index 0 $halos]
    set n [llength $hs]
    set out {}
    for {set i 0} {$i < $n} {incr i} {
        lassign [lindex $hs $i] ax0 ay0 ax1 ay1
        for {set j [expr {$i + 1}]} {$j < $n} {incr j} {
            lassign [lindex $hs $j] bx0 by0 bx1 by1
            if {$bx0 >= $ax1 + $lim} break
            set ox0 [expr {max($ax0, $bx0)}]; set ox1 [expr {min($ax1, $bx1)}]
            set oy0 [expr {max($ay0, $by0)}]; set oy1 [expr {min($ay1, $by1)}]
            if {$ox1 - $ox0 > 1e-6} {
                # One above the other.
                if {$by0 >= $ay1 - 1e-6 && $by0 - $ay1 < $lim} { lappend out [list $ox0 $ay1 $ox1 $by0] }
                if {$ay0 >= $by1 - 1e-6 && $ay0 - $by1 < $lim} { lappend out [list $ox0 $by1 $ox1 $ay0] }
            } elseif {$oy1 - $oy0 > 1e-6 && $bx0 >= $ax1 - 1e-6 && $bx0 - $ax1 < $lim} {
                # Side by side (sorted by left edge, so b is on the right).
                lappend out [list $ax1 $oy0 $bx0 $oy1]
            }
        }
    }
    # Drop zero-size slivers (halos that touch).
    set keep {}
    foreach b $out {
        lassign $b x0 y0 x1 y1
        if {$x1 - $x0 > 1e-3 && $y1 - $y0 > 1e-3} { lappend keep $b }
    }
    return $keep
}

proc gmt_macro_keepouts {} {
    set boxes [mp_halo_boxes]
    if {[info exists ::MP_CHANNELS]} { set boxes [concat $boxes $::MP_CHANNELS] }
    return $boxes
}

# ---------------- the step ----------------

proc gmt_place_macros {report} {
    global MP_LAYOUT MP_HALO_PIN MP_HALO MP_MIN_LOGIC SITE_W ROW_H CORE_X0 CORE_Y0 CORE_X1 CORE_Y1 CORE_SITE
    set ms [mp_macros]
    if {![llength $ms]} { puts "INFO: no macros to place"; return }
    lassign [lindex [dbGet top.fPlan.coreBox] 0] cx0 cy0 cx1 cy1
    set CORE_X0 $cx0; set CORE_Y0 $cy0; set CORE_X1 $cx1; set CORE_Y1 $cy1
    set site [dbGet -p head.sites.name $CORE_SITE]
    set SITE_W [dbGet $site.size_x]
    set ROW_H  [dbGet $site.size_y]

    # Group by PE, by bank, and the rest.
    set pes [dict create]; set banks [dict create]; set others {}
    foreach m $ms {
        lassign [mp_cluster [lindex $m 1]] kind i guide
        switch $kind {
            pe   { if {![dict exists $pes $i]}   { dict set pes $i   [list $guide {}] }
                   dict set pes $i [list $guide [concat [lindex [dict get $pes $i] 1] [list $m]]] }
            bank { if {![dict exists $banks $i]} { dict set banks $i [list $guide {}] }
                   dict set banks $i [list $guide [concat [lindex [dict get $banks $i] 1] [list $m]]] }
            default { lappend others $m }
        }
    }
    set npe [dict size $pes]; set nbank [dict size $banks]
    puts "INFO: [llength $ms] macros: $npe PEs, $nbank L1 banks, [llength $others] other"

    set layout $MP_LAYOUT
    set chip_ok [expr {$npe > 0 && $nbank >= 2 && $nbank % 2 == 0 && $npe % $nbank == 0 && $npe / $nbank == 4}]
    if {$layout eq "auto"} { set layout [expr {$chip_ok ? "chip" : "grid"}] }
    set core [list $cx0 $cy0 $cx1 $cy1]
    if {$layout eq "chip"} {
        if {!$chip_ok} { error "GMT_MACRO_LAYOUT=chip needs 4 PEs per L1 bank and an even number of banks (have $npe PEs, $nbank banks)" }
        set tiles [mp_layout_chip $core $pes $banks $others]
    } elseif {$layout eq "grid"} {
        set clusters {}
        foreach i [lsort -integer [dict keys $pes]]   { lassign [dict get $pes $i] g l;   lappend clusters [list pe$i $g $l] }
        foreach i [lsort -integer [dict keys $banks]] { lassign [dict get $banks $i] g l; lappend clusters [list bank$i $g $l] }
        if {[llength $others]} { lappend clusters [list other {} $others] }
        set tiles [mp_layout_grid $core $clusters]
    } else {
        error "GMT_MACRO_LAYOUT must be auto, chip, or grid, not '$MP_LAYOUT'"
    }

    # Pack every tile, place, fix, and guide.
    set rows {}
    set tiles_done {}
    set chans {}
    set nplaced 0
    foreach t $tiles {
        lassign $t tile macros guide key
        set tile [mp_snap_box $tile]
        if {[catch {mp_pack $tile $macros} res]} { error "tile $key: $res" }
        set lg [dict get $res logic]
        if {$guide ne "" && [lindex $lg 2] - [lindex $lg 0] < $MP_MIN_LOGIC} {
            puts "WARN: tile $key keeps only [format %.1f [expr {[lindex $lg 2] - [lindex $lg 0]}]] um for logic between its macro columns"
        }
        foreach pl [dict get $res place] {
            lassign $pl p x y o
            placeInstance [mp_name $p] $x $y $o -fixed
            incr nplaced
            lappend rows [list $key $p]
        }
        set chans [concat $chans [dict get $res channels]]
        if {$guide ne ""} { createGuide $guide {*}$tile }
        lappend tiles_done [list $key $tile $guide]
    }

    # Halo, then cut the rows under each macro to the same outline, so endcaps
    # land at the halo's edge. Halo sides are given for R0 and follow the
    # macro's orientation; the pin edge is the left one in R0.
    addHaloToBlock $MP_HALO_PIN $MP_HALO $MP_HALO $MP_HALO -allMacro
    foreach m $ms {
        set p [lindex $m 0]
        set o [dbGet $p.orient]
        set lg [expr {$o in {R0 MX} ? $MP_HALO_PIN : $MP_HALO}]
        set rg [expr {$o in {R0 MX} ? $MP_HALO : $MP_HALO_PIN}]
        cutRow -object [mp_name $p] -leftGap $lg -rightGap $rg -topGap $MP_HALO -bottomGap $MP_HALO
    }
    # No rows in the channels between columns or in the slivers between
    # facing halos: rail pieces there would be too short for a stripe to
    # reach. gmt_macro_keepouts keeps stripes out of them too.
    set slivers [mp_slivers [mp_halo_boxes]]
    puts "INFO: [llength $chans] channels, [llength $slivers] slivers between macro halos"
    set chans [concat $chans $slivers]
    set ::MP_CHANNELS $chans
    foreach c $chans { cutRow -area $c }

    # Checks: every macro placed, fixed, inside the core, and none overlapping.
    set boxes {}
    set bad 0
    foreach m $ms {
        set p [lindex $m 0]
        if {[dbGet $p.pStatus] ne "fixed"} { puts "ERROR: macro [lindex $m 1] is [dbGet $p.pStatus]"; incr bad }
        lassign [lindex [dbGet $p.box] 0] bx0 by0 bx1 by1
        if {$bx0 < $cx0 - 1e-6 || $by0 < $cy0 - 1e-6 || $bx1 > $cx1 + 1e-6 || $by1 > $cy1 + 1e-6} {
            puts "ERROR: macro [lindex $m 1] at {$bx0 $by0 $bx1 $by1} is outside the core"; incr bad
        }
        lappend boxes [list $bx0 $by0 $bx1 $by1 [lindex $m 1]]
    }
    set boxes [lsort -real -index 0 $boxes]
    set n [llength $boxes]
    for {set i 0} {$i < $n} {incr i} {
        lassign [lindex $boxes $i] ax0 ay0 ax1 ay1 an
        for {set j [expr {$i + 1}]} {$j < $n} {incr j} {
            lassign [lindex $boxes $j] bx0 by0 bx1 by1 bn
            if {$bx0 >= $ax1 - 1e-6} break
            if {$by0 < $ay1 - 1e-6 && $ay0 < $by1 - 1e-6} { puts "ERROR: macros $an and $bn overlap"; incr bad }
        }
    }

    # Report: the layout, then one line per macro.
    set fh [open $report w]
    puts $fh "# macro placement: layout $layout, [llength $ms] macros, core {$cx0 $cy0 $cx1 $cy1}"
    puts $fh "# halo $MP_HALO_PIN um on the pin edge, $MP_HALO um elsewhere; problems: $bad"
    puts $fh "# tile    llx  lly  urx  ury  guide"
    foreach t $tiles_done {
        lassign $t key tile guide
        puts $fh [format "tile %-9s %9.2f %9.2f %9.2f %9.2f  %s" $key {*}$tile $guide]
    }
    puts $fh "# macro  tile  instance  cell  llx  lly  urx  ury  orient"
    foreach r $rows {
        lassign $r key p
        lassign [lindex [dbGet $p.box] 0] bx0 by0 bx1 by1
        puts $fh [format "macro %-9s %s %s %.3f %.3f %.3f %.3f %s" $key [mp_name $p] [dbGet $p.cell.name] $bx0 $by0 $bx1 $by1 [dbGet $p.orient]]
    }
    close $fh
    if {$bad} { error "macro placement: $bad problem(s); see the messages above and $report" }
    puts "INFO: placed and fixed $nplaced macros ($layout layout); report $report"
}
