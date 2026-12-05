# Out-of-context build of one standalone DSP module: synthesis, place, route, reports.
#   vivado -mode batch -source synth_ooc.tcl -tclargs <top> <out_dir> [<parameter>=<value>]
# Clock 10 ns (100 MHz) on `clk`. Inputs and outputs are not constrained (the module is meant to sit between
# registers of the engine), so the timing is the register-to-register timing inside the module.
set top [lindex $argv 0]
set out [lindex $argv 1]
set here [file dirname [file normalize [info script]]]
set generic [lindex $argv 2]
set name $top
if {$generic ne ""} { set name ${top}_[string map {= {}} $generic] }
file mkdir $out
set_param general.maxThreads 8
read_verilog -sv [glob $here/*.sv]
# blocks of the engine that standalone modules use
read_verilog -sv [list $here/../src/nco_rom.sv $here/../src/sdp_ram.sv]
set opts [list -top $top -part xc7z010clg400-1 -mode out_of_context]
if {$generic ne ""} { lappend opts -generic $generic }
synth_design {*}$opts
create_clock -name clk -period 10.000 [get_ports clk]
opt_design
place_design
route_design
report_utilization -file $out/${name}_utilization.rpt
report_timing_summary -file $out/${name}_timing.rpt
set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
proc used {pat} { set c [get_cells -hier -filter $pat]; return [llength $c] }
set lut  [llength [get_cells -hier -filter {PRIMITIVE_GROUP == LUT || REF_NAME =~ RAM*D* || REF_NAME =~ SRL*}]]
set ff   [llength [get_cells -hier -filter {PRIMITIVE_GROUP == FLOP_LATCH || PRIMITIVE_GROUP == REGISTER}]]
set b36  [llength [get_cells -hier -filter {REF_NAME =~ RAMB36*}]]
set b18  [llength [get_cells -hier -filter {REF_NAME =~ RAMB18*}]]
set dsp  [llength [get_cells -hier -filter {REF_NAME =~ DSP48*}]]
set fh [open $out/${name}_summary.txt w]
puts $fh "$name WNS $wns WHS $whs LUT $lut FF $ff RAMB36 $b36 RAMB18 $b18 DSP $dsp"
close $fh
puts "OOC_DONE $name WNS $wns WHS $whs LUT $lut FF $ff RAMB36 $b36 RAMB18 $b18 DSP $dsp"
