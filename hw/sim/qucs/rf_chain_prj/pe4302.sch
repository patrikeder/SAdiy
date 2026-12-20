<Qucs Schematic 26.2.0>
<Properties>
  <View=0,0,800,600,1,0,0>
  <Grid=10,10,1>
  <DataSet=pe4302.dat>
  <DataDisplay=pe4302.dpl>
  <OpenDisplay=0>
</Properties>
<Symbol>
  <.PortSym -30 0 1 0>
  <.PortSym 30 0 2 0>
  <Rectangle -30 -20 60 40 #000080 2 1 #ffffc0 1 1>
  <Text -24 -10 9 #000000 0 "PE4302">
  <.ID -30 24 X "1=att=0=setting in dB, 0 to 31.5=" "1=il=1.5=insertion loss in dB=">
</Symbol>
<Components>
  <Port P1 1 60 200 -23 12 0 0 "1" 1 "analog" 0>
  <C C1 1 140 200 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <Sub X1 1 300 200 -30 40 0 0 "pad.sch" 0 "{il+att}" 1>
  <C C2 1 460 200 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <Port P2 1 540 200 -23 12 0 2 "2" 1 "analog" 0>
  <R R1 1 220 260 14 -14 0 1 "1 MOhm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 220 290 0 0 0 0>
  <R R2 1 380 260 14 -14 0 1 "1 MOhm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 380 290 0 0 0 0>
</Components>
<Wires>
  <60 200 110 200 "" 0 0 0 "">
  <170 200 220 200 "" 0 0 0 "">
  <220 200 270 200 "" 0 0 0 "">
  <330 200 380 200 "" 0 0 0 "">
  <380 200 430 200 "" 0 0 0 "">
  <490 200 540 200 "" 0 0 0 "">
  <220 200 220 230 "" 0 0 0 "">
  <380 200 380 230 "" 0 0 0 "">
</Wires>
<Diagrams>
</Diagrams>
<Paintings>
  <Text 60 100 12 #000000 0 "PE4302 module: DC blocks on both ports, insertion loss plus the switched stages.">
</Paintings>
