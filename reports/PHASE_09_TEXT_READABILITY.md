# Phase 9 — Text Readability and Contrast Fixes

Checkpoint date: 2026-12-30

## Phase objective

Improve BuildConsult text readability across the application without redesigning the interface or changing business logic.

The phase focused on:

- Dark text on light backgrounds
- Light text on dark backgrounds
- Primary button white labels
- Secondary button dark labels
- User/AI chat Markdown readability
- Alerts
- Tabs
- Sidebar
- Captions
- Form labels
- Dropdowns
- Native Streamlit component overrides

No application layout, spacing, typography, cards, routing, authentication, database, AI, tools or workflow logic was changed.

---

# Files modified

## `theme.py`

Only `theme.py` was modified.

The shared global stylesheet was updated with targeted selectors.

No other application file was changed.

No test file was changed.

No database file was changed.

No dependency was added.

---

# Inspection performed

## Shared theme

`theme.py` was inspected first.

`inject_theme()` injects `_CSS` with:

```python
st.markdown(_CSS, unsafe_allow_html=True)
```

The stylesheet is injected on every Streamlit script execution.

The existing theme already contained:

- Brand palette variables
- Global base text colors
- Button selectors
- Input selectors
- Heading banners
- Tabs
- Alerts
- Chat message selectors
- Sidebar selectors
- Dropdown selectors
- Caption selectors

## Actual Streamlit component structure

AppTest element-tree probes were run for:

- Alerts
- Tabs
- Dropdowns
- Buttons
- Sidebar
- Chat messages

Actual Streamlit structure:

- Alerts are native `Success`, `Warning`, `Error`, and `Info` elements
- Chat messages contain `Markdown` children
- Tabs are native `Tab` children inside `tab_container`
- Sidebar components are native native elements
- Dropdown/selectbox values are rendered through BaseWeb select spans
- Buttons contain native span/paragraph label structure

This confirmed that broad `span` rules could incorrectly affect button labels and selectbox values.

---

# Implemented fixes

## Button labels

Added targeted selectors:

```css
.stButton > button span,
.stFormSubmitButton > button span,
.stButton > button p,
.stFormSubmitButton > button p {
    color: inherit !important;
}
```

Result:

- Primary button labels inherit white text
- Secondary button labels inherit dark espresso text
- Button label spans/paragraphs no longer receive an unrelated sidebar/global color

## Primary buttons

Existing primary button selector remains:

```css
background: linear-gradient(135deg, #C76A44, var(--bc-amber))
color: #fff
```

Primary button labels remain white.

Primary hover remains darker terracotta/brown.

## Secondary buttons

Existing secondary button selector remains:

```css
background: var(--bc-tint)
color: var(--bc-navy)
```

Secondary labels inherit dark espresso text.

## Sidebar

Existing broad sidebar selector:

```css
section[data-testid="stSidebar"] span
```

was still capable of forcing sidebar span text to warm ivory.

This could affect:

- Button label spans
- Selectbox selected value spans
- Radio/select spans
- Other native component spans

Targeted fixes:

```css
section[data-testid="stSidebar"] .stButton > button span {
    color: #19110D !important;
}

section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] span {
    color: #fff !important;
}

section[data-testid="stSidebar"] [data-baseweb="select"] span {
    color: #19110D !important;
}
```

Result:

- Secondary sidebar button label dark
- Primary sidebar button label white
- Sidebar selectbox selected value dark
- Sidebar text elements remain warm ivory

## Dropdown/selectbox

Added:

```css
.stSelectbox [data-baseweb="select"] span {
    color: inherit !important;
}

[data-baseweb="menu"] [role="option"] *,
[data-baseweb="menu"] li * {
    color: inherit !important;
}
```

Selected/hovered dropdown options:

```css
background: #D0C0B4
color: #19110D
```

Hover:

```css
background: #E8DCCB
color: #19110D
```

