# Phase 5 — Make the AI Genuinely Useful

Checkpoint date: 2026-12-30

## Phase objective

Make the existing BuildConsult MVP AI genuinely useful without redesigning the UI or rebuilding working features.

The phase focused on:

- Confirming the configured Claude API connects
- Confirming the AI understands construction requirements
- Confirming project briefs are created through existing database tools
- Using actual database project information when relevant
- Making AI proposal comparison use all real proposals and actual prices
- Providing useful API/key error messages
- Preserving customer and company workflows

No database reset or database restore was performed.

The current database was not modified by Phase 5.

Temporary databases and temporary copies of the current database were used for live validation.

---

# Completed work

## 1. Configured Claude API connection verified

The project virtualenv was used for live API validation.

The configured API key was present.

The configured model was:

```text
claude-haiku-5-5
```

No API key or secret value was printed.

A minimal live Claude API call succeeded:

```text
live_api_call_ok True
response_type text
model_used claude-haiku-5-5
```

The configured model is usable.

No `.env` modification was made.

## 2. Live requirement understanding and project brief creation verified

A live Claude tool-call was run against a temporary database.

Customer prompt:

```text
I want a 3-bedroom villa in Hargeisa, 150 sqm, budget 50k USD,
land owned, open plan living and parking for two cars.
```

Live result:

```text
mode claude
tool_names ['create_project_brief']
create_result:
{
  'customer_id': 1,
  'project_id': 2,
  'status': 'draft',
  'message': 'Project brief #2 created for .',
  'budget_raw': 50000,
  'budget': 50000.0
}
```

The AI:

- Extracted location: Hargeisa
- Extracted house type: villa
- Extracted bedrooms: 3
- Extracted area: 150 sqm
- Extracted budget: 50k USD
- Normalized budget to 50,000 USD
- Recognized land owned
- Included open-plan living and parking requirements
- Called `create_project_brief`
- Used the existing Python database tool
- Created project #2 in a temporary database
- Bound the project to customer_id 1
- Returned a reply reflecting the extracted requirements

The live reply prefix was:

```text
I've created your project brief (#2): a 3-bedroom villa in Hargeisa,
about 150 sqm built-up area, with a $50,000 USD budget, land you
already own, open-plan living, and parking for...
```

The current database was not modified by this validation.

## 3. Current marketplace proposal visibility fixed for AI

The existing AI agent still contained the retired consultant-sharing gate:

```python
_customer_visible_proposals()
```

It filtered proposals using:

```python
visible_to_customer
```

It also produced a note saying proposals were under consultant review.

That behavior was inconsistent with the current marketplace architecture:

- Customers see all proposals on their own project
- `visible_to_customer` is a legacy field
- Direct company submissions set `visible_to_customer=1`
- Historical proposals may still have `visible_to_customer=0`
- Current auth/list behavior already ignores that legacy flag
- AI comparison must use all actual proposals

The AI agent now uses current marketplace behavior:

```python
_customer_marketplace_proposals()
```

This returns the complete proposal result for the owning customer.

The agent still verifies project ownership before using project-scoped tools.

The agent still requires `project_id` for proposal tools.

The agent still prevents cross-customer project access.

The AI agent now sees real proposals with `visible_to_customer=0` when they belong to the customer’s own project.

This fixes AI comparison and proposal retrieval for historical/current rows.

## 4. AI proposal comparison with real stored prices verified

A live Claude comparison was run on a temporary copy of the current database.

The current database project 1 has proposals with stored prices:

```text
68000.0
59000.0
74000.0
```

Live comparison result:

```text
error None
proposal_count 3
model claude-haiku-5-5
comparison_id 1
has_questions True
has_final True
stored_prices [68000.0, 59000.0, 74000.0]
stored_comparison_count 1
```

The live comparison:

- Used the current database copy
- Used project 1
- Used customer_demo actor/customer_id 1
- Loaded 3 proposals
- Used actual stored prices
- Sent project brief/proposals/deterministic facts to Claude
- Generated a comparison report
- Saved the report to the temporary database copy
- Saved comparison_id 1
- Included Questions
- Included Final Neutral Summary
- Did not modify the current database

The comparison report prefix began:

```text
# Proposal Comparison Report: Project 1 (Hargeisa Villa)
**Labelling key used throughout:**
```

The live report did not follow the exact numbered heading format from the system instruction. It did include the required section content and passed the existing validator.

The exact heading-format compliance remains incomplete.

## 5. Comparison truncation fixed

The first live comparison attempt reached Claude but failed validation:

```text
Claude response failed validation - missing sections:
questions, final neutral summary
```

The live response was inspected.

Result:

```text
text_length 8020
stop_reason max_tokens
headings:
1. Executive Summary
2. Original Customer Requirements
3. Side-by-Side Proposal Comparison
4. Budget Analysis
5. Land Suitability Analysis
6. Construction Scope Comparison
7. Timeline Comparison
```

The response stopped at `max_tokens`.

The comparison request previously used:

```text
max_tokens=4096
```

This was insufficient for a complete 12-section report.

The comparison request now uses:

```text
max_tokens=8192
```

The live comparison rerun succeeded with:

- Questions present
- Final Neutral Summary present
- 3 proposals
- Actual stored prices
- Saved comparison

## 6. Useful API error messages

The Claude agent now has a secret-safe error formatter:

```python
format_api_error(exc)
```

It returns useful messages for:

- API key/authentication failures
- Invalid/unavailable model
- Rate limits
- Connection/network failures
- Other API failures

It does not print the raw exception text.

The Claude agent API error reply now:

- Starts with `Claude API error`
- Gives a useful reason
- Mentions relevant environment variable
- Says the app will NOT silently fall back to demo mode

Example authentication error:

```text
Claude API error: Claude API authentication failed.
Check ANTHROPIC_API_KEY. The app will NOT silently fall back to demo mode.
```

The comparison engine now uses the same secret-safe formatter for API request failures.

Missing API key comparison error remains clear:

```text
ANTHROPIC_API_KEY is not configured -
the AI comparison engine is unavailable.
```

## 7. Missing API key status for customer chat

A secret-safe service status helper was added:

```python
get_ai_service_status()
```

When API key is configured:

```python
{
  "mode": "claude",
  "configured": True,
  "message": "Claude API configured."
}
```

When API key is missing:

```python
{
  "mode": "demo",
  "configured": False,
  "message":
    "Claude API key is missing. The AI chat is using deterministic "
    "demo mode, not a real AI response."
}
```

The customer AI Consultant page now shows a warning when API key is missing.

The warning clearly says deterministic demo mode is active.

The warning does not present demo mode as a real AI response.

The current configured API key is present, so the warning was not shown during current live validation.

## 8. Existing customer and company workflows preserved

The full test suite passed after the Phase 5 changes.

No customer workflow behavior was intentionally changed.

No company workflow behavior was intentionally changed.

No database schema was changed.

No database migration was added.

No database reset was performed.

No existing database records were changed.

---

# Changed files

## `agent.py`

Modified:

- Added `format_api_error(exc)`
- Added `get_ai_service_status()`
- Replaced retired consultant-sharing proposal filter with current marketplace behavior
- Changed API error reply to use secret-safe friendly messages
- Kept configured-key behavior: no silent fallback to demo mode

## `comparison.py`

Modified:

- Increased `max_tokens` from 4096 to 8192
- API request failures now use `agent.format_api_error(exc)`
- Existing comparison snapshot behavior preserved
- Existing comparison validation behavior preserved
- Existing comparison persistence behavior preserved

## `portal_customer.py`

Modified:

- Imported `get_ai_service_status`
- Added missing-key warning to AI Consultant page
- Warning clearly identifies deterministic demo mode
- No UI redesign

## `tests/test_mvp.py`

Modified:

- Renamed old test:
  - `test_customer_sees_only_shared_proposals`
