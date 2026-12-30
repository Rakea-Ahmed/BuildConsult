"""Consultant portal - the private business workspace.

The consultant sees ALL projects, reviews briefs, runs the status workflow,
assigns companies, reviews and shares proposals, records customer
preferences and introductions. Every action is permission-checked and
logged in project_status_history / consultant_actions.
"""

import pandas as pd
import streamlit as st

import database
import theme
from auth import (
    PermissionError_,
    approve_registration,
    list_pending_registrations,
    list_projects_for_actor,
    list_visible_proposals,
)
from tools import budget_tools, company_tools, customer_tools
from workflow import (
    consultant_approve_brief,
    consultant_assign_company,
    consultant_close_project,
    consultant_record_introduction,
    consultant_reject_brief,
    consultant_revoke_assignment,
    consultant_share_proposal,
    consultant_start_review,
    consultant_update_partnership,
    get_assignments,
    get_consultant_actions,
    get_preferences,
    get_status_history,
    list_all_companies,
)

PAGES = ["Dashboard", "Request Queue", "Project Workspace", "Company Directory"]

STATUS_BADGES = {
    "draft": "⚪ Draft",
    "submitted": "📨 Submitted",
    "under_review": "🔍 Under review",
    "approved": "✅ Approved",
    "company_assigned": "🏗️ Company assigned",
    "proposals_received": "📋 Proposals received",
    "proposals_shared": "📤 Proposals shared",
    "customer_selected": "⭐ Customer selected",
    "introduced": "🤝 Introduced",
    "closed": "🔒 Consultancy completed",
    "pending_review": "📨 Submitted",
    "rejected": "❌ Rejected",
}

PARTNERSHIP_BADGES = {
    "prospect_not_contacted": "🔴 Prospect (not contacted)",
    "contacted": "🟡 Contacted",
    "active_partner": "🟢 Active partner",
    "pending_approval": "⏳ Pending approval",
    "declined": "⚫ Declined",
    "demo_partner": "🧪 Demo partner",
}


def _badge(s):
    return STATUS_BADGES.get(s, s)


def _project_picker(projects, key="ws_project"):
    if not projects:
        st.info("No projects.")
        return None
    opts = {f"#{p['id']} - {p['customer_name']} - {p['house_type']} ({p['location']}) [{_badge(p['status'])}]": p["id"]
            for p in projects}
    label = st.selectbox("Project", list(opts.keys()), key=key)
    return opts[label]


def render(page: str, actor: dict) -> None:
    if page == "Dashboard":
        _dashboard(actor)
    elif page == "Request Queue":
        _queue(actor)
    elif page == "Project Workspace":
        _workspace(actor)
    elif page == "Company Directory":
        _directory(actor)


def _pending_registrations(actor):
    """Self-registered company/consultant accounts awaiting approval."""
    try:
        pending = list_pending_registrations(actor)
    except PermissionError_:
        return
    if not pending:
        return
    st.subheader("Pending registrations")
    st.caption("Self-registered companies and consultants. Approving an account lets them sign in — "
               "it does NOT make a company an active partner (use the Company Directory for that).")
    for reg in pending:
        who = reg.get("company_name") or reg.get("full_name") or reg["username"]
        kind = "🏢 Company" if reg["role"] == "company" else "🧑‍💼 Consultant"
        with st.container(border=True):
            st.markdown(f"**{kind} — {who}**  \n`@{reg['username']}` • {reg.get('email') or 'no email'} • {reg.get('phone') or 'no phone'}")
            if st.button("Approve account", key=f"approve_reg_{reg['id']}"):
                res = approve_registration(reg["id"], actor)
                if "error" in res:
                    st.error(res["error"])
                else:
                    st.success(res["message"])
                st.rerun()


# ---------------------------------------------------------------------------

def _dashboard(actor):
    theme.hero(
        eyebrow="Consultant workspace",
        title="Operations dashboard",
        subtitle="Review incoming briefs, manage company assignments, and guide each project "
                  "from request to introduction.",
    )
    projects = list_projects_for_actor(actor)
    conn = database.get_connection()
    try:
        pending = conn.execute(
            "SELECT COUNT(*) FROM project_requests WHERE status IN ('submitted','under_review','pending_review','draft')"
        ).fetchone()[0]
        in_pipeline = conn.execute(
            "SELECT COUNT(*) FROM project_requests WHERE status NOT IN ('closed','rejected')"
        ).fetchone()[0]
        companies = conn.execute("SELECT COUNT(*) FROM construction_companies").fetchone()[0]
        prospects = conn.execute(
            "SELECT COUNT(*) FROM construction_companies WHERE partnership_status = 'prospect_not_contacted'"
        ).fetchone()[0]
    finally:
        conn.close()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Awaiting review", pending)
    c2.metric("Active projects", in_pipeline)
    c3.metric("Companies (total)", companies)
    c4.metric("Uncontacted prospects", prospects)

    _pending_registrations(actor)

    st.subheader("Projects by status")
    if projects:
        for p in projects:
            with st.container(border=True):
                st.markdown(theme.project_header(p), unsafe_allow_html=True)
                st.caption(f"Customer: {p['customer_name']} • created {str(p.get('created_at'))[:10]}")
    else:
        theme.empty_state("📋", "No projects yet",
                          "New customer requests will appear here.")


