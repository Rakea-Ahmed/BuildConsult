# BuildConsult — AI Construction Consultancy Platform

An AI-assisted construction consultancy and intermediary for Hargeisa. Customers
describe their dream home; the AI consultant organises requirements into a
structured brief; the customer submits the project to eligible construction
companies; companies submit proposals; and the customer compares proposals and
chooses a builder. The customer signs a **direct agreement** with the builder —
the platform never contracts on their behalf.

## Three portals, one database

| Portal | File | What it does |
|---|---|---|
| **Customer** | `portal_customer.py` | Landing page, new request form, AI consultant chat, own briefs, illustrative budget checks, shared proposals, preference selection, journey timeline |
| **Consultant** | `portal_consultant.py` | Dashboard, request queue, project workspace (edit brief, approve/reject, assign companies, share proposals, record introduction), company directory with partnership statuses |
| **Company** | `portal_company.py` | Own profile, assigned opportunities only, masked customer contact (unless shared), proposal submission/update |

## Demo accounts (PIN: `demo123`)

- `customer_demo` — Customer portal
- `consultant_demo` — Consultant dashboard
- `company_demo` / `company_demo2` / `company_demo3` — Company portal (fictional demo builders)

## Project workflow

Current marketplace lifecycle:
`draft → open_for_proposals → proposals_received → customer_selected → closed`

Historical consultant-gated statuses and records remain preserved for
compatibility, but current customer submission opens the project to eligible
companies immediately. No human consultant approval step is required.

## Real vs demo companies

- **Demo companies** (`is_demo=1`, `demo_partner`) — fictional, can receive
  assignments and submit demo proposals.
- **Real Hargeisa listings** — Hill Development, Daryeel Construction,
  Sarmad Construction, Ocean Construction Company, somproperty. Public directory
  records only: `prospect_not_contacted`, `unverified_public_listing`, no login,
  no proposals. The consultant can update `partnership_status` after real
  onboarding.

## Stack

Python 3.13 · Streamlit · SQLite · Anthropic Claude (`anthropic`, Messages
API tool-use) · pandas · python-dotenv

## Run

```powershell
cd "C:\Users\SOOQ ELASER\Desktop\home-construction-agent"
streamlit run app.py
```

Open http://localhost:8501 → pick a portal → sign in with a demo account.

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Structure

```
app.py                  # shell: login + role dispatch
agent.py                # Claude tool-calling agent + demo mode
auth.py                 # demo auth + permission enforcement (Python-level)
workflow.py             # status pipeline, assignments, proposals, preferences
database.py             # schema, migrations, idempotent seeds
portal_customer.py      # customer portal
portal_consultant.py    # consultant dashboard
portal_company.py       # company portal
tools/                  # customer / budget / company / consultant tools
tests/                  # test_mvp.py (15) + test_portals.py (10)
data/home_construction.db
```

## Security notes

- Demo auth is clearly labelled — not production authentication.
- Permissions enforced in `auth.py`/`workflow.py`, not just hidden UI.
- Customers see only their own projects and consultant-shared proposals.
- Companies see only actively assigned projects and their own proposals.
- Real companies cannot be assigned until marked `active_partner`.
- Budget figures are illustrative, never quotations.
