# Dump the package pin table of the target part to CSV: ball, bank, pin function, site (blank for PS / power pins),
# and the package delay (MIN_DELAY / MAX_DELAY property of the package pin; 7 series gives femtoseconds, the CSV
# stores picoseconds with one decimal; blank where Vivado has none).
# Usage: vivado -mode batch -source dump_package.tcl -tclargs <out.csv>
# Result is committed as rtl/fpga/clg400_pins.csv; gen_pinmap.py reads it (no Vivado needed to regenerate docs).
set out [lindex $argv 0]
link_design -part xc7z010clg400-1 -name pkg
set f [open $out w]
puts $f "ball,bank,function,site,min_delay_ps,max_delay_ps"
foreach p [lsort [get_package_pins]] {
  set s [get_sites -of_objects $p -quiet]
  set sn ""
  if {[llength $s]} { set sn [get_property NAME $s] }
  set dmin ""; set dmax ""
  catch {
    set a [get_property MIN_DELAY $p]
    set b [get_property MAX_DELAY $p]
    if {$a ne "" && $b ne ""} { set dmin [format %.1f [expr {$a / 1000.0}]]; set dmax [format %.1f [expr {$b / 1000.0}]] }
  }
  puts $f "[get_property NAME $p],[get_property BANK $p],[get_property PIN_FUNC $p],$sn,$dmin,$dmax"
}
close $f
