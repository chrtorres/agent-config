; Primes below 250 by trial division, stored at 0xE00, drawn as a bar of digits. Pure arithmetic and branches.
start: ld vd 0        ; outer passes
pass:  ld v1 2        ; candidate
       ld vc 0        ; how many found
cand:  ld v2 2        ; divisor
trial: se v2 v1
       jp div
       call found
       jp next
div:   ld v3 v1
sub1:  ld v4 v3
       sub v4 v2      ; vf = 1 while v3 >= v2
       se vf 1
       jp rem
       ld v3 v4
       jp sub1
rem:   sne v3 0
       jp next        ; divides: not prime
       add v2 1
       jp trial
next:  add v1 1
       se v1 250
       jp cand
       add vd 1
       se vd 4
       jp pass
       ld v0 vc       ; show the count
       seti 0xd00
       bcd v0
       load v2
       ld v5 10
       ld v6 12
       font v0
       drw v5 v6 5
       add v5 6
       font v1
       drw v5 v6 5
       add v5 6
       font v2
       drw v5 v6 5
halt:  jp halt
found: add vc 1
       seti 0xe00
       addi vc
       ld v0 v1
       save v0
       ret
