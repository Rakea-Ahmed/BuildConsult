# Phase 12 — AI Human Review Answers and User Chat Text Visibility

Checkpoint date: 2026-12-30

## Phase objective

Correct the AI Consultant's answers about human consultant review and make user chat message text clearly white on the existing brown user-message background.

No database, authentication, permission, AI tool behavior, project submission workflow, proposal/comparison logic or assistant chat styling was changed.

---

# Part A — AI answers about human consultant review

## Why the AI gave uncertain answers

The AI system instruction did not explicitly state:

- No active human consultant reviews customer briefs
- No human consultant approval gate exists
- AI Consultant analyzes/improves the brief
- Submission makes the project available to eligible companies
- Customer compares proposals and selects a company

The prompt mentioned:

- Consultant approvals
- Human consultant approval action
- Legacy tool name `submit_for_consultant_review`

But it did not give the model a confirmed answer for customer questions such as:

- Will a human consultant review my brief?
- Is someone going to approve my project?
- Do I need to wait for a consultant?
- Who will review my project?

The model therefore could respond uncertainly or say it did not know whether a human review process existed.

## Confirmed product facts added to AI instructions

The system instruction now explicitly states:

```text
BuildConsult currently has NO active human consultant who reviews customer
project briefs. There is no human consultant approval gate. The AI
Consultant helps customers analyze and improve their brief. After the
customer submits the project, eligible construction companies can view it
and submit proposals. The customer compares proposals and selects a company.
```

It also explicitly instructs:

```text
When a customer asks whether a human consultant will review, approve or
assess their brief, answer clearly:

"No. BuildConsult does not currently have a human consultant who reviews
your project brief. Your AI Consultant helps analyze and improve it. Once
you submit it, eligible construction companies can view it and send
proposals."

Never say you do not know whether a human review process exists, and never
suggest that a human might review the brief.
```

## Files changed

### `agent.py`

Changed:

- `SYSTEM_INSTRUCTION`
- Added confirmed no-human-consultant facts
- Added exact response instruction
- Added uncertainty prevention instruction
- Added current workflow sequence

No tool behavior changed.

No tool name changed.

No AI API behavior changed.

No project submission workflow changed.

### `tests/test_claude_agent.py`

Added:

```text
test_system_instruction_answers_human_review_clearly
```

Test verifies:

- `NO active human consultant`
- `no human consultant approval gate`
- AI Consultant helps analyze/improve
- Eligible companies can view
- Customer compares proposals/selects company
- Never say unknown
- Never suggest human might review
- Exact BuildConsult no-human-consultant phrase

---

# Part B — User message text visibility

## Actual component structure

The current Streamlit chat structure:

```text
[data-testid="stChatMessageContent"]
aria-label="Chat message from user"
```

The user bubble is:

```text
background: linear-gradient(135deg, #19110D 0%, #522D14 100%)
color: #fff
```

The user message content is rendered through Streamlit Markdown.

Nested elements include:

- `<p>`
- `<span>`
- `<strong>`
- `<em>`
- `<li>`
- `<ul>`
- `<ol>`
- `<blockquote>`
- `<h1>`–`<h6>`
- `<a>`
- `<code>`
- `<pre>`

## Existing CSS conflict

The existing selector:

```css
[data-testid="stChatMessageContent"] p,
[data-testid="stChatMessageContent"] li,
[data-testid="stChatMessageContent"] td,
[data-testid="stChatMessageContent"] th {
    color: inherit;
}
```

was not enough to force all nested user-message text to white.

Streamlit/Emotion nested Markdown elements can have their own color declarations.

The user bubble had:

```css
color: #fff;
```

but nested elements could still receive:

- Streamlit Markdown paragraph color
- Streamlit Emotion span color
- Strong/em inherited color
- Link-specific color

## Targeted fix

Added user-only descendant selectors:

```css
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] p,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] span,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] strong,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] em,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] li,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] ul,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] ol,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] blockquote,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h1,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h2,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h3,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h4,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h5,
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] h6 {
    color: #FFFFFF !important;
}
```

Links:

```css
[data-testid="stChatMessageContent"][aria-label="Chat message from user"] a {
    color: #F5D9A7 !important;
    text-decoration-color: #F5D9A7;
}
```

This keeps links distinguishable while remaining readable.

## Existing assistant styling preserved

No assistant selector was changed.

Existing assistant bubble:

```text
background: warm ivory
color: dark espresso
```

remains unchanged.

Existing assistant links remain dark brown.

Existing assistant code/pre remains dark text on warm stone.

---

# Browser visual validation

## Actual browser session

A real browser page was used.