def _queue(actor):
    st.title("Request queue")
    st.caption("New and in-review briefs. Approve to unlock company assignment.")
    projects = list_projects_for_actor(actor)
    if not projects:
        theme.empty_state("📥", "Queue is empty", "No customer requests yet.")
        return
    status_filter = st.selectbox(
        "Filter", ["All"] + sorted({p["status"] for p in projects})
    )
    rows = [p for p in projects if status_filter == "All" or p["status"] == status_filter]
    for p in rows:
        with st.container(border=True):
            st.markdown(theme.project_header(p), unsafe_allow_html=True)
            st.caption(f"Customer: {p['customer_name']} • created {str(p.get('created_at'))[:10]}")
            if p["status"] in {"submitted", "under_review", "pending_review", "draft"}:
                c1, c2 = st.columns(2)
                if c1.button("Start review", key=f"sr_{p['id']}"):
                    res = consultant_start_review(p["id"], actor)
                    st.success(res.get("message", res.get("status", "Done"))) if "error" not in res else st.error(res["error"])
                    st.rerun()
                if c2.button("Approve brief", key=f"ap_{p['id']}"):
                    res = consultant_approve_brief(p["id"], actor, "Approved from queue")
                    st.success(res["message"]) if "error" not in res else st.error(res["error"])
                    st.rerun()


