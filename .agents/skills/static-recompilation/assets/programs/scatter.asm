; Random sprites over the screen, counting hits, and a delay-timer wait. Mostly drawing: little for a recompiler to win.
       ld v7 0
       ld v8 0
loop:  rnd v0 63
       rnd v1 31
       seti ball
       drw v0 v1 4
       add v8 vf
       add v7 1
       se v7 0
       jp loop
       ld v2 3
       setdt v2
wait:  getdt v3
       se v3 0
       jp wait
halt:  jp halt
ball:  db 0x60 0xf0 0xf0 0x60
