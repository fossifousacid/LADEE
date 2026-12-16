# BC84x vendor SPICE models (for the JFET-BJT cascode what-if)

Fetched 2026-12-16. Parameters transcribed from the vendors' own model files
(the files themselves could not be downloaded from this machine, only read):

| file | part | source | notes |
|---|---|---|---|
| nxp_bc848b_q.lib | BC848B-Q (hFE 200-450, VCEO 30 V) | https://assets.nexperia.com/documents/spice-model/BC848B-Q.txt | Nexperia, extracted wk 45/2023, includes temperature |
| nxp_bc847qas.lib | BC847QAS, hFE-matched dual BC847B (VCEO 45 V) | https://assets.nexperia.com/documents/spice-model/BC847QAS.txt | Nexperia, extracted 2020/2022, includes temperature |
| dio_bc847c.lib | BC847C (hFE 420-800) | https://www.diodes.com/spice/download/2847/BC847C.spice.txt | Diodes Inc., plain Gummel-Poon, no date |

Not found as vendor models: BC846, BC849, BC850 (Nexperia's single
BC846B/BC847C/BC849C/BC850C files exist on their site but this machine
can't reach it; search results only surfaced the files above). BC849/BC850
are the noise-screened versions of BC848/BC847, so a BC848/BC847 model is
the same transistor, but none of these models has a noise spec of its own
beyond RB (base resistance) and the junction shot noise. No parameters were
fitted or made up.
