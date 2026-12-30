# Optional direction and review trial

Both API flags default to 0. Only the value 1 enables a flag. No request can set either flag. Recreate the API container to change settings.

- FT17_DIRECTION_FALLBACK tries a complete comparison grammar only after clarification. Existing refusals, including the write filter, remain in effect.
- FT17_GUIDED_REVIEW inserts the ab33 guide before two numbered notes. Longer snapshots retain the original prompt. Existing escalation, order checking and human review remain mandatory. The experimental eligibility rule is excluded.

Run `bash deploy/ft17/accept_options.sh` from the repository root with the existing local Qwen model available. This rebuilds and restarts the pilot, runs existing checks, then sends 66 recovered comparisons, 16 stop requests and 16 fictional reviews to /assist. The application report records review outcomes and timings. Escalations and disagreements receive no accuracy credit. Wrong picks fail after saving the report. Check all counts against the replay, including any new referrals or misses. The measured cases are development regressions.

The trial leaves both options enabled in the running container, even if a later check fails. To restore defaults after the trial, run these commands in the repository root.

```bash
bash deploy/ft17/run.sh down
FT17_DIRECTION_FALLBACK=0 FT17_GUIDED_REVIEW=0 bash deploy/ft17/run.sh up
```

These commands preserve the existing index volume.
