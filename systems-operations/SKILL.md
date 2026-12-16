---
name: systems-operations
description: Use to diagnose Candy’s Mac, NAS, storage, home network or local services and prepare reversible changes.
---

# Systems operations

- Confirm the exact asset, symptom, affected users and scope. Capture the original error as text and a timestamp. Identify the live mount or device by stable identifiers, the actual service owner, data paths, dependencies, current traffic route and available recovery access. Redact private values.
- Establish a baseline from the affected client. Check the relevant service, disk, name resolution, route or permission independently. Preserve other sessions. For OpenWrt read the dedicated skill and confirm the management route and SSH aliases before planning a change.
- For an authorized change, preserve configuration, metadata and a tested return path. State the stop condition. Keep a working remote channel. Make one reversible change at a time. Use an isolated test before persistent enablement where possible.
- Verify from the affected client and check an unaffected path. For data moves compare counts, sizes, hashes as needed, symlinks, permissions and application access. Separate a valid copy from permission to delete originals. Never delete by filename match alone.
- Report the symptom, supported cause, observed before and after results, rollback and remaining uncertainty. Use MB/s for transfers. Do not infer recovery from a process list alone.
