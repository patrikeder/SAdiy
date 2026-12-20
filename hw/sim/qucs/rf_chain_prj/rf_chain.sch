<Qucs Schematic 26.2.0>
<Properties>
  <View=-47,21,2139,1661,1.00999,0,778>
  <Grid=10,10,1>
  <DataSet=rf_chain.dat>
  <DataDisplay=rf_chain.dpl>
  <OpenDisplay=0>
  <Script=rf_chain.m>
  <RunScript=0>
  <showFrame=0>
  <FrameText0=Title>
  <FrameText1=Drawn By:>
  <FrameText2=Date:>
  <FrameText3=Revision:>
</Properties>
<Symbol>
</Symbol>
<Components>
  <Vac V1 1 80 360 22 -26 0 1 "{2*arf}" 1 "{frf}" 1 "0" 0 "0" 0 "0" 0 "0" 0>
  <GND * 1 80 390 0 0 0 0>
  <R R1 1 150 300 -30 -58 0 0 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <Sub X1 1 260 300 -30 40 0 0 "coax.sch" 0 "0.30" 1>
  <Sub X2 1 390 300 -30 40 0 0 "pad.sch" 0 "10" 1>
  <Sub X3 1 520 300 -30 40 0 0 "coax.sch" 0 "0.05" 1>
  <Sub X4 1 650 300 -30 40 0 0 "pe4302.sch" 0 "0" 1 "1.5" 1>
  <Sub X5 1 780 300 -30 40 0 0 "coax.sch" 0 "0.10" 1>
  <Sub X6 1 910 300 -30 40 0 0 "amp.sch" 0 "31" 1 "10" 1>
  <Sub X7 1 1040 300 -30 40 0 0 "coax.sch" 0 "0.10" 1>
  <Sub X8 1 1170 300 -30 -175 0 0 "ad831.sch" 0 "-0.14" 1 "10" 1 "30" 1 "30" 1>
  <Sub X9 1 1300 300 -30 40 0 0 "coax.sch" 0 "0.10" 1>
  <Sub X10 1 1430 300 -30 40 0 0 "lpf30.sch" 0 "40" 1>
  <Sub X11 1 1560 300 -30 40 0 0 "coax.sch" 0 "0.02" 1>
  <Sub X12 1 1690 300 -30 40 0 0 "pad.sch" 0 "10" 1>
  <Sub X13 1 1820 300 -30 40 0 0 "coax.sch" 0 "0.10" 1>
  <R R2 1 1950 360 14 -14 0 1 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 1950 390 0 0 0 0>
  <Sub X14 1 1080 500 -30 40 0 0 "coax.sch" 0 "0.15" 1>
  <R R3 1 980 500 -30 -58 0 0 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <Vac V2 1 910 530 22 -26 0 1 "{2*alo}" 1 "{flo}" 1 "0" 0 "0" 0 "0" 0 "0" 0>
  <Vac V3 1 910 620 22 -26 0 1 "{2*alo*pow(10,h2/20)}" 1 "{2*flo}" 1 "0" 0 "0" 0 "0" 0 "0" 0>
  <Vac V4 1 910 710 22 -26 0 1 "{2*alo*pow(10,h3/20)}" 1 "{3*flo}" 1 "0" 0 "0" 0 "0" 0 "0" 0>
  <GND * 1 910 740 0 0 0 0>
  <SpicePar SpicePar1 1 80 690 -28 18 0 0 "frf=100e6" 1 "prf=-20" 1 "flo=110.7e6" 1 "plo=-4" 1 "h2=-20" 1 "h3=-12" 1 "arf={sqrt(100*pow(10,prf/10)*1e-3)}" 1 "alo={sqrt(100*pow(10,plo/10)*1e-3)}" 1>
  <.TR TR1 1 360 690 0 56 0 0 "lin" 1 "5us" 1 "14.9999us" 1 "100000" 1 "Trapezoidal" 0 "2" 0 "0.1 ns" 0 "1e-16" 0 "150" 0 "0.001" 0 "1 pA" 0 "1 uV" 0 "26.85" 0 "1e-3" 0 "1e-6" 0 "1" 0 "CroutLU" 0 "no" 0 "yes" 0 "0" 0>
  <NutmegEq NutmegEq1 1 640 690 -28 18 0 0 "TR1" 1 "rfin_dbm=10*log10(10*((vecmax(v(rfin))-vecmin(v(rfin)))/2)^2)" 1 "pe_in_dbm=10*log10(10*((vecmax(v(pe_in))-vecmin(v(pe_in)))/2)^2)" 1 "amp_in_dbm=10*log10(10*((vecmax(v(amp_in))-vecmin(v(amp_in)))/2)^2)" 1 "mix_rf_dbm=10*log10(10*((vecmax(v(mix_rf))-vecmin(v(mix_rf)))/2)^2)" 1 "lpf_out_dbm=10*log10(10*((vecmax(v(lpf_out))-vecmin(v(lpf_out)))/2)^2)" 1 "adc_dbm=10*log10(10*((vecmax(v(adc))-vecmin(v(adc)))/2)^2)" 1>
  <.FFT FFT1 1 20 1320 0 56 0 0 "500MHz" 1 "10kHz" 1 "hanning" 1 "2" 0 "0" 0 "yes" 0>