def _workspace(actor):
    st.title("Project workspace")
    projects = list_projects_for_actor(actor)
    pid = _project_picker(projects, key="ws_pick")
    if not pid:
        return

    project = next(p for p in projects if p["id"] == pid)
    st.subheader(f"#{pid} — {project['house_type']} in {project['location']}")
    st.markdown(theme.status_pill(project["status"]), unsafe_allow_html=True)
    st.caption(f"Customer: {project['customer_name']}")

    tabs = st.tabs(["Brief & Budget", "Workflow Actions", "Companies & Assignments",
                    "Proposals", "Introduction & Closing", "History & Audit"])

    # -- Brief & Budget ------------------------------------------------------
    with tabs[0]:
        brief = customer_tools.get_project_brief(pid)
        if "error" not in brief:
            with st.container(border=True):
                st.markdown("**Project brief**")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Bedrooms", brief.get("bedrooms") if brief.get("bedrooms") is not None else "—")
                m2.metric("Bathrooms", brief.get("bathrooms") if brief.get("bathrooms") is not None else "—")
                m3.metric("Area", f"{brief.get('estimated_area_sqm')} sqm" if brief.get("estimated_area_sqm") is not None else "—")
                m4.metric("Budget", f"${brief.get('budget'):,.0f}" if brief.get("budget") is not None else "—")
                c1, c2 = st.columns(2)
                c1.write(f"**Land owned:** {'Yes' if brief.get('land_owned') else 'No'}")
                c1.write(f"**Phone:** {brief.get('customer_phone') or '-'}")
                c2.write(f"**Status:** {_badge(brief['status'])}")
                st.markdown("**Requirements**")
                st.info(brief.get("requirements") or "None recorded.")

            with st.expander("Edit requirements"):
                with st.form("edit_brief"):
                    new_req = st.text_area("Requirements", value=brief.get("requirements") or "")
                    new_budget = st.number_input("Budget (USD)", value=float(brief.get("budget") or 0), step=1000.0)
                    new_area = st.number_input("Area (sqm)", value=float(brief.get("estimated_area_sqm") or 0), step=5.0)
                    if st.form_submit_button("Save changes"):
                        res = customer_tools.update_project_requirements(
                            pid,
                            {"requirements": new_req, "budget": new_budget, "estimated_area_sqm": new_area},
                            actor=actor,
                        )
                        st.success(res.get("message", "Saved")) if "error" not in res else st.error(res["error"])
                        st.rerun()

        budget = budget_tools.assess_budget_feasibility(pid)
        if "error" not in budget and budget.get("status") == "no_data":
            st.caption(f"Budget assessment unavailable: {budget.get('reason', '')}")
        elif "error" not in budget and budget.get("status") != "insufficient_data":
            st.markdown("**Budget assessment (illustrative)**")
            st.write(
                f"Est. cost **${budget['estimated_construction_cost']:,.0f}** "
                f"({budget['estimated_area_sqm']} sqm × ${budget['cost_per_sqm_used']:,.0f}/sqm) "
                f"vs budget ${budget.get('customer_budget') or 0:,.0f} → "
                f"**{budget.get('status','').replace('_',' ').title()}**"
            )
            st.caption(
                f"Rate: ${budget['cost_per_sqm_used']:,.0f}/sqm "
                f"({budget['cost_assumption_location']} / {budget['cost_assumption_house_type']})"
            )
            if budget.get("source_note"):
                st.caption(f"Rate source: {budget['source_note']}")
            if budget.get("match_note"):
                st.warning(f"Note: {budget['match_note']}")
            st.caption(budget["disclaimer"])
            st.caption("Rates are sample assumptions stored in the database — not verified Hargeisa market prices.")

    # -- Workflow actions ----------------------------------------------------
    with tabs[1]:
        st.markdown("**Review & approval** (human consultant only)")
        n1, n2 = st.columns(2)
        approve_note = n1.text_area("Approval note (optional)", key=f"approve_note_{pid}",
                                    placeholder="Shown to the customer with the decision")
        reject_note = n2.text_area("Rejection note (optional)", key=f"reject_note_{pid}",
                                   placeholder="Shown to the customer with the decision")
        c1, c2, c3 = st.columns(3)
        if c1.button("Start review", disabled=project["status"] not in {"submitted", "pending_review"}):
            res = consultant_start_review(pid, actor)
            st.success(res.get("message", res.get("status", ""))) if "error" not in res else st.error(res["error"])
            st.rerun()
        if c2.button("Approve brief", type="primary", disabled=project["status"] not in {"draft", "submitted", "under_review", "pending_review", "approved"}):
            res = consultant_approve_brief(pid, actor, approve_note)
            st.success(res["message"]) if "error" not in res else st.error(res["error"])
            st.rerun()
        if c3.button("Reject brief", disabled=project["status"] not in {"draft", "submitted", "under_review", "pending_review"}):
            res = consultant_reject_brief(pid, actor, reject_note)
            st.success(res["message"]) if "error" not in res else st.error(res["error"])
            st.rerun()
        st.caption("Approval and rejection notes are stored separately and shown to the customer as consultant feedback.")

    # -- Proposals -------------------------------------------------------------
    with tabs[3]:
        proposals = list_visible_proposals(actor, pid)
        if not proposals:
            st.info("No proposals yet. Assign a company first.")
        for prop in proposals:
            with st.container(border=True):
                st.markdown(f"### {prop['company_name']} — ${prop['proposed_price']:,.0f} / {prop['estimated_months']} months")
                st.caption(f"Status: {prop.get('status')} • visible to customer: {'Yes' if prop.get('visible_to_customer') else 'No'} • submitted by {prop.get('submitted_by') or '-'}")
                st.write(f"**Includes:** {prop['included_scope']}")
                st.write(f"**Excludes:** {prop['exclusions']}")
                if prop.get("proposal_notes"):
                    st.write(f"**Company notes:** {prop['proposal_notes']}")
                if not prop.get("visible_to_customer") and project["status"] in {"company_assigned", "proposals_received", "proposals_shared"}:
                    if st.button(f"Share proposal #{prop['id']} with customer", key=f"share_{prop['id']}"):
                        res = consultant_share_proposal(pid, prop["id"], actor)
                        st.success(res["message"]) if "error" not in res else st.error(res["error"])
                        st.rerun()

        prefs = get_preferences(pid, actor)
        if prefs:
            st.markdown("**Customer preferences**")
            for pr in prefs:
                st.write(f"- {pr['company_name']} — {str(pr['created_at'])[:10]} {pr['note'] or ''}")

    # -- Companies & assignments (before proposals, matching the real workflow) --
    with tabs[2]:
        if project["status"] in {"approved", "company_assigned", "proposals_received", "proposals_shared"}:
            companies = [c for c in list_all_companies(actor)
                         if c["partnership_status"] in ("demo_partner", "active_partner")]
            if companies:
                opts = {f"{c['company_name']} [{PARTNERSHIP_BADGES.get(c['partnership_status'], c['partnership_status'])}]": c["id"] for c in companies}
                sel = st.selectbox("Eligible company", list(opts.keys()), key=f"assign_{pid}")
                note = st.text_input("Assignment note", key=f"anote_{pid}")
                share = st.checkbox("Share customer contact details with this company", key=f"sharec_{pid}")
                if st.button("Assign company", type="primary"):
                    res = consultant_assign_company(pid, actor, opts[sel], note, share)
                    st.success(res["message"]) if "error" not in res else st.error(res["error"])
                    st.rerun()
            else:
                st.info("No eligible partners. Mark a company as demo/active partner in the Company Directory.")
        else:
            st.caption(f"Assignment unlocks after approval and closes once the customer selects (current: {_badge(project['status'])}).")

        st.markdown("**Current assignments**")
        try:
            assigns = get_assignments(pid, actor)
            for a in assigns:
                st.write(f"- {a['company_name']} — {a['status']} (contact shared: {'Yes' if a['share_contact'] else 'No'}) — by {a['assigned_by']}")
                if a["status"] == "assigned" and project["status"] not in {"closed", "customer_selected", "introduced"}:
                    if st.button(f"Revoke {a['company_name']}", key=f"revoke_{a['id']}"):
                        res = consultant_revoke_assignment(pid, a["company_id"], actor)
                        st.success(res["message"]) if "error" not in res else st.error(res["error"])
                        st.rerun()
        except PermissionError_ as e:
            st.error(str(e))

    # -- Introduction & closing -------------------------------------------------
    with tabs[4]:
        st.markdown("**Customer selection**")
        prefs = get_preferences(pid, actor)
        if prefs:
            for pr in prefs:
                st.write(f"- {pr['company_name']} — {str(pr['created_at'])[:10]} {pr['note'] or ''}")
        else:
            st.caption("No customer preference recorded yet.")

        st.markdown("**Introduction & closing**")
        st.caption("Record the introduction once the customer has selected a company, "
                   "then close the consultancy. Closing ends BuildConsult's involvement — "
                   "the customer and company contract directly. This does not mean a "
                   "contract was signed or construction was completed.")
        intro_note = st.text_input("Introduction note (optional)", key=f"intro_note_{pid}",
                                   placeholder="e.g. shared contact details, meeting arranged")
        c4, c5 = st.columns(2)
        if c4.button("Record introduction", disabled=project["status"] != "customer_selected"):
            res = consultant_record_introduction(pid, actor, intro_note)
            st.success(res["message"]) if "error" not in res else st.error(res["error"])
            st.rerun()
        close_note = st.text_input("Closure note (optional)", key=f"close_note_{pid}")
        if c5.button("Close project", disabled=project["status"] in {"draft", "closed"}):
            res = consultant_close_project(pid, actor, close_note)
            st.success(res["message"]) if "error" not in res else st.error(res["error"])
            st.rerun()

    # -- History -----------------------------------------------------------------
    with tabs[5]:
        st.markdown("**Status history**")
        try:
            for h in get_status_history(pid, actor):
                st.write(f"- **{h['from_status']} → {h['to_status']}** by {h['actor']} — {str(h['created_at'])[:16]} {h['note'] or ''}")
        except PermissionError_ as e:
            st.error(str(e))
        st.markdown("**Consultant audit log**")
        try:
            for a in get_consultant_actions(pid, actor):
                st.write(f"- {a['action']} by {a['actor_name']} — {str(a['created_at'])[:16]} {a['details'] or ''}")
        except PermissionError_ as e:
            st.error(str(e))


