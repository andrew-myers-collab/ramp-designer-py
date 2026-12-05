# Golden files

Each case has two files: `<case>.input.json` (the input) and `<case>.expected.json`.
The expected file comes from running the original `ramp-designer` (JavaScript) on the input.
It holds `exitCode`, `layout`, `rules`, `takeoff`, `cutList`, and `demo` (the lines the original CLI prints).

| Case | Kind |
|---|---|
| clean-30 | clean: straight, 1 run, all rules pass |
| clean-44 | clean: two runs, one intermediate landing |
| defect-width-32 | planted defect: RAMP004 fails (exit 1) |
| defect-rail-40 | planted defect: RAMP005 fails (exit 1) |
| defect-fractional-16 | planted defects: RAMP003 and RAMP006 fail; 1:16 slope, fractional rise, custom stock list and waste |
| edge-6 | edge: rise of 6 in, RAMP005 absent |
| edge-100-switchback | edge: four runs, two turn landings |
| irc-75-switchback | IRC profile, three runs, odd switchback |

The tests compare the JSON text of the port with these files, so key order and number format count.
