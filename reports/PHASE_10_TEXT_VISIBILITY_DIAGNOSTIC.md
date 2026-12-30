# Phase 10 — Actual Text Visibility Diagnostic and Sign-out Contrast Fix

Checkpoint date: 2026-12-30

## Phase objective

Diagnose the actual remaining text visibility problems reported by BuildConsult testers, instead of adding another generic CSS patch.

The phase focused on:

- Actual rendered component backgrounds
- Actual rendered text colors
- CSS specificity and `!important` conflicts
- Sidebar Sign out label
- Customer dashboard text
- Company dashboard text
- Company My Proposals text
- Chat-related component structure
- Forms, dropdowns, tabs, alerts, captions and dataframes
- Current Streamlit component/testid structure

No business logic, database logic, authentication, AI, workflow or layout was changed.

---

# Files modified

## `theme.py`

Only `theme.py` was modified.

Specific targeted rules added:

```css
section[data-testid="stSidebar"] .stButton > button p {
    color: #19110D !important;
}

section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] p {
    color: #fff !important;
}
```

These rules apply only to sidebar button label paragraphs.

No other application file was changed.

No test file was changed.

No database file was changed.

No dependency was added.

---

# Actual problem diagnosed

## Sidebar Sign out label

Component:

- Sidebar Sign out secondary button
- Customer and company portals
- Button label rendered as a Markdown `<p>` inside a button span

Actual before-fix computed colors:

```text
Button background: rgb(208,192,180)
Button color: rgb(25,17,13)
Button span color: rgb(25,17,13)
Button paragraph color: rgb(245,239,230)
```

The visible label is the paragraph.

The paragraph was warm ivory on a warm beige button background.

Contrast was poor and the label appeared difficult or impossible to read.

## CSS conflict causing the problem

Broad sidebar rule:

```css
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] .stMarkdown,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
    color: #F5EFE6 !important;
}
```

This rule forced all sidebar paragraphs to warm ivory.

The Sign out button label is a paragraph:

```html
<button>
  <span>
    <span style="display: contents;">
      <div data-testid="stMarkdownContainer">
        <p>Sign out</p>
      </div>
    </span>
  </span>
</button>
```

Generic button label rule:

```css
.stButton > button p,
.stFormSubmitButton > button p {
    color: inherit !important;
}
```

This rule did not override the later/sidebar-specific paragraph rule because the sidebar rule had:

- Higher specificity
- `!important`
- Later source order

The visible paragraph therefore remained warm ivory.

## Specific correction

Added targeted sidebar button paragraph rules:

```css
section[data-testid="stSidebar"] .stButton > button p {
    color: #19110D !important;
}

section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] p {
    color: #fff !important;
}
```

These rules apply only to sidebar button label paragraphs.

They do not change all sidebar paragraphs.

They do not change input text.

They do not change navigation labels.

They do not change other sidebar text.

## Actual after-fix computed colors

Browser-computed Sign out button:

```text
Button background: rgb(208,192,180)
Button color: rgb(25,17,13)
Button span color: rgb(25,17,13)
Button paragraph color: rgb(25,17,13)
```

The visible Sign out paragraph is now dark espresso on warm beige.

---

# Actual browser validation performed

## Landing page

Browser page:

```text
http://localhost:8501/
```

Validated:

- BuildConsult navbar visible
- Hero heading visible
- Hero paragraph visible
- Hero meta visible
- Existing account button visible
- Choose Your Portal heading visible
- Customer card visible
- Company card visible
- Administration card visible
- Enter portal buttons visible
- Footer visible

Browser screenshot showed:

- Hero heading white on dark architectural image/overlay
- Hero paragraph white/ivory on dark overlay
- Hero meta warm ivory
- Portal card text dark on warm ivory/warm beige/stone cards
- Portal entry buttons dark text on warm beige

## Customer home

Authenticated customer browser session:

- Customer portal
- Demo Customer account
- Home page

Validated:

- Sidebar BuildConsult text
- Customer Portal label
- Signed in as Demo Customer
- Demo account label
- Sidebar navigation labels
- Sign out button
- Customer portal heading
- Hero paragraph
- Budget meta
- Your projects heading
- Project cards
- Project status pills
- Project title/meta/budget

Browser-computed project card:

```text
Project card background: rgb(245,239,230)
Project title color: rgb(25,17,13)
Project meta color: rgb(89,83,80)
Project budget color: rgb(25,17,13)
```

Result:

- Project title/budget dark espresso
- Project meta warm taupe
- Card background warm ivory
- Readable contrast

## Company overview

Authenticated company browser session:

- Company portal
- Demo Company 1 account
- Overview page

Validated:

- Sidebar BuildConsult
- Company Portal label
- Signed in as Demo Company 1
- Demo account label
- Sidebar navigation labels
- Sign out button
- Company profile heading
- Location/services/experience/partnership text
- Demo account info alert
- Fictional demonstration company text
- Open opportunities metric
- Open opportunities caption

Browser-computed info alert:

```text
Alert background: rgb(208,192,180)
Alert text color: rgb(25,17,13)
Alert border: rgb(89,83,80)
Alert inner content testid: stAlertContentInfo
```

Result:

- Info alert text dark espresso on warm beige
- Readable contrast

Browser-computed metric:

```text
Metric background: rgb(245,239,230)
Metric text color: rgb(237,235,232)
```

The metric container was inspected, but the metric label/value nested elements have separate Streamlit styles.

The browser screenshot showed:

- Open opportunities label dark/visible
- Metric value dark/visible

The metric container parent color was inherited gray, but nested metric label/value elements use their own Streamlit emotion styles.

This is a current Streamlit internal style detail.

## Company My Proposals

Authenticated company browser session:

- Company portal
- Demo Company 1 account
- My Proposals page

Validated:

- Page heading
- Page description
- Project #1 card
- Proposal status `shared`
- Your price
- Timeline
- Includes block
- Excludes block
- Awaiting decision status

Browser screenshot showed:

- Your price dark/visible
- Timeline dark/visible
- Includes text dark/visible
- Excludes text dark/visible
- Status text dark/visible

The page currently has no selected-company contact row for Demo Company 1 because project 1 is not selected for Demo Company 1.

Contact-sharing UI could not be visually tested with a selected company account in the current browser session.

## Customer sign-in

Browser validation:

- Customer sign-in heading visible
- Username label visible
- Password/PIN label visible
- Sign in button visible
- Create customer account button visible
- Demo account caption visible

## Company sign-in

Browser validation:

- Company sign-in heading visible
- Username label visible
- Password/PIN label visible
- Sign in button visible
- Register company button visible
- Demo account caption visible

---

# Other actual component findings

## Sidebar radio labels

Current browser-computed radio label:

```text
color: rgb(245,239,230)
background: transparent
display: block
```

Result:

- Sidebar radio labels warm ivory on dark espresso/brown
- Readable

## Sidebar signed-in caption

Current browser-computed signed-in caption:

```text
color: warm ivory
background: transparent
```

Result:

- Signed-in account text readable on dark sidebar

## Alerts

Current native Streamlit info alert:

```text
Alert background: rgb(208,192,180)
Alert text color: rgb(25,17,13)
Alert border: rgb(89,83,80)
Alert inner testid: stAlertContentInfo
```

Current alert selector matching:

```text
data-testid="stAlert": true
data-testid="stAlert":has(stAlertContentInfo): true
kind="info": false
.stInfo: false
```

The `:has()` selector successfully matched the current native alert structure.

The alert text is dark espresso on warm beige.

## Streamlit heading banner

Current browser-computed heading:

```text
Heading banner background: rgb(25,17,13)
Heading span color: rgb(255,255,255)
```

Result:

- White heading text on deep espresso banner
- Readable

## Dataframes

Current portal consultant directory uses:

```python
st.dataframe(df, use_container_width=True, hide_index=True)
```

The current theme only sets:

```css
[data-testid="stDataFrame"] {
    color: var(--bc-ink);
}
```

Current Streamlit dataframe internal table cells use their own emotion styles.

