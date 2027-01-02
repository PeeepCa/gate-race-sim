# Tasks

Spec: specs/simulator.md. Reasons and assumptions: docs/DECISIONS.md.

**T2 and all later tasks start only when the eighth batch of the source is merged.** `$SOURCE` is a checkout of the source at that merge, `$NAMES` a file with the words that must not appear here; both are outside this repository.

Order: T1; T2; T3 with T4; T5; T6; T7 with T10; T8; T9; T11; T12; T13. Real-time races need the computer for themselves: never run the verify command of T3, T5, T6, T9, T10 or T11 beside another one.
