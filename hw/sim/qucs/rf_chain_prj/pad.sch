<Qucs Schematic 26.2.0>
<Properties>
  <View=0,0,800,600,1,0,0>
  <Grid=10,10,1>
  <DataSet=pad.dat>
  <DataDisplay=pad.dpl>
  <OpenDisplay=0>
</Properties>
<Symbol>
  <.PortSym -30 0 1 0>
  <.PortSym 30 0 2 0>
  <Rectangle -30 -20 60 40 #000080 2 1 #ffffc0 1 1>
  <Text -24 -10 9 #000000 0 "pad">
  <.ID -30 24 X "1=db=10=attenuation in dB, above 0=">
</Symbol>
<Components>
  <Port P1 1 80 200 -23 12 0 0 "1" 1 "analog" 0>
  <R R1 1 240 200 -30 -58 0 0 "{50*(pow(10,db/20)*pow(10,db/20)-1)/(2*pow(10,db/20))}" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <Port P2 1 400 200 -23 12 0 2 "2" 1 "analog" 0>
  <R R2 1 160 260 14 -14 0 1 "{50*(pow(10,db/20)+1)/(pow(10,db/20)-1)}" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 160 290 0 0 0 0>
  <R R3 1 320 260 14 -14 0 1 "{50*(pow(10,db/20)+1)/(pow(10,db/20)-1)}" 1 "26.85" 0 "0.0" 0 "0.0" 0 "26.85" 0 "european" 0>
  <GND * 1 320 290 0 0 0 0>
</Components>
<Wires>
  <80 200 160 200 "" 0 0 0 "">
  <160 200 210 200 "" 0 0 0 "">
  <270 200 320 200 "" 0 0 0 "">
  <320 200 400 200 "" 0 0 0 "">
  <160 200 160 230 "" 0 0 0 "">
  <320 200 320 230 "" 0 0 0 "">
</Wires>
<Diagrams>
</Diagrams>
<Paintings>
  <Text 80 100 12 #000000 0 "Matched 50 ohm pi attenuator of db dB.">
</Paintings>
