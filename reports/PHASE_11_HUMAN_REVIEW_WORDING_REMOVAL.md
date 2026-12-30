# Phase 11 — Human Consultant Review Wording Removal

Checkpoint date: 2026-12-30

## Phase objective

Remove misleading customer-facing wording that promises a human consultant review, approval or assessment of a customer project brief.

The intended workflow remains:

1. Customer creates a project brief.
2. AI Consultant helps analyze and improve the brief.
3. Customer submits the project.
4. Project becomes available to eligible construction companies.
5. Companies submit proposals.
6. Customer compares proposals with AI assistance.
7. Customer selects a company.

No human consultant approval gate was added.

No database, authentication, permission, AI, proposal or comparison logic was changed.

---

# Workflow inspection

## Current customer submission workflow

`workflow.customer_submit_project()` currently:

- Requires customer role
- Verifies project ownership
- Accepts `draft`, `pending_review`, or `rejected`
- Requires location and house type
- Sets project status to `open_for_proposals`
- Records status history
- Commits transaction

It does not:

- Require consultant review
- Require consultant approval
- Require company assignment
- Require proposal sharing
- Wait for a human consultant

The function returns:

```text
Request submitted - construction companies can now see your project and send proposals.
```

This is accurate for the current marketplace workflow.

## Company visibility

`auth.list_projects_for_actor()` shows active companies:

```text
WHERE p.status IN ('open_for_proposals', 'proposals_received')
```

Therefore, after customer submission:

- Project status becomes `open_for_proposals`
- Active companies can see the project
- Companies can submit proposals

No human approval gate prevents this.

## Legacy consultant workflow

Legacy functions remain:

- `consultant_start_review`
- `consultant_approve_brief`
- `consultant_reject_brief`
- `consultant_assign_company`
- `consultant_share_proposal`
- `consultant_record_introduction`

These functions are preserved for historical compatibility and tests.

They are not used by current customer submission.

The current app has no active consultant portal.

The current customer submission path does not call them.

---

# Files changed

## `portal_customer.py`

Changed customer-facing wording:

- Home subtitle:
  - Old: human consultant reviews every brief
  - New: AI Consultant will help analyze and improve the brief before it is shared with construction companies
- Pending review status:
  - Old: awaiting consultant review
  - New: submit this project again to share it with construction companies
- Submit button:
  - Old: Submit # for review
  - New: Submit # to companies
- Rejected status:
  - Old: rejected by the consultant
  - New: request was rejected — see review notes, then resubmit
- Review expander:
  - Old: Consultant feedback
  - New: Review notes
- Empty review notes:
  - Old: No consultant review yet
  - New: No review notes yet
- Assigned companies page:
  - Old: Assigned companies / consultant assigned
  - New: Historical company assignments
- Empty assignments:
  - Old: Once consultant approves and assigns company
  - New: Current marketplace projects are open to eligible companies; historical assignments appear here

## `app.py`

Changed About page customer-facing wording:

- How consultants coordinate:
  - Old: every brief reviewed by a human consultant, assigned companies, shared proposals, introductions
  - New: AI Consultant organizes requirements and improves the brief; submission makes project available to eligible companies
- How companies participate:
  - Old: companies see only assigned projects and consultant shares customer details
  - New: companies see open projects, review brief, submit proposals; customer contact remains private until selection
- How you decide:
  - Old: consultant records introduction
  - New: selected company contacts you directly; contract is between customer and builder

No authentication, registration or admin workflow changed.

## `agent.py`

Changed AI tool declaration description:

```text
Submit a project brief to eligible construction companies.
```

The tool name remains `submit_for_consultant_review` for compatibility.

The actual tool behavior remains unchanged:

- Validates project/customer
- Delegates to `workflow.customer_submit_project`
- Sets project `open_for_proposals`

No AI functionality was changed.

## `auth.py`

Changed company registration docstring:

- Old: authorised consultant approves company registration
- New: authorised administrator approves company registration

This is internal documentation only.

No authentication or permission behavior changed.

## `README.md`

Changed current project description and lifecycle:

- Removed human consultant review from the opening description
- Current lifecycle:

```text
draft → open_for_proposals → proposals_received → customer_selected → closed
```

- Added:

```text
Historical consultant-gated statuses and records remain preserved for
compatibility, but current customer submission opens the project to eligible
companies immediately. No human consultant approval step is required.
```

No database or workflow change.

---

# Customer-facing wording changed

## Before submission

Old:

```text
A human consultant reviews every brief before any company is contacted.
```

New:

```text
Your AI Consultant will help analyze and improve your project brief before it is shared with construction companies.
```

## After submission

Current workflow success message already accurate:

```text
Request submitted - construction companies can now see your project and send proposals.
```

No change needed.

## Pending historical status

Old:

```text
Submitted — awaiting consultant review.
```

New:

```text
Submitted — submit this project again to share it with construction companies.
```

This wording is accurate because `pending_review` is a historical status.

Current customer submission accepts `pending_review` and sets `open_for_proposals`.

## Submit button

Old:

```text
Submit #<id> for review
```

New:

```text
Submit #<id> to companies
```

## Rejected status

Old:

```text
This request was rejected by the consultant — see feedback below, then resubmit.
```

New:

```text
This request was rejected — see review notes below, then resubmit.
```

## Review notes

Old:

```text
Consultant feedback
No consultant review yet.
```

New:

```text
Review notes
No review notes yet.
```

Historical consultant review rows remain readable.

The label no longer promises a future consultant review.

## Historical assignments

Old:

```text
Assigned companies
Construction companies the consultant has assigned...
Once the consultant approves your brief and assigns a company...
```

New:

```text
Historical company assignments
Construction companies recorded as assigned to your projects.
Current marketplace projects are open to eligible companies.
No company assignments recorded...
Current marketplace projects are open to eligible construction companies.
Historical assignments, when present, appear here.
```

---

# Actual workflow gate result

No genuine human approval gate prevents current projects reaching companies.

Current customer submission:

```text
draft/pending_review/rejected -> open_for_proposals
```

Current active company visibility:

```text
open_for_proposals
proposals_received
```

Legacy consultant approval functions exist.

Legacy consultant-gated statuses remain preserved.

Legacy consultant portal file remains preserved.

They are historical compatibility paths, not current customer submission gate.

---

# Search validation

Customer-facing source search after changes:

No matches for:

- `Submit # for review`
- `Consultant feedback`
- `No consultant review yet`
- `awaiting consultant review`
- `rejected by the consultant`
- `human consultant reviews`
- `consultant has assigned`
- `Once the consultant approves`

Current customer portal:

- `Submit # to companies`
- `Review notes`
- `No review notes yet`
- `submit this project again`
- `Historical company assignments`

Current app About:

- `How project coordination works`
- `AI Consultant helps organize`
- `Construction companies see open projects`
- `selected company can then contact you directly`

Agent tool declaration:

- `Submit a project brief to eligible construction companies`

README:

- `No human consultant approval step is required`
- Current lifecycle `draft → open_for_proposals → proposals_received → customer_selected → closed`

Remaining human consultant wording:

- Legacy workflow functions
- Legacy consultant tools
- Retired consultant portal
- Internal comments/docstrings
- Historical checkpoint/report files
- Tests for legacy consultant behavior

These are not current customer-facing promises.

---

# Tests

## Full suite

Command:

```text
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Exact result:

```text
Ran 267 tests in 141.429s

OK
```

Therefore:

- 267 tests passed
- 0 failures
- 0 errors

## Targeted portal/login/admin

Command:

```text
.venv\Scripts\python.exe -m unittest
tests.test_login_flow
tests.test_portals
tests.test_phase3c
tests.test_phase3_final
-v
```

Exact result:

```text
Ran 67 tests in 53.593s