Result:

- Selected value span inherits dark input text
- Menu option nested spans inherit dark option text
- Selected/hovered option remains readable

## Tabs

Added:

```css
.stTabs [data-baseweb="tab"] * {
    color: inherit !important;
}

.stTabs [aria-selected="true"] * {
    color: var(--bc-navy) !important;
}
```

Result:

- Tab nested spans inherit inactive/active tab color
- Active tab remains dark espresso
- Inactive tab remains warm taupe
- No tab label becomes invisible

## Chat messages

Existing chat bubble selectors remain:

- User bubble dark espresso/brown gradient with white text
- Assistant bubble warm ivory with dark espresso text

Added nested Markdown selectors:

```css
[data-testid="stChatMessageContent"] h1,
[data-testid="stChatMessageContent"] h2,
[data-testid="stChatMessageContent"] h3,
[data-testid="stChatMessageContent"] h4,
[data-testid="stChatMessageContent"] h5,
[data-testid="stChatMessageContent"] h6,
[data-testid="stChatMessageContent"] blockquote {
    color: inherit !important;
}
```

User links:

```css
color: #F5D9A7
```

Assistant links:

```css
color: #522D14
text-decoration-color: #AE5A3A
```

Result:

- User nested headings/blockquote inherit white text
- Assistant nested headings/blockquote inherit dark espresso text
- User links remain light gold
- Assistant links remain dark brown
- Lists/paragraphs already inherited bubble text
- Code/pre remains readable

## Alerts

Existing legacy alert selectors:

```css
.stSuccess
.stWarning
.stError
.stInfo
```

were preserved.

Added current native Streamlit alert structure:

```css
[data-testid="stAlert"] *
```

to inherit alert foreground color.

Added alert kind selectors:

```css
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]),
[data-testid="stAlert"][kind="success"],
.stSuccess
```

and equivalent warning/error/info selectors.

Result:

- Success: olive tint, dark espresso text, olive border
- Warning: warm beige, dark espresso text, terracotta border
- Error: terracotta tint, dark espresso text, terracotta border
- Info: warm beige, dark espresso text, taupe border
- Nested alert text inherits readable foreground

## Captions

Existing caption selector remains:

```css
.stCaption,
[data-testid="stCaptionContainer"] p {
    color: var(--bc-ink-2) !important;
}
```

Sidebar caption override remains warm ivory.

## Form labels

Existing:

```css
label {
    color: var(--bc-ink) !important;
}
```

remains.

Sidebar label override remains warm ivory.

## Input text/placeholders

Existing input selectors remain:

- Typed text dark espresso
- Placeholder warm taupe
- Input background warm ivory
- Input border warm taupe
- Focus terracotta

No broad input text rule was added.

---

# Browser validation

A temporary Streamlit server was started on port 8501.

Browser page:

```text
http://localhost:8501/
```

Browser snapshot confirmed:

- Landing page loaded
- BuildConsult navbar visible
- Hero heading visible
- Existing account button visible
- Choose Your Portal heading visible
- Customer portal card visible
- Company portal card visible
- Administration portal card visible
- Enter Customer/Company/Administration buttons visible
- Footer text visible

Browser screenshot showed:

- Landing hero readable
- Portal card buttons readable
- Existing account button readable
- Footer readable

The temporary server was stopped after validation.

---

# Test results

## Full suite

Command:

```text
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Exact result:

```text
Ran 267 tests in 144.351s

