; Rewrites its own next instruction. The interpreter runs it; a static recompiler must refuse (trap).
       ld v0 0x65
       ld v1 0x2a
       seti patch
       save v1
patch: ld v5 1
halt:  jp halt