- To:
  - `test_customer_sees_all_proposals_on_own_project`
- Updated expectation:
  - Proposal with `visible_to_customer=0`
  - Is still visible to AI comparison
  - Actual price is returned

## `tests/test_claude_agent.py`

Modified:

- API authentication error test now checks friendly authentication message
- Added:
  - `test_missing_key_status_is_explicit`
- Verifies missing key status:
  - mode demo
  - configured false
  - API key missing message
  - demo mode message

## `tests/test_phase2d.py`

Modified:

- API failure test now checks friendly connection message
- Added:
  - `test_comparison_requests_enough_output_tokens`
- Verifies comparison request asks for at least 8192 output tokens

No application code outside these files was modified.

No `.env` value was modified.

No API key or secret was printed.

---

# Exact test results

## Full project suite after Phase 5

Command:

```text
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Exact result:

```text
Ran 243 tests in 112.553s

OK
```

Therefore:

- 243 tests passed
- 0 failures
- 0 errors

## Before token fix

The full suite result was:

```text
Ran 242 tests in 95.514s

OK
```

This was before the comparison token-limit test and token-limit change.

## Targeted AI/comparison run

A targeted run was executed:

```text
python -m unittest tests.test_claude_agent tests.test_phase2d
tests.test_mvp.TestAuditFixes.test_customer_sees_all_proposals_on_own_project
```

The command used the wrong working directory for `test_mvp` top-level import.

Result:

- 32 tests ran
- 31 passed
- 1 error
- Error:
  - `ModuleNotFoundError: No module named 'test_claude_agent'`
- This was a test command import-path error
- It was not a code failure

The test_mvp test was rerun from the tests directory:

```text
python -m unittest test_mvp.TestAuditFixes.test_customer_sees_all_proposals_on_own_project
```

Result:

```text
Ran 1 test in 0.437s

