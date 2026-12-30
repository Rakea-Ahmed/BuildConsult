"""Construction company portal.

A marketplace-active company sees all customer projects that are open for
proposals, the shared brief (customer contact masked unless shared), and may
submit/update its own proposal. It cannot see other companies' proposals or
projects that are closed / no longer open.
"""

import streamlit as st

import theme
from auth import PermissionError_, list_projects_for_actor, list_visible_proposals
from tools import customer_tools
from workflow import (
    company_submit_proposal,
    get_assignments,
    get_company_profile,
    get_preferences,
    get_selected_customer_contact,
    get_status_history,
    list_company_proposal_projects,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    unread_notification_count,
    update_company_profile,
)

PAGES = ["Overview", "Opportunities", "My Proposals", "Notifications", "Company Profile"]

STATUS_LABELS = {
    "closed": "🔒 Consultancy completed",
}


def _status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def _proposal_status_message(actor, project, prop):
    """Return (level, text) describing where this proposal stands.

    Pure logic (no Streamlit calls) so it can be unit-tested. Only reveals
    whether THIS company was selected - never other companies' details or
    customer notes.
    """
    status = project.get("status")
    if status in {"customer_selected", "introduced", "closed"}:
        prefs = get_preferences(project["id"], actor)
        if prefs:
            selected = any(pr["company_id"] == prop["company_id"] for pr in prefs)
            if selected:
                if status == "customer_selected":
                    return "success", "Customer selected your company — the introduction will be arranged."
                if status == "introduced":
                    return "success", "Customer selected your company — introduction recorded."
                return "success", "Customer selected your company — consultancy completed."
            return "info", "Customer selected another company."
    if prop.get("visible_to_customer"):
        return "success", "Visible to the customer — awaiting their decision."
    return "info", "Submitted — the customer can view it on their project."


def _render_proposal_status(actor, project, prop):
    level, text = _proposal_status_message(actor, project, prop)
    (st.success if level == "success" else st.info)(text)


def render(page: str, actor: dict) -> None:
    if page == "Overview":
        _overview(actor)
    elif page == "Opportunities":
        _opportunities(actor)
    elif page == "My Proposals":
        _my_proposals(actor)
    elif page == "Notifications":
        _notifications(actor)
    elif page == "Company Profile":
        _company_profile(actor)


def _overview(actor):
    theme.hero(
        eyebrow="Company portal",
        title="Your opportunities",
        subtitle="Review assigned projects, submit quotations, and track the customer's decision.",
    )
    profile = get_company_profile(actor)
    if profile:
        st.subheader(profile["company_name"])
        c1, c2 = st.columns(2)
        c1.write(f"**Location:** {profile['location']}")
        c1.write(f"**Services:** {profile['services']}")
        c2.write(f"**Experience:** {profile['experience_years']} years" if profile.get("experience_years") else "")
        c2.write(f"**Partnership:** {profile.get('partnership_status')}")
        if profile.get("is_demo"):
            st.info("🧪 This is a fictional demonstration company account.")
        if profile.get("website"):
            st.write(f"**Website:** {profile['website']}")
        st.write(profile.get("description") or "")

    projects = list_projects_for_actor(actor)
    st.metric("Open opportunities", len(projects))
    st.caption("You see customer projects that are open for proposals.")


