# Contributing

A useful contribution answers a testable question. “The controller crossed a seam” is hard to investigate. “With this config and seed 7, all channels went dark at this simulated time, and the controller never recovered” can become a regression test.

## Report a result others can check

1. Start with a built-in example, then remove settings until the behavior disappears. Keep the last setting that reproduces it.
2. Include the exact command, configuration, Python version, code revision, and unedited JSON result. Say whether this is a **simulation** or a **bench observation**. If physical, include sensor polarity, dimensions with units, and how you measured the result; omit names or identifying footage.
3. Explain what you expected and **why**. A baseline losing the line is not necessarily a simulator bug. The ground-truth scorer allowing a stationary car to complete a lap would be.
4. Provide a small, synthetic reproducer when possible. Avoid uploading vendor firmware, confidential schematics, class materials, copied race maps, raw private logs, or data you do not have permission to share.

## Propose a code change

- Keep one behavioral change per patch. Explain who benefits and which invariant or failure it addresses.
- Add a failing test before the fix where practical. Prefer an assertion about geometry, dynamics, or output over a golden score hard-coded for one machine. For a change to the data format or CLI, update both the example and the documentation.
- Run the tests from a fresh checkout and try the README quickstart. State your Python version and the exact commands; distinguish tests actually run from tests you expect CI to run.
- Compare identical scenarios before and after a performance change. Report regressions as well as wins; keep some geometries and seeds aside during tuning.
- Submit only changes you may distribute. Identify third-party dependencies and their terms; avoid committing generated logs, build output or credentials.

Be courteous and criticize the experiment, not its author. This project has no promised review deadline or support SLA. Do not manufacture reports, testimonials, tests, downloads or adoption numbers.
