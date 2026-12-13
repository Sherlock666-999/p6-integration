# 2330 evening calendar startup witness

The enabled 19:55 coordinator used to return without a state record when the retained TWSE calendar was unavailable or a closed session was detected. An archive exception could also leave only a shell error, with no visible dashboard explanation.

This change records the real gate status in the private immutable attempt report and today's state before returning. It starts no market worker when the calendar is missing, damaged or the date is closed. A blocked calendar is a nonzero command result so the existing bounded Windows restart policy applies; a closed session is not an error. Earlier completed phase evidence is preserved on same-day recovery, and an older shutdown flag is cleared. A calendar issue never authorizes a retrospective prediction.

The dashboard explicitly shows both gate states. Includes isolated missing/corrupt/closure/recovery and frontend regression coverage. No live request, local task change, grant change or database write was performed by the PR. Actual 11/30 observations still require the user's computer and market data.