OK
```

Therefore:

- 267 tests passed
- 0 failures
- 0 errors

## Targeted login/portal/comparison UI

Command:

```text
.venv\Scripts\python.exe -m unittest
tests.test_login_flow
tests.test_portals
tests.test_phase3c
-v
```

Exact result:

```text
Ran 44 tests in 35.458s
OK
```

Therefore:

- 44 tests passed
- 0 failures
- 0 errors

Targeted coverage:

- Customer login
- Company login
- Administration sign-in rejection
- Existing account option
- Portal navigation
- Proposal status
- Comparison UI rendering
- Comparison authorization

## Python syntax

Command:

```text
.venv\Scripts\python.exe -m py_compile theme.py
```

Result:

- No syntax error

---

# Completed tasks

- Targeted shared theme readability fixes
- Primary button labels white
- Secondary button labels dark
- Sidebar button labels readable
- Dropdown selected value/readable options
- Tabs readable
- Chat nested Markdown readable
- Chat links readable
- Alerts readable
- Captions readable
- Form labels readable
- Sidebar text readable
- Streamlit actual component structure inspected
- Browser landing/portal validation performed
- Full suite passed
- Targeted UI suite passed
- Python syntax compiled

---

# Partially completed

## Real-browser visual testing

Browser validation was performed for the landing page and portal cards.

Not manually tested in a real browser:

- Alert appearance
- Chat nested Markdown
- Sidebar dropdown selected value/options
- Tab labels
- Form dropdown menus
- Sign-out button
- Mobile responsive layout

The browser tool was available for landing-page validation but not a complete end-to-end visual walkthrough of every portal/page.

---

# Uncompleted

## Full portal visual walkthrough

Not completed:

- Customer portal full page visual walkthrough
- Company portal full page visual walkthrough
- Consultant portal visual walkthrough
- Admin portal visual walkthrough
- Mobile responsive visual walkthrough
- Full chat message visual walkthrough
- Full alert visual walkthrough

The current environment/browser was not used to authenticate every portal and inspect every page.

---

# Remaining issues

## Native Streamlit internal testids

Some Streamlit internal testids can change across Streamlit versions.

Current selectors use:

- `data-testid="stAlert"`
- `data-testid="stAlertContentSuccess"`
- `data-testid="stAlertContentWarning"`
- `data-testid="stAlertContentError"`
- `data-testid="stAlertContentInfo"`
- `data-testid="stChatMessageContent"`
- `data-testid="stSidebar"`
- `data-baseweb="select"`
- `data-baseweb="menu"`
- `role="option"`

These selectors match current Streamlit behavior.

Future Streamlit upgrades may require selector updates.

## `:has()` browser support

Alert selectors use:

```css
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"])
```

Modern browsers support `:has()`.

Legacy browser support may vary.

The kind/legacy class fallbacks remain.

## Full visual testing

Full visual testing remains recommended before customer presentation.

---

# Recommendations

1. Open the app in a real browser.
2. Sign in as customer_demo.
3. Review customer portal:
   - Sidebar
   - Form labels
   - Dropdowns
   - Tabs
   - Alerts
   - Chat user/assistant messages
4. Sign in as company_demo.
5. Review company portal:
   - My Proposals
   - Outcome status
   - Contact display
   - Alerts
   - Dropdowns
6. Review admin panel:
   - Pending company details
   - Buttons
   - Alerts
   - Captions
7. Review mobile width.
8. Review sign-out button.
9. Review primary/secondary button hover states.
10. If Streamlit is upgraded, re-check internal testids.

---

# Final status

## Completed

- Shared theme targeted contrast fixes
- Button label inheritance
- Primary white labels
- Secondary dark labels
- Sidebar button label contrast
- Dropdown option/value contrast
- Tab label contrast
- Chat nested Markdown/link contrast
- Alert native structure contrast
- Caption/form label/sidebar text contrast
- Browser landing/portal validation
- Full suite passed 267 tests
- Targeted UI suite passed 44 tests
- Python syntax compiled

## Partially completed

- Full portal visual walkthrough
- Full alert/chat/dropdown visual walkthrough
- Mobile responsive visual walkthrough

## Uncompleted

- Full customer/company/admin/consultant visual walkthrough
- Full real-browser alert/chat/dropdown/mobile testing

The text readability CSS fixes are complete for the existing application code.
