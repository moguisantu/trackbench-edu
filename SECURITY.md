# Reporting security concerns

TrackBench is intended for local simulation. It is not a safety controller or a sandbox for hostile input. Treat a controller implemented in Python as executable code: review it before running it and do not run untrusted controllers with access to secrets, devices, or a writable home directory.

If a report contains a credential or nonpublic data, **do not put that information in a public issue or an attached trace**. Revoke the exposed credential first. If the repository's GitHub Security tab offers private vulnerability reporting, use it; otherwise use a verified private contact supplied by the repository owner. No dedicated security mailbox or response deadline is currently promised. For ordinary defects, a minimal synthetic input is sufficient.

A simulation result alone is not clearance for a robot to operate around people, traffic, or fragile equipment.