OK
```

The full suite later passed 243 tests.

## Live validation failures encountered

### Live temporary database call

Initial live requirement-to-brief call used system Python.

Failure:

```text
ModuleNotFoundError: No module named 'dotenv'
```

This was an environment error.

The call was rerun with the project virtualenv and explicit `.env` path.

Result:

- Claude mode
- `create_project_brief` called
- Project created in temporary database
- Budget normalized to 50,000
- Requirements reflected in reply

### Live comparison truncation

Initial live comparison failed validation:

```text
missing sections: questions, final neutral summary
```

Inspection showed:

```text
stop_reason max_tokens
text_length 8020
```

The response stopped during section 7.

The token limit was changed to 8192.

The live comparison rerun succeeded.

### Live comparison exact headings

The live comparison report used a custom title:

```text
# Proposal Comparison Report: Project 1 (Hargeisa Villa)
```

It did not follow the exact numbered heading format requested by the system instruction.

The existing validator checks section substrings, not exact headings.

The live report passed validation.

This exact heading-format issue remains incomplete.

---

# Live validation summary

## Live minimal Claude API call

```text
live_api_call_ok True
response_type text
model_used claude-haiku-5-5
```

## Live requirement-to-brief call

```text
mode claude
tool_names ['create_project_brief']
project_id 2
budget 50000.0
```

Temporary database only.

## Live real-price comparison

```text
error None
proposal_count 3
model claude-haiku-5-5
comparison_id 1
has_questions True
has_final True
stored_prices [68000.0, 59000.0, 74000.0]
stored_comparison_count 1
```

Temporary copy of current database only.

Current database remained unchanged.

---

# Partially completed

## Exact comparison heading compliance

The live report used a custom title and labelling key.

The system instruction requests:

- Exactly 12 numbered headings
- In exact order
- No custom title

The existing validator checks required substrings.

It does not enforce exact headings or exact order.

The live report passed validation but did not exactly follow the requested heading format.

This is a quality issue, not a working-product blocker.

## API unavailable behavior

API request failures now return friendly messages.

Missing API key:

- Customer chat uses deterministic demo mode
- Chat page shows missing-key warning
- Comparison engine returns clear missing-key error

Anthropic SDK import/client creation errors still use:

```text
Claude client unavailable: ...
```

The raw client unavailable exception is not passed through `format_api_error`.

The project requirements include anthropic, so this is uncommon.

## Live comparison exact company claims

The live comparison used real stored proposal prices.

The comparison engine still relies on Claude to separate:

- Verified facts
- Company claims
- Missing information

The deterministic facts are provided.

The live report was useful, but exact claim separation was not manually audited.

---

# Uncompleted

## Exact numbered comparison headings

Not completed:

- Exact heading enforcement
- Exact heading order enforcement
- No custom title enforcement
- Live response exact format validation

## Live UI validation

The live API validations used Python calls.

The Streamlit UI was not opened for a live Claude chat demonstration.

The current UI test suite passed.

The live customer chat UI behavior was not manually clicked through.

## Live AI chat UI

The live requirement-to-brief call used `ClaudeAgent.respond()` directly.

It did not manually exercise:

- Streamlit chat input
- Chat history persistence
- Attachment upload
- Conversation reload
- Project selection

Existing tests cover chat persistence and agent behavior.

## Live AI comparison UI

The live comparison call used `comparison.generate_comparison()` directly.

It did not manually exercise:

- Streamlit Generate AI Comparison button
- Comparison history display
- Report rendering
- Busy state
- Error display

Existing AppTest/portal tests cover comparison section rendering.

---

# Incomplete / unresolved items

## Exact heading format

The live report did not exactly follow the 12 numbered headings.

The existing validator is too weak.

The next implementation task should:

- Strengthen exact heading validation
- Add retry or response repair behavior
- Or simplify the system instruction and validator to a stable format

This should be done only after the current MVP demonstration is approved.

## Current configured model name

The configured model:

```text
claude-haiku-5-5
```

Live API call succeeded.

The code default remains:

```text
claude-haiku-4-5
```

No `.env` change was made.

The current configured model should remain as-is because live validation succeeded.

## Live UI demonstration

Live API and database behavior are verified.

A manual Streamlit demonstration is still recommended before customer presentation.

---

# Recommendations

1. Keep the current configured model `claude-haiku-5-5` because live API validation succeeded.
2. Keep the current API key in `.env`; do not commit or print it.
3. Before a customer demo:
   - Open the Streamlit app
   - Sign in as customer_demo
   - Create a brief through AI chat
   - Confirm project appears under My Projects
   - Generate AI comparison
   - Confirm report includes actual stored proposal prices
4. Add exact heading validation only when the MVP can tolerate a retry/failure path.
5. Do not add fake AI responses.
6. Keep deterministic demo mode clearly labelled when API key is missing.
7. Keep current database records unchanged until owner explicitly approves a database operation.

---

# Final status

## Completed

- Configured Claude API connection verified
- Current model live call verified
- Live requirement understanding verified
- Live project brief creation through existing Python tool verified
- Actual database project information used in agent context
- AI proposal retrieval/comparison current marketplace visibility fixed
- Live real-price comparison verified on temporary database copy
- Actual stored prices `[68000, 59000, 74000]` analyzed
- Missing API key status added
- Friendly API error messages added
- Comparison truncation fixed
- Full suite passed 243 tests
- Current database unchanged

## Partially completed

- Exact comparison heading format
- Exact claim separation manual audit
- Live Streamlit UI demonstration

## Uncompleted

- Exact numbered heading enforcement
- Exact heading order enforcement
- Manual live UI chat demonstration
- Manual live UI comparison demonstration

Phase 5 is complete for the working MVP objective.

The current app now:

- Connects to configured Claude API
- Understands customer construction requirements
- Creates/improves project briefs through existing tools
- Uses actual database project context
- Uses all proposals on the owning customer’s project
- Uses actual proposal prices
- Generates and saves live AI comparisons
- Gives useful missing-key/API error messages
- Keeps existing customer/company workflows working
