<Qucs Schematic 26.2.0>
<Properties>
  <View=0,0,800,600,1,0,0>
  <Grid=10,10,1>
  <DataSet=amp.dat>
  <DataDisplay=amp.dpl>
  <OpenDisplay=0>
</Properties>
<Symbol>
  <.PortSym -30 0 1 0>
  <.PortSym 30 0 2 0>
  <Rectangle -30 -20 60 40 #000080 2 1 #ffffc0 1 1>
  <Text -24 -10 9 #000000 0 "amp">
  <.ID -30 24 X "1=g=31=gain in dB=" "1=p1=10=output P1dB in dBm=">
</Symbol>
<Components>
  <Port P1 1 60 200 -23 12 0 0 "1" 1 "analog" 0>
  <C C1 1 140 200 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <R R1 1 230 260 14 -14 0 1 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 230 290 0 0 0 0>
  <src_eqndef B1 1 360 260 24 -26 0 1 "2*({sqrt(100*pow(10,p1/10)*1e-3)/(0.891*0.7)})*tanh({pow(10,g/20)}*V(x)/({sqrt(100*pow(10,p1/10)*1e-3)/(0.891*0.7)}))" 1 "" 0 "" 0 "" 0 "" 0>
  <GND * 1 360 290 0 0 0 0>
  <R R2 1 460 200 -30 -58 0 0 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <C C2 1 560 200 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <Port P2 1 650 200 -23 12 0 2 "2" 1 "analog" 0>
</Components>
<Wires>
  <60 200 110 200 "" 0 0 0 "">
  <170 200 230 200 "x" 200 150 30 "">
  <230 200 230 230 "" 0 0 0 "">
  <360 200 360 230 "" 0 0 0 "">
  <360 200 430 200 "" 0 0 0 "">
  <490 200 530 200 "" 0 0 0 "">
  <590 200 650 200 "" 0 0 0 "">
</Wires>
<Diagrams>
</Diagrams>
<Paintings>
  <Text 60 80 12 #000000 0 "30 dB amplifier: 50 ohm in and out, soft limiter set by the output P1dB.">
</Paintings>
