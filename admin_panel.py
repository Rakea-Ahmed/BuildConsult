"""Admin panel - internal platform administration.

Visible only to authenticated users whose users.is_admin flag is set.
Admin is an internal permission, NOT a marketplace role: customers and
companies remain the only marketplace participants.

Sections:
- Pending company registrations (approve & activate / reject)
- Approved but not yet activated companies (explicit activate)
- Active companies (read-only)
- Rejected registrations (read-only)
"""

import streamlit as st

from auth import (
    activate_company_registration,
    approve_company_registration,
    list_admin_companies,
    list_pending_company_registrations,
    reject_company_registration,
)

_ACTIVE = {"active_partner", "demo_partner"}


def _row(c):
    name = c.get("company_name") or c["username"]
    demo = " 🧪" if c.get("company_is_demo") else ""
    return (f"**{name}{demo}**  \n`@{c['username']}` • "
            f"approval: `{c['approval_status']}` • partnership: `{c['partnership_status']}`")


def _act(res):
    if "error" in res:
        st.error(res["error"])
    else:
        st.success(res["message"])
    st.rerun()


def render(actor: dict) -> None:
    st.title("Admin — company management")
    st.caption("Internal administration. Approving a registration activates the "
               "company immediately. Activation is explicit and idempotent.")
    try:
        companies = list_admin_companies(actor)
        pending_details = {
            r["id"]: r for r in list_pending_company_registrations(actor)
        }
    except Exception as e:
        st.error(str(e))
        return

    pending = [c for c in companies if c["approval_status"] == "pending"]
    inactive = [c for c in companies
                if c["approval_status"] == "approved"
                and c["partnership_status"] not in _ACTIVE]
    active = [c for c in companies if c["partnership_status"] in _ACTIVE]
    rejected = [c for c in companies if c["approval_status"] == "rejected"]

    # -- Pending registrations ---------------------------------------------
    st.subheader("Pending company registrations")
    if not pending:
        st.caption("None.")
    for c in pending:
        with st.container(border=True):
            st.markdown(_row(c), unsafe_allow_html=True)
            details = pending_details.get(c["user_id"])
            if details:
                st.write(f"**Contact:** {details.get('full_name') or '-'}")
                st.write(f"**Email:** {details.get('email') or '-'}")
                st.write(f"**Phone:** {details.get('phone') or '-'}")
                st.write(f"**Registered:** {details.get('created_at') or '-'}")
                st.write(f"**Company:** {details.get('company_name') or '-'}")
            c1, c2 = st.columns(2)
            if c1.button("Approve & activate", key=f"adm_appr_{c['user_id']}", type="primary"):
                _act(approve_company_registration(c["user_id"], actor))
            if c2.button("Reject", key=f"adm_rej_{c['user_id']}"):
                _act(reject_company_registration(c["user_id"], actor))

    # -- Approved but not activated -----------------------------------------
    st.subheader("Approved — awaiting activation")
    if not inactive:
        st.caption("None.")
    for c in inactive:
        with st.container(border=True):
            st.markdown(_row(c), unsafe_allow_html=True)
            if st.button("Activate company", key=f"adm_act_{c['user_id']}", type="primary"):
                _act(activate_company_registration(c["user_id"], actor))

    # -- Active companies ----------------------------------------------------
    st.subheader("Active companies")
    if not active:
        st.caption("None.")
    for c in active:
        with st.container(border=True):
            st.markdown(_row(c), unsafe_allow_html=True)

    # -- Rejected ------------------------------------------------------------
    st.subheader("Rejected registrations")
    if not rejected:
        st.caption("None.")
    for c in rejected:
        with st.container(border=True):
            st.markdown(_row(c), unsafe_allow_html=True)
