<Qucs Schematic 26.2.0>
<Properties>
  <View=0,0,800,600,1,0,0>
  <Grid=10,10,1>
  <DataSet=ad831.dat>
  <DataDisplay=ad831.dpl>
  <OpenDisplay=0>
</Properties>
<Symbol>
  <.PortSym -30 0 1 0>
  <.PortSym 0 30 2 0>
  <.PortSym 30 0 3 0>
  <Line 0 20 0 10 #000080 2 1>
  <Rectangle -30 -20 60 40 #000080 2 1 #ffffc0 1 1>
  <Text -24 -10 9 #000000 0 "AD831">
  <.ID -30 24 X "1=g=-0.14=conversion gain in dB, fitted=" "1=p1=10=input P1dB in dBm=" "1=isolo=30=LO to IF leakage, dB down=" "1=isorf=30=RF to IF leakage, dB down=">
</Symbol>
<Components>
  <Port P1 1 60 160 -23 12 0 0 "1" 1 "analog" 0>
  <C C1 1 140 160 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <R R1 1 240 220 14 -14 0 1 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 240 250 0 0 0 0>
  <Port P2 1 60 400 -23 12 0 0 "2" 1 "analog" 0>
  <C C2 1 140 400 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <R R2 1 240 460 14 -14 0 1 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 240 490 0 0 0 0>
  <src_eqndef B1 1 360 340 24 -26 0 1 "2*({pow(10,g/20)*1.5708}*({sqrt(100*pow(10,p1/10)*1e-3)/0.7})*tanh(V(r)/({sqrt(100*pow(10,p1/10)*1e-3)/0.7}))*tanh(V(l)/0.05)+{pow(10,-isolo/20)}*V(l)+{pow(10,-isorf/20)}*V(r))" 1 "" 0 "" 0 "" 0 "" 0>
  <GND * 1 360 370 0 0 0 0>
  <R R3 1 460 280 -30 -58 0 0 "50 Ohm" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <C C3 1 560 280 -30 -58 0 0 "10 nF" 1 "" 0 "neutral" 0>
  <Port P3 1 650 280 -23 12 0 2 "3" 1 "analog" 0>
</Components>
<Wires>
  <60 160 110 160 "" 0 0 0 "">
  <170 160 240 160 "r" 200 110 35 "">
  <240 160 240 190 "" 0 0 0 "">
  <60 400 110 400 "" 0 0 0 "">
  <170 400 240 400 "l" 200 350 35 "">
  <240 400 240 430 "" 0 0 0 "">
  <360 280 360 310 "" 0 0 0 "">
  <360 280 430 280 "" 0 0 0 "">
  <490 280 530 280 "" 0 0 0 "">
  <590 280 650 280 "" 0 0 0 "">
</Wires>
<Diagrams>
</Diagrams>
<Paintings>
  <Text 60 60 12 #000000 0 "AD831: RF limiter, switching multiplier driven by the LO, leakage of both ports into the IF.">
  <Text 60 84 12 #000000 0 "Port 1 = RF, 2 = LO, 3 = IF.">
</Paintings>
