; A computed jump, the other thing that is hard to find ahead of time.
       ld v6 0
again: ld v0 v6
       add v0 v0
       add v0 v0
       jp0 table
table: ld v1 11
       jp back
       ld v2 22
       jp back
       ld v3 33
       jp back
back:  add v6 1
       se v6 3
       jp again
halt:  jp halt