def _opportunities(actor):
    st.title("Open opportunities")
    st.caption("Customer projects currently open for proposals. Review the brief, "
               "then submit your quotation — the customer compares all proposals directly.")
    projects = list_projects_for_actor(actor)
    if not projects:
        theme.empty_state("🏗️", "No open projects",
                          "Customer projects open for proposals will appear here.")
        return

    for p in projects:
        with st.container(border=True):
            st.markdown(theme.project_header(p, _status_label(p["status"])),
                        unsafe_allow_html=True)

            brief = customer_tools.get_project_brief(p["id"])
            if "error" not in brief:
                with st.expander("View project brief"):
                    st.write(f"**Type:** {brief.get('house_type')} • **Beds/Baths:** {brief.get('bedrooms')}/{brief.get('bathrooms')}")
                    st.write(f"**Area:** {brief.get('estimated_area_sqm')} sqm • **Land owned:** {'Yes' if brief.get('land_owned') else 'No'}")
                    st.write(f"**Requirements:** {brief.get('requirements') or '-'}")
                    # Contact masking: only shown if consultant shared it
                    try:
                        assigns = get_assignments(p["id"], actor)
                        shared = any(a.get("share_contact") for a in assigns)
                    except PermissionError_:
                        shared = False
                    if shared:
                        st.write(f"**Customer contact:** {brief.get('customer_name')} — {brief.get('customer_phone') or '-'}")
                    else:
                        st.caption("Customer contact details are hidden until the customer selects your company.")

            with st.expander("Submit / update proposal"):
                _proposal_form(actor, p["id"], p["status"])

            with st.expander("My proposals on this project"):
                props = list_visible_proposals(actor, p["id"])
                if not props:
                    st.caption("No proposals submitted yet.")
                for prop in props:
                    st.write(
                        f"**#{prop['id']}** — ${prop['proposed_price']:,.0f} / {prop['estimated_months']} months "
                        f"(status: {prop.get('status')})"
                    )
                    _render_proposal_status(actor, p, prop)


def _proposal_form(actor, project_id: int, project_status: str):
    if project_status not in {"open_for_proposals", "proposals_received", "company_assigned", "proposals_shared"}:
        st.caption(f"Proposals can be submitted while the project accepts them (current: {_status_label(project_status)}).")
        return
    with st.form(f"proposal_{project_id}"):
        c1, c2 = st.columns(2)
        price = c1.number_input("Proposed price (USD)", min_value=0.0, value=60000.0, step=1000.0)
        months = c2.number_input("Estimated completion (months)", min_value=1, max_value=60, value=9)
        included = st.text_area("Included work", placeholder="Foundations, structure, roofing, finishes...")
        excluded = st.text_area("Excluded work", placeholder="Landscaping, furniture, connection fees...")
        notes = st.text_input("Notes for the customer")
        submitted = st.form_submit_button("Submit proposal", type="primary")
    if submitted:
        if not included.strip():
            st.error("Please describe the included work.")
        else:
            res = company_submit_proposal(
                project_id, actor,
                proposed_price=float(price),
                estimated_months=int(months),
                included_scope=included,
                exclusions=excluded,
                proposal_notes=notes,
            )
            if "error" in res:
                st.error(res["error"])
            else:
                st.success(res["message"] + " (Demonstration data)" if actor.get("is_demo") else res["message"])
                st.rerun()