def _directory(actor):
    st.title("Company directory")
    st.caption("Real Hargeisa businesses are public listings — NOT partners until you contact and onboard them.")
    companies = list_all_companies(actor)
    if not companies:
        theme.empty_state("🏢", "No companies in directory")
        return
    df = pd.DataFrame(
        [{
            "ID": c["id"],
            "Company": c["company_name"],
            "Type": "🧪 Demo" if c.get("is_demo") else "🏢 Real listing",
            "Location": c["location"],
            "Partnership": PARTNERSHIP_BADGES.get(c.get("partnership_status"), c.get("partnership_status")),
            "Website": c.get("website") or "-",
        } for c in companies]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("**Update partnership status** (after you contact a company)")
    opts = {f"{c['company_name']} [{PARTNERSHIP_BADGES.get(c.get('partnership_status'), '')}]": c["id"] for c in companies}
    sel = st.selectbox("Company", list(opts.keys()), key="dir_sel")
    new_status = st.selectbox("New status", ["prospect_not_contacted", "contacted", "active_partner", "declined"])
    if st.button("Update status"):
        res = consultant_update_partnership(opts[sel], actor, new_status)
        st.success(res["message"]) if "error" not in res else st.error(res["error"])
        st.rerun()

    with st.expander("Notes on real listings"):
        st.write(
            "Hill Development, Daryeel Construction, Sarmad Construction, "
            "Ocean Construction Company and somproperty are publicly listed "
            "Hargeisa businesses. They have NOT confirmed any partnership, "
            "received no proposals from this platform, and cannot log in. "
            "Mark them 'active_partner' only after real onboarding."
        )
