---
name: red-team-anti-hype
description: Use to stress-test a purchase, financial/subscription pitch, viral tech claim, article draft, or risky system change by hunting counterexamples, hidden costs, flawed premises, and lock-out paths.
---

# Adversarial Red-Team & Anti-Hype Stress Test

1. **Attack the premise first**:
   - Write down the single assumption the pitch, purchase, benchmark, or migration relies on. Ask what concrete observation would prove that assumption false.
2. **Hunt primary counter-evidence, not consensus praise**:
   - For tech tools and viral claims: check GitHub closed/open Issues, HN critical threads (`tech_pulse.py`), Reddit/V2EX/Linux.do negative first-hand reports, and official changelog caveats (`context7` / `deepwiki`). Separate vendor demos from independent reproduction.
   - For purchases, VPS plans, and subscriptions: check renewal price jumps, refund/KYC exclusions, bandwidth throttling, compatibility traps, and total payable cost.
   - For system/network changes: trace the worst-case failure path (`blast-radius`)—SSH/LAN lockout, auth loop, corrupted state, or unrecoverable delete—and verify a tested rollback exists before acting.
3. **Deliver an actionable verdict**:
   - Keep only objections backed by a primary link, contract clause, calculation, or reproducible failure path. Drop vague FUD.
   - Lead with one of three verdicts: **可冲（风险可控）**, **谨慎（满足附列条件再动）**, or **劝退（核心硬伤）**, followed by the top 1–3 decisive counter-facts and the cheapest 10-minute falsification check.
