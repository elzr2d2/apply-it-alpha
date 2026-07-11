---
description: Scan job mail, match to tracked jobs, propose status changes + draft replies.
---

Sync the inbox with the tracker: $ARGUMENTS

1. Delegate to the **inbox-scanner** subagent. If it reports "Gmail not connected — falling back to
   manual confirmation," relay its questions to me (which companies replied, quote each subject
   line) and pass my answers back to it so it can continue the scan using `source: human-statement`
   evidence. If it reports `gmail_validation` is `off`, relay that one line and stop — there is
   nothing to sync this run. Never attempt a Bash/curl/IMAP workaround.
2. Present its proposal table: job, current status, proposed status, evidence quote, and the exact
   `status.py` command for each proposed change. Also list any drafted recruiter replies awaiting
   review in Gmail.

**HUMAN-CONFIRMATION GATE — do not skip.** Do not run any `status.py` command and do not send any
draft until I explicitly confirm which proposals to apply. Ask me which rows to accept (all, some,
or none) before touching anything.

3. On my approval, run only the confirmed `status.py` commands (the PostToolUse hook rebuilds the
   dashboard automatically). Report the new status for each job I approved.
4. Tell me which Gmail drafts are waiting for me to review and send myself — apply-it never sends
   mail on its own.
