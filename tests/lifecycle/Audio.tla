----------------------------- MODULE Audio -----------------------------
\* One unlocked page. Each callback and its audio request settle atomically.
CONSTANT GuardShow
VARIABLES hidden, lost, running

Init == hidden = FALSE /\ lost = FALSE /\ running = TRUE

Visibility ==
    /\ hidden' = ~hidden
    /\ UNCHANGED lost
    /\ running' = (~hidden' /\ (~GuardShow \/ ~lost))

Graphics ==
    /\ lost' = ~lost
    /\ UNCHANGED hidden
    /\ running' = (~lost' /\ ~hidden)

Next == Visibility \/ Graphics
Playback == running = (~hidden /\ ~lost)
========================================================================