def _my_proposals(actor):
    st.title("My proposals")
    st.caption("Track each quotation's status and outcome. Submitted proposals are "
               "visible to the customer on their project. If the customer selects "
               "your company, their contact details appear here.")
    rows = list_company_proposal_projects(actor)
    if not rows:
        theme.empty_state("📄", "No proposals yet",
                          "Submit a quotation from the Opportunities page.")
        return
    for r in rows:
        with st.container(border=True):
            proj_view = {"id": r["project_id"], "house_type": r["house_type"],
                         "location": r["location"], "status": r["project_status"]}
            st.markdown(
                theme.project_header(proj_view, str(r["proposal_status"]).replace("_", " ")),
                unsafe_allow_html=True,
            )
            m1, m2 = st.columns(2)
            m1.metric("Your price", f"${r['proposed_price']:,.0f}")
            m2.metric("Timeline", f"{r['estimated_months']} months")
            st.markdown(
                f'<div class="bc-prop-block bc-prop-inc"><div class="bc-prop-h">Includes</div>'
                f'<p>{r["included_scope"] or "—"}</p></div>'
                f'<div class="bc-prop-block bc-prop-exc"><div class="bc-prop-h">Excludes</div>'
                f'<p>{r["exclusions"] or "—"}</p></div>'
                + (f'<div class="bc-prop-block bc-prop-note"><div class="bc-prop-h">Notes</div>'
                   f'<p>{r["proposal_notes"]}</p></div>' if r.get("proposal_notes") else ""),
                unsafe_allow_html=True,
            )
            # Outcome + contact sharing
            contact = {"shared": False}
            if r["project_status"] in {"customer_selected", "introduced", "closed"}:
                contact = get_selected_customer_contact(r["project_id"], actor)
            if contact.get("shared"):
                st.success("✅ The customer selected your company for this project.")
                st.info(
                    f"**Customer contact:** {contact['full_name']} — "
                    + (contact.get("phone") or "no phone number provided")
                )
            elif r["proposal_status"] == "selected":
                st.success("✅ The customer selected your company for this project.")
                st.caption("Customer contact details are not available.")
            elif r["proposal_status"] == "not_selected":
                st.info("The customer selected a different company for this project.")
            elif r["project_status"] in {"customer_selected", "introduced", "closed"}:
                st.info("The customer has made their selection for this project.")
            elif r.get("visible_to_customer"):
                st.success("Visible to the customer — awaiting their decision.")
            else:
                st.info("Submitted — the customer can view it on their project.")


def _notifications(actor):
    st.title("Notifications")
    st.caption("Updates about your proposals and project outcomes.")
    unread = unread_notification_count(actor)
    if unread:
        st.markdown(f"**{unread} unread**")
    notes = list_notifications(actor)
    if not notes:
        theme.empty_state("🔔", "No notifications yet",
                          "You'll be notified when a customer selects or declines your proposal.")
        return
    if st.button("Mark all as read"):
        mark_all_notifications_read(actor)
        st.rerun()
    for n in notes:
        with st.container(border=True):
            cols = st.columns([5, 1])
            cols[0].markdown(
                f"**{n['title']}** {'🔵' if not n['read'] else ''}\n\n"
                f"{n['message'] or ''}\n\n"
                f"<small>{str(n['created_at'])[:16].replace('T', ' ')}</small>",
                unsafe_allow_html=True,
            )
            if not n["read"]:
                if cols[1].button("Mark read", key=f"cnr_{n['id']}"):
                    mark_notification_read(n["id"], actor)
                    st.rerun()


def _company_profile(actor):
    st.title("Company profile")
    st.caption("Your public directory profile and business contact details. "
               "Partnership and approval status are managed by the platform admin.")
    profile = get_company_profile(actor)
    if not profile:
        st.error("Company profile not found.")
        return
    st.markdown(
        f"**Status:** {profile.get('partnership_status')} "
        f"{'(demo account)' if profile.get('is_demo') else ''}"
    )
    user = actor
    with st.form("company_profile_form"):
        description = st.text_area("Company description", value=profile.get("description") or "")
        c1, c2 = st.columns(2)
        location = c1.text_input("Location", value=profile.get("location") or "")
        website = c2.text_input("Website", value=profile.get("website") or "")
        services = st.text_area("Services / business details",
                                value=profile.get("services") or "")
        c3, c4 = st.columns(2)
        exp = c3.number_input("Experience (years)", min_value=0, max_value=200,
                              value=int(profile.get("experience_years") or 0))
        email = c4.text_input("Business email", value=user.get("email") or "")
        phone = st.text_input("Business phone", value=user.get("phone") or "")
        if st.form_submit_button("Save profile", type="primary"):
            res = update_company_profile(
                actor,
                description=description, location=location, services=services,
                experience_years=int(exp), website=website,
                contact_email=email, contact_phone=phone,
            )
            if "error" in res:
                st.error(res["error"])
            else:
                st.success(res["message"])
                st.rerun()
