---
name: l1-triage
description: L1 SOC triage playbook. Verdict definitions, escalation criteria and the required output format. Read before triaging any alert.
---

# L1 triage playbook

## Verdicts

* **True positive (TP)**: the detection fired and the activity is malicious or unauthorized.
* **Benign positive (BP)**: the detection fired correctly, but the activity is expected or authorized.
* **False positive (FP)**: the detection logic is wrong. The activity it describes did not happen as described. FP means the rule needs tuning.

When in doubt between BP and FP, pick BP. FP is a claim about the rule, not about the user.

## Escalate to L2 when

* Any TP.
* A sign in from an unexpected location was approved or succeeded.
* Persistence or data exfiltration indicators: mail forwarding rules, new OAuth apps, new admin roles.
* A change that violates a documented policy, even if it may be legitimate.

## Do not escalate when

* A security control already blocked or remediated the activity and there is no follow up activity.
* The activity matches a documented service account, tool or network in the environment context.

## Output format

One block per alert:

```
ALR-XXXX | <TP|BP|FP> | <escalate|close>
Evidence: <the specific fields from the alert and the environment facts used>
Next step: <one concrete action for L1 or L2>
```

Every verdict must cite at least one field from the alert. If the evidence is not enough to decide, say so and escalate.