</Components>
<Wires>
  <80 300 80 330 "" 0 0 0 "">
  <80 300 120 300 "" 0 0 0 "">
  <180 300 230 300 "" 0 0 0 "">
  <290 300 360 300 "rfin" 320 240 35 "">
  <420 300 490 300 "" 0 0 0 "">
  <550 300 620 300 "pe_in" 580 240 35 "">
  <680 300 750 300 "" 0 0 0 "">
  <810 300 880 300 "amp_in" 840 240 35 "">
  <940 300 1010 300 "" 0 0 0 "">
  <1070 300 1140 300 "mix_rf" 1100 240 35 "">
  <1200 300 1270 300 "mix_if" 1230 240 35 "">
  <1330 300 1400 300 "" 0 0 0 "">
  <1460 300 1530 300 "lpf_out" 1490 240 35 "">
  <1590 300 1660 300 "" 0 0 0 "">
  <1720 300 1790 300 "" 0 0 0 "">
  <1850 300 1950 300 "adc" 1890 240 50 "">
  <1950 300 1950 330 "" 0 0 0 "">
  <1170 330 1170 460 "mix_lo" 1200 370 65 "">
  <1110 460 1170 460 "" 0 0 0 "">
  <1110 460 1110 500 "" 0 0 0 "">
  <1010 500 1050 500 "" 0 0 0 "">
  <910 500 950 500 "" 0 0 0 "">
  <910 560 910 590 "" 0 0 0 "">
  <910 650 910 680 "" 0 0 0 "">
</Wires>
<Diagrams>
  <Rect 80 1180 620 220 3 #c0c0c0 1 00 0 5e-06 2e-07 6e-06 1 0 1 1 1 0 1 1 315 0 225 1 0 0 "" "" "">
	<"ngspice/tran.v(adc)" #0000ff 1 3 0 0 0 0>
  <legend vis="0" x="0" y="0"/>
  </Rect>
  <Rect 800 1180 620 220 3 #c0c0c0 1 00 0 5e-06 2e-07 6e-06 1 0 1 1 1 0 1 1 315 0 225 1 0 0 "" "" "">
	<"ngspice/tran.v(mix_if)" #0000ff 1 3 0 0 0 0>
  <legend vis="0" x="0" y="0"/>
  </Rect>
  <Tab 1520 1180 420 220 3 #c0c0c0 1 00 1 0 1 1 1 0 1 1 1 0 1 1 315 0 225 1 0 0 "" "" "">
	<"ngspice/tran.adc_dbm" #0000ff 0 3 1 0 0 0>
	<"ngspice/tran.mix_rf_dbm" #0000ff 0 3 1 0 0 0>
	<"ngspice/tran.amp_in_dbm" #0000ff 0 3 1 0 0 0>
  <legend vis="0" x="0" y="0"/>
  </Tab>
</Diagrams>
<Paintings>
  <Text 60 60 16 #000000 0 "SAdiy (EBAZ4205 build): RF input to ADC module input">
  <Text 60 100 11 #000000 0 "F2 simulates. Same circuit as the ngspice netlist two folders up. Each block is a .sch of this project.">
  <Text 60 124 11 #000000 0 "Assumed, not measured: fixed attenuators (10 dB), cable lengths, mixer leakage. See ../../README.md.">
  <Text 60 210 11 #000000 0 "RF generator">
  <Text 720 590 11 #000000 0 "LO generator (ADF4351)">
  <Text 1920 210 11 #000000 0 "AD9226 input">
  <Text 80 930 11 #000000 0 "ADC module input, V (first 1 us)">
  <Text 800 930 11 #000000 0 "Mixer IF port, V: the mixing products before the low-pass">
</Paintings>