The current theme does not directly target dataframe header/cell text.

This is a remaining visual-test area.

---

# CSS conflicts diagnosed

## Broad sidebar paragraph rule

```css
section[data-testid="stSidebar"] p {
    color: #F5EFE6 !important;
}
```

Affected:

- Sidebar paragraph text
- Sidebar button label paragraphs
- Sidebar caption paragraphs
- Sidebar signed-in text paragraphs

This rule is correct for normal sidebar paragraphs.

It was incorrect for secondary sidebar button label paragraphs.

## Generic button label inheritance

```css
.stButton > button p {
    color: inherit !important;
}
```

This rule is correct for normal buttons.

It was not strong enough to override the later sidebar paragraph rule.

## Sidebar button span rule

```css
section[data-testid="stSidebar"] .stButton > button span {
    color: #19110D !important;
}
```

This rule correctly made span label text dark.

It did not affect the nested paragraph because the paragraph is a separate element.

## Sidebar primary button paragraph

Primary sidebar buttons need white paragraph text.

The new targeted rule:

```css
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] p {
    color: #fff !important;
}
```

addresses that.

## `!important` source order

The broad sidebar paragraph rule was:

- More specific
- `!important`
- Later source order

It therefore won over generic button inheritance.

The targeted paragraph rule now:

- Targets only sidebar button paragraphs
- Has higher specificity
- Uses `!important`
- Applies after the broad rule

---

# Remaining visual-test limitations

## Customer AI Consultant chat

The browser session could not reliably reach the AI Consultant page through automation.

The current page navigation was not visually tested for:

- User chat bubble
- AI chat bubble
- Nested Markdown
- Links
- Code
- Lists
- Headings
- Blockquotes

The CSS selectors are present, but real browser chat visual testing remains incomplete.

## Admin portal

Admin portal visual testing requires an authenticated current admin account.

The current database had no admin account at the time of the earlier inspection.

The current browser account was company_demo.

Admin page visual testing was not performed.

## Consultant portal

Current app has no active consultant portal.

The consultant portal file is retired/preserved.

No current consultant visual page exists.

## Mobile

Mobile responsive visual testing was not performed.

## Dropdowns

Dropdown selected values/options were inspected through component structure and CSS, but full browser menu visual testing was incomplete.

## Tabs

Tabs were inspected through component structure and CSS.

Full browser tab visual testing was incomplete.

## Full alert visual testing

Current native info alert was browser-validated.

Success/warning/error alerts were not all browser-validated.

## Full dataframe visual testing

The consultant directory dataframe was not visually tested in a real browser.

---

# Tests

## Full suite

Command:

```text
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Exact result:

```text
Ran 267 tests in 163.797s

OK
```

Therefore:

- 267 tests passed
- 0 failures
- 0 errors

## Targeted UI suite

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
Ran 44 tests in 41.360s

OK
```

Therefore:

- 44 tests passed
- 0 failures
- 0 errors

## Python syntax

Command:

```text
.venv\Scripts\python.exe -m py_compile theme.py
```

Result:

- No syntax error

---

# Final status

## Completed

- Actual current database/browser component diagnosis
- Actual Sign out paragraph conflict identified
- Targeted Sign out paragraph CSS fix
- Customer home browser validation
- Company overview browser validation
- Company My Proposals browser validation
- Customer sign-in browser validation
- Company sign-in browser validation
- Native info alert browser validation
- Sidebar radio label browser validation
- Sidebar sign-out computed-color validation
- Full suite passed
- Targeted UI suite passed
- Python syntax compiled

## Partially completed

- Customer AI chat visual testing
- Dropdown/menu visual testing
- Tab visual testing
- Full alert visual testing
- Full dataframe visual testing
- Mobile visual testing

## Uncompleted

- Admin portal visual testing
- Consultant portal visual testing
- Full customer AI chat visual walkthrough
- Full mobile responsive visual walkthrough

The actual Sign out label visibility problem is fixed and browser-computed.

The current theme still needs real-browser visual testing for chat, admin, full dropdown/menu, full alert, full dataframe and mobile areas.