OK
```

Therefore:

- 67 tests passed
- 0 failures
- 0 errors

## Targeted AI/workflow command

A root-level command:

```text
.venv\Scripts\python.exe -m unittest
tests.test_claude_agent
tests.test_mvp.TestAuditFixes
tests.test_mvp.TestEndToEndWorkflow
-v
```

failed because `test_mvp.py` imports:

```python
from test_claude_agent import FakeClient, _block, _response
```

as a top-level module.

The command used root working directory, so `test_claude_agent` was not found.

This was a test command import-path failure, not a code failure.

The full suite passed.

The test_mvp classes pass when run from the tests directory.

## Python syntax

Changed Python files compiled:

```text
app.py
agent.py
auth.py
portal_customer.py
tools/customer_tools.py
workflow.py
```

No syntax errors.

---

# Completed tasks

- Customer home human consultant review wording removed
- Customer submit button wording changed
- Pending review status wording changed
- Rejected status wording changed
- Consultant feedback label changed
- No consultant review empty state changed
- Historical assignments wording changed
- App About consultant coordination wording changed
- App About company participation wording changed
- App About decision wording changed
- AI tool declaration description changed
- Company registration docstring changed
- README current workflow wording changed
- Current workflow confirmed no human approval gate
- Current company visibility confirmed open project
- Customer-facing search re-run
- Full suite passed
- Targeted portal/login/admin suite passed
- Python syntax compiled

---

# Partially completed

## Agent tool name

The tool name remains:

```text
submit_for_consultant_review
```

The tool description is now accurate.

The name is legacy/internal.

Changing the name would require:

- Tool declaration rename
- Dispatch rename
- Agent state/tool log compatibility
- Test updates
- Legacy compatibility alias

This was not changed because the task requested wording-only changes and no AI functionality change.

## README architecture

README still contains:

- Three portal / consultant portal descriptions
- Consultant demo account
- Other stale consultant architecture wording

The task specifically asked to remove human-review promises.

The README current lifecycle now says no human approval.

Broader README architecture cleanup remains incomplete.

---

# Uncompleted

## Retired consultant portal UI

`portal_consultant.py` still contains:

```text
Review & approval (human consultant only)
Approve brief
Reject brief
```

The current app does not expose this portal.

It is preserved historical/retired code.

The task said customer-facing wording. The retired portal is not customer-facing.

No change made.

## Legacy internal consultant functions

Legacy functions/docstrings still say human consultant approval.

They are historical compatibility code.

No current customer submission gate uses them.

No change made.

## Historical reports/checkpoints

Historical reports/checkpoints still mention old wording.

They are records, not current customer-facing UI.

No change made.

---

# Remaining issues

## Tool name legacy

`submit_for_consultant_review` remains an internal tool name.

It is misleading to developers/model code but not customer-facing.

The tool description is accurate.

The actual behavior opens project to companies.

## README broader stale architecture

README still describes a consultant portal and consultant demo account.

Current app has two active portals plus admin permission.

This is broader architecture stale documentation, not project-brief review promise.

## Historical consultant portal

Retired portal remains in project.

Current app cannot reach it.

No customer-facing impact.

---

# Recommendations

1. Keep current customer submission path unchanged.
2. Keep legacy consultant functions for historical compatibility.
3. Do not expose consultant portal in current app.
4. Consider a future internal tool rename:
   - `submit_project_to_companies`
   - Keep legacy alias for compatibility
5. Broader README cleanup:
   - Two active portals
   - Admin internal permission
   - No active consultant portal
6. If historical consultant portal is ever re-enabled:
   - It must be explicitly gated
   - It must not be presented as current customer workflow

---

# Final status

## Completed

- Customer-facing human review promises removed
- Current submission wording accurate
- Current workflow confirmed no human approval gate
- Current company visibility confirmed open project
- AI tool description accurate
- App About wording accurate
- README current lifecycle updated
- Historical assignments wording accurate
- Legacy consultant functions preserved
- Full suite passed 267 tests
- Targeted portal/login/admin suite passed 67 tests
- Python syntax compiled

## Partially completed

- Internal tool name remains legacy
- README broader consultant architecture remains stale
- Historical consultant portal remains preserved

## Uncompleted

- Retired consultant portal UI cleanup
- Broader README three-portal cleanup
- Internal tool rename

The change is wording-only for current customer-facing workflow.

No genuine human approval gate exists in current customer submission.
