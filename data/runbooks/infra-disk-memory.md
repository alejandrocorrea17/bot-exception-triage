# Robot machine out of disk or memory

- **Category:** robot_infrastructure
- **Recommended action:** restart_session

## Symptom
"Not enough space on the disk", `OutOfMemoryException`, or the target application crashing on the robot machine during long runs.

## Probable cause
Temporary files, downloaded reports or logs filling the disk; memory leaks from applications (Excel, browsers) that the workflow opens and never closes.

## Steps
1. Check free disk space and the largest folders (temp, downloads, robot logs).
2. Clean temporary files and old downloads.
3. Restart the session or the machine to release memory.
4. Review the workflow: close applications in a `Finally` block, kill leftover processes at the start of each job.

## Recommended action
`restart_session` to recover now, plus a development ticket if the same process leaks every run.
