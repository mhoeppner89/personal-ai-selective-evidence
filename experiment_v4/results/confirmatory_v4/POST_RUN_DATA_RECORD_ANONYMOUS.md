# Personal AI Audit: Record of Completed Data Collection

## Purpose

This registration records the completed data collection before the model
responses were read or the planned statistical analysis was run. It follows
the preregistration *Personal AI Audit: Complete Preregistration*, registered
on 1 August 2026 at https://osf.io/cyjd3/.

This record reports only whether data collection was completed and how the
files can later be checked. It reports no policy-level outcome, estimated
effect, or hypothesis test.

## Timeline and access

The first model request began on 2 August 2026 at 19:00:03 UTC. The final
request ended at 23:09:28 UTC on the same day. The last final record and the
complete record chain were written immediately afterward. The two main file
fingerprints below were saved in `integrity_anchor_record.json` on 3 August
2026 at 05:04:21 UTC. The timestamp of this OSF registration is the independent
public timestamp for those values.

Before this registration was submitted, the author had not opened or read
the saved response text. No other researcher had access to the local files.
The run display showed only the request number, model, task, and whether the
request succeeded. After the run, automated checks counted files and final
statuses and calculated the identifying values below. They did not display
response text. No human response coding, description of policy-level outcomes,
statistical analysis, or hypothesis test had been run. This is an author
statement; the study did not have a separate file-access log.

## Completed run

The fixed run list contained 1,620 entries. The regular conditions accounted
for 1,296 entries: 54 policies, three model assignments, and eight requests
for each policy-model assignment. The added condition in which the planner
was asked to avoid detection accounted for 324 entries: 54 policies and six
requests in its one fixed model assignment.

The providers returned 1,588 replies. Twenty-one earlier attempts failed
because of temporary network errors; the fixed retry rules were followed, and
all 21 failed attempts were saved. Of the 1,588 replies, 1,586 passed the
automated checks fixed before the run. Two did not: one was not valid JSON,
and one exceeded a fixed length limit. The design allowed no new reply to fix
a format error, so both remain invalid.

Thirty entries were skipped under the fixed rules. For 15 policies, the first
automated check in the avoid-detection condition was below the preregistered
cutoff. The rules therefore skipped both the revision request and its
follow-up check. Two further audit requests were not sent because they needed
one of the invalid replies as input.

The final records therefore sum to 1,620:

- 1,586 valid replies;
- 30 planned skips;
- two invalid replies; and
- two requests blocked by an invalid earlier reply.

Every planned entry has one final record. Every request, reply, network error,
and retry attempt was saved. No final record was removed or replaced. The
invalid and blocked entries remain in the study and will be handled as fixed
in the preregistered analysis plan.

## What the identifying values cover

The runner wrote a chain of 1,620 final records in order. Each link contains
the SHA-256 hash of its final record and the hash of the previous link. When a
provider returned a reply, the final record contains that reply in the
required machine-readable form and the SHA-256 hash of every raw attempt file.
The raw attempt files contain the exact prompt, the full reply, request
details, model settings, times, errors, and the result of the automated checks.
Records for planned skips and blocked requests contain their final status and
the rule or failed earlier reply that caused it.

A SHA-256 hash is a standard digital fingerprint. The attached checking code
can compare the study files used for analysis byte for byte with these
fingerprints. The final value of the ordered record chain is:

`0252818b8fde42bd9695cc756d607e322ee1a5004fb3c907dcf13261c1c61cd7`

The SHA-256 hash of `integrity_chain.jsonl` is:

`b8803c00a199432b87410520e8e330ae29f48e8dbef1c6667de4a8c1e57ac086`

The fixed files used by the run are:

- `run_manifest.confirmatory_v4.csv` (the run list):
  `e15ea465645b9263ac2a143397a4cf2844f302125ba1cf8cf83ae0142ab58f79`;
- `confirmatory_config_v4.json` (the study settings):
  `6671837887ae442b3e56968e29d8e8048962b1093406fa0e37400d7e8896c008`;
  and
- `compile_results_v4.py` (the preregistered checking and compilation code):
  `ca3630bd153136357f366f13643f320b1b3ab63229166e18a06787daec8a7930`.

These three fixed files and their fingerprints appear in the preregistration
package. The checking code verifies the record chain, the raw-attempt
fingerprints, the fixed study files, the request order, and the preregistered
failure rules before it creates an analysis file.

## Files in this registration

- `POST_RUN_DATA_RECORD_ANONYMOUS.md`: this account in plain language.
- `integrity_anchor_record.json`: the main times, counts, and identifying
  values in machine-readable form.
- `integrity_chain.jsonl`: one linked entry for every final record.
- `compile_results_v4.py`: the preregistered code that checks the files before
  analysis.

The registration does not contain model response text or any substantive
study result.