Customer account:

```text
customer_demo
```

was signed in.

AI Consultant page was opened.

Test message sent:

```text
Will a human consultant review my brief?
```

AI response:

```text
No. BuildConsult does not currently have a human consultant who reviews your
project brief. Your AI Consultant helps analyze and improve it. Once you
submit it, eligible construction companies can view it and send proposals.
```

The response also offered to work on the brief together.

## Browser-computed user message

Actual browser computed user bubble:

```text
color: rgb(255,255,255)
background: rgba(0,0,0,0)
background-image:
linear-gradient(135deg, rgb(25,17,13) 0%, rgb(82,45,20) 100%)
```

Actual browser-computed user paragraph:

```text
color: rgb(255,255,255)
background: rgba(0,0,0,0)
```

Text:

```text
Will a human consultant review my brief?
```

This confirms:

- Brown user bubble background
- White bubble text
- White nested paragraph text

## Assistant browser-computed

Actual browser-computed assistant bubble:

```text
color: rgb(25,17,13)
background: rgb(245,239,230)
```

Actual browser-computed assistant paragraph:

```text
color: rgb(89,83,80)
background: rgba(0,0,0,0)
```

Assistant appearance was unchanged by the user-only CSS.

## Screenshot limitation

The browser screenshot after sending the test message showed the AI response at the bottom of the viewport.

The user message was above the viewport because the chat scrolled to the latest assistant response.

The browser DOM/computed-style check confirmed:

- User bubble background brown
- User bubble text white
- User paragraph text white

The screenshot did not include the user message in the visible viewport.

Therefore:

- Browser-computed user text was verified
- Browser screenshot did not visibly include the user message
- The user message screenshot was not claimed as visually confirmed

---

# Tests

## Targeted AI/login/portal

Command:

```text
.venv\Scripts\python.exe -m unittest
tests.test_claude_agent
tests.test_login_flow
tests.test_portals
-v
```

Exact result:

```text
Ran 52 tests in 45.160s

OK
```

Therefore:

- 52 tests passed
- 0 failures
- 0 errors

## Full suite

Command:

```text
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Exact result:

```text
Ran 268 tests in 133.753s

OK
```

Therefore:

- 268 tests passed
- 0 failures
- 0 errors

## Python syntax

Command:

```text
.venv\Scripts\python.exe -m py_compile agent.py theme.py tests/test_claude_agent.py
```

Result:

- No syntax error

---

# Files modified

## `agent.py`

Modified:

- `SYSTEM_INSTRUCTION`
- Added no-human-consultant facts
- Added exact response instruction
- Added uncertainty prevention instruction

## `theme.py`

Modified:

- Added targeted user-message descendant white-text selectors
- Added user link gold text
- Preserved assistant selectors
- Preserved brown user bubble background

## `tests/test_claude_agent.py`

Modified:

- Added `test_system_instruction_answers_human_review_clearly`

No other file changed.

---

# Remaining limitations

## Screenshot user message

The browser screenshot after send showed the assistant response, not the user message.

The user message was above the current viewport.

The actual browser DOM/computed style confirmed user paragraph white.

The screenshot did not visibly include the user message.

## AI answer live model behavior

The live browser response was:

```text
No. BuildConsult does not currently have a human consultant who reviews
your project brief. Your AI Consultant helps analyze and improve it.
Once you submit it, eligible construction companies can view it and send
proposals.
```

This live response was verified.

The test suite verifies prompt facts but cannot guarantee every future Claude response.

## Other formatted user content

Browser DOM/computed style confirmed:

- User paragraph white
- User bubble white text

Full browser visual testing was not performed for:

- Bold
- Italic
- Lists
- Links
- Code
- Blockquotes
- Headings

The targeted CSS covers these elements.

---

# Final status

## Completed

- AI system instruction updated with confirmed no-human-consultant facts
- Exact clear response instruction added
- Uncertainty prevention instruction added
- Prompt test added
- User chat descendant white-text selector added
- User links gold/readable
- Brown user bubble preserved
- Assistant chat styling unchanged
- Live browser AI response verified
- Browser user paragraph computed white
- Browser assistant paragraph unchanged
- Full suite passed 268 tests
- Targeted AI/login/portal suite passed 52 tests
- Python syntax compiled

## Partially completed

- User message screenshot did not include user message in viewport
- Full formatted user content visual testing incomplete

## Uncompleted

- Full browser screenshot of user message
- Full formatted chat content visual walkthrough
- Full mobile chat visual walkthrough

The actual user message text is white in browser-computed styles.

The user message screenshot was not available in the visible viewport, so screenshot confirmation is limited.
