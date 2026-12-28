# Fault injection matrix

Written by `avak demo`; do not edit. Every run starts from synthetic evidence that
supports all nodes, breaks one thing, and compares the whole argument with the expected
reaction. This tests the argument generator, not the detector or the monitor.

85 of 85 injections changed exactly the expected nodes.

## Broken evidence file (correct reactions / injections)

| Solution | failed metric | too few samples | missing file | wrong input hash | also changes |
|---|---|---|---|---|---|
| Sn-COV | 3/3 | 1/1 | 1/1 | 2/2 | G1, G2, S1 |
| Sn-DET | 2/2 | 1/1 | 1/1 | 5/5 | G1, G3, S1 |
| Sn-PERF | 1/1 | 1/1 | 1/1 | 3/3 | G1, G3, S1 |
| Sn-ROB | 1/1 | 1/1 | 1/1 | 3/3 | G1, G3, S1 |
| Sn-ODD | 1/1 | 2/2 | 1/1 | 2/2 | G1, G4, S1 |
| Sn-ODD-ACC | 2/2 | 1/1 | 1/1 | 5/5 | G1, G4, S1 |
| Sn-HOLD | 1/1 | 2/2 | 1/1 | 2/2 | G1, G4, S1 |
| Sn-HASH | 3/3 | 3/3 | 1/1 | 3/3 | G1, G5, S1 |
| Sn-REG | 1/1 | 1/1 | 1/1 | 3/3 | G1, G5, S1 |
| Sn-CASE | 2/2 | 1/1 | 1/1 | 2/2 | G1, G6, S1 |

## All evidence below a node removed

| Node | correct | nodes that changed |
|---|---|---|
| G1 | yes | UNDEVELOPED: G1, G2, G3, G4, G5, G6, S1, Sn-CASE, Sn-COV, Sn-DET, Sn-HASH, Sn-HOLD, Sn-ODD, Sn-ODD-ACC, Sn-PERF, Sn-REG, Sn-ROB |
| S1 | yes | UNDEVELOPED: G1, G2, G3, G4, G5, G6, S1, Sn-CASE, Sn-COV, Sn-DET, Sn-HASH, Sn-HOLD, Sn-ODD, Sn-ODD-ACC, Sn-PERF, Sn-REG, Sn-ROB |
| G2 | yes | UNDEVELOPED: G1, G2, S1, Sn-COV |
| G3 | yes | UNDEVELOPED: G1, G3, S1, Sn-DET, Sn-PERF, Sn-ROB |
| G4 | yes | UNDEVELOPED: G1, G4, S1, Sn-HOLD, Sn-ODD, Sn-ODD-ACC |
| G5 | yes | UNDEVELOPED: G1, G5, S1, Sn-HASH, Sn-REG |
| G6 | yes | UNDEVELOPED: G1, G6, S1, Sn-CASE |

## An input changes after the measurement

| Input | correct | nodes that changed |
|---|---|---|
| case | yes | STALE: Sn-CASE; UNSUPPORTED: G1, G6, S1 |
| ground_truth | yes | STALE: Sn-DET, Sn-ODD-ACC; UNSUPPORTED: G1, G3, G4, S1 |
| mlmd | yes | STALE: Sn-DET, Sn-HASH, Sn-ODD-ACC, Sn-PERF, Sn-REG, Sn-ROB; UNSUPPORTED: G1, G3, G4, G5, S1 |
| model | yes | STALE: Sn-DET, Sn-HASH, Sn-ODD-ACC, Sn-PERF, Sn-REG, Sn-ROB; UNSUPPORTED: G1, G3, G4, G5, S1 |
| odd | yes | STALE: Sn-COV, Sn-DET, Sn-HOLD, Sn-ODD, Sn-ODD-ACC, Sn-REG, Sn-ROB; UNSUPPORTED: G1, G2, G3, G4, G5, S1 |
| recording | yes | STALE: Sn-COV, Sn-DET, Sn-HASH, Sn-HOLD, Sn-ODD, Sn-ODD-ACC, Sn-PERF; UNSUPPORTED: G1, G2, G3, G4, G5, S1 |
| requirements | yes | STALE: Sn-CASE; UNSUPPORTED: G1, G6, S1 |
