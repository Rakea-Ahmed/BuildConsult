"""Customer portal - the public-facing experience.

A logged-in customer sees ONLY their own projects, briefs, budget
assessments, shared proposals and journey status. All data access goes
through permission-checked functions in auth.py / workflow.py.
"""

import json
import re

import streamlit as st

import comparison
import database
import file_import
import theme
import conversations
from agent import get_agent, get_ai_service_status
from auth import PermissionError_, list_projects_for_actor, list_visible_proposals
from tools import budget_tools, customer_tools
from workflow import (
    customer_set_preference,
    customer_submit_project,
    get_preferences,
    get_project_reviews,
    get_status_history,
    list_customer_assigned_companies,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    unread_notification_count,
)

PAGES = ["Home", "AI Consultant", "My Projects", "Proposals & Decision", "Notifications", "Assigned Companies"]

STATUS_LABELS = {
    "draft": "📝 Draft",
    "submitted": "📨 Submitted",
    "under_review": "🔍 Under review",
    "approved": "✅ Approved",
    "company_assigned": "🏗️ Company assigned",
    "proposals_received": "📋 Proposals received",
    "proposals_shared": "📤 Proposals shared",
    "customer_selected": "⭐ You selected a company",
    "introduced": "🤝 Introduction made",
    "closed": "🔒 Consultancy completed",
    "pending_review": "📨 Submitted",
    "rejected": "❌ Rejected",
}


def _status_badge(status: str) -> str:
    return STATUS_LABELS.get(status, status)


# Clean labels for the stepper (emoji stripped - pills carry their own dot)
_STEPPER_LABELS = {
    "draft": "Draft", "submitted": "Submitted", "under_review": "In review",
    "approved": "Approved", "company_assigned": "Company assigned",
    "proposals_received": "Proposals in", "proposals_shared": "Proposals shared",
    "customer_selected": "You selected", "introduced": "Introduced", "closed": "Completed",
}


def _progress_stepper(status: str) -> None:
    """Show the real workflow position using only database.WORKFLOW_STATUSES.
    'rejected'/'pending_review' are branch states, never pipeline stages."""
    if status == "rejected":
        st.caption("❌ This request was rejected — see review notes below, then resubmit.")
        return
    if status == "pending_review":
        st.caption("📨 Submitted — submit this project again to share it with construction companies.")
        return
    if status not in database.WORKFLOW_STATUSES:
        st.caption(f"Status: {_status_badge(status)}")
        return
    st.markdown(
        theme.stepper_html(status, database.WORKFLOW_STATUSES, _STEPPER_LABELS),
        unsafe_allow_html=True,
    )


def _own_projects(actor):
    return list_projects_for_actor(actor)


def _project_options(projects):
    return {f"#{p['id']} - {p['house_type']} in {p['location']} [{_status_badge(p['status'])}]": p["id"]
            for p in projects}


def render(page: str, actor: dict) -> None:
    if page == "Home":
        _home(actor)
    elif page == "AI Consultant":
        _ai_consultant(actor)
    elif page == "My Projects":
        _my_projects(actor)
    elif page == "Assigned Companies":
        _assigned_companies(actor)
    elif page == "Proposals & Decision":
        _proposals(actor)
    elif page == "Notifications":
        _notifications(actor)


# ---------------------------------------------------------------------------

def _home(actor):
    theme.hero(
        eyebrow="Customer portal",
        title="Plan your construction project",
        subtitle="Chat with the AI consultant to describe your dream home, or fill in a request manually. "
                  "Your AI Consultant will help analyze and improve your project brief before it is shared with construction companies.",
        meta="Budget figures are illustrative estimates — not quotations.",
    )
    projects = _own_projects(actor)
    st.subheader("Your projects")
    if not projects:
        theme.empty_state("🏗️", "No projects yet",
                          "Start by chatting with the AI Consultant — or use the manual form below.")
    for p in projects:
        with st.container(border=True):
            st.markdown(theme.project_header(p, _STEPPER_LABELS.get(p["status"], p["status"])),
                        unsafe_allow_html=True)
    with st.expander("Prefer a form? Create a request manually"):
        _request_form(actor)


def _request_form(actor):
    """Manual project creation form - the non-AI alternative, embedded in the
    AI Consultant page so there is a single 'start a project' destination."""
    st.markdown("**Manual request form**")
    st.caption("Prefer a form? Describe your project here instead of chatting.")
    with st.form("customer_project_form"):
        c1, c2 = st.columns(2)
        location = c1.text_input("Where do you want to build? *", placeholder="e.g. Hargeisa")
        house_type = c2.selectbox("Type of home *", ["villa", "house", "apartment", "duplex", "other"])
        c3, c4, c5 = st.columns(3)
        bedrooms = c3.number_input("Bedrooms", min_value=0, max_value=20, value=3)
        bathrooms = c4.number_input("Bathrooms", min_value=0, max_value=20, value=2)
        area = c5.number_input("Estimated built-up area (sqm)", min_value=0.0, value=150.0, step=5.0)
        c6, c7 = st.columns(2)
        budget = c6.number_input("Budget (USD)", min_value=0.0, value=50000.0, step=1000.0)
        land_owned = c7.checkbox("I already own the land")
        requirements = st.text_area("Anything else? (style, features, parking, timeline)")
        submitted = st.form_submit_button("Create my brief", type="primary")

    if submitted:
        if not location.strip():
            st.error("Location is required.")
        else:
            # Resolve the customer's display name/phone from their account.
            conn = database.get_connection()
            try:
                cust = conn.execute(
                    "SELECT * FROM customers WHERE id = ?", (actor["customer_id"],)
                ).fetchone()
            finally:
                conn.close()
            result = customer_tools.create_project_brief(
                full_name=(cust["full_name"] if cust else actor.get("full_name") or "Customer"),
                phone=(cust["phone"] if cust else ""),
                customer_id=actor["customer_id"],
                location=location,
                house_type=house_type,
                bedrooms=int(bedrooms),
                bathrooms=int(bathrooms),
                estimated_area_sqm=float(area),
                budget=float(budget),
                land_owned=land_owned,
                requirements=requirements,
            )
            if "error" in result:
                st.error(result["error"])
            else:
                st.success(f"Brief #{result['project_id']} created. Track it under 'My Projects'.")
                st.session_state["customer_project_id"] = result["project_id"]


_SUGGESTIONS = [
    "I want to build a villa in Hargeisa",
    "How much would a 3-bedroom house cost?",
    "What information do you need from me?",
]


def _fresh_chat(customer_id: int) -> dict:
    """An unsaved new conversation - persisted on first message."""
    agent = get_agent()
    agent.reset()
    if hasattr(agent, "customer_id"):
        agent.customer_id = customer_id
    return {
        "customer_id": customer_id,
        "conversation_id": None,
        "messages": [],
        "project_id": None,
        "agent": agent,
    }


def _load_chat(customer_id: int, conversation_id: int) -> dict | None:
    """Load a persisted conversation - returns None if not owned/found."""
    conv = conversations.get_conversation(conversation_id, customer_id)
    if conv is None:
        return None
    agent = get_agent()
    agent.reset()
    if hasattr(agent, "customer_id"):
        agent.customer_id = customer_id
    if conv.get("agent_state"):
        try:
            agent.load_state(json.loads(conv["agent_state"]))
        except Exception:
            pass  # corrupt state -> start agent fresh, keep messages
    return {
        "customer_id": customer_id,
        "conversation_id": conv["id"],
        "messages": conv["messages"],
        "project_id": conv.get("project_id"),
        "agent": agent,
    }


def _persist_chat(chat: dict) -> None:
    """Write the current conversation + agent state to the database."""
    cid = chat.get("customer_id")
    conv_id = chat.get("conversation_id")
    if conv_id is None:
        conv = conversations.create_conversation(cid)
        conv_id = conv["id"]
        chat["conversation_id"] = conv_id
    agent = chat.get("agent")
    state = agent.export_state() if agent and hasattr(agent, "export_state") else None
    conversations.save_agent_state(conv_id, cid, state, chat.get("project_id"))


def _send_chat(actor, chat, prompt: str, attachment: dict | None = None) -> None:
    """Append a user message, get the agent reply, persist both.

    `attachment` is {"filename": str, "text": str} - extracted document text
    is folded into the agent prompt but only the filename is shown/stored
    in the visible message history.
    """
    cid = actor.get("customer_id")
    agent_obj = chat["agent"]
    agent_prompt = prompt
    display = prompt
    if attachment:
        agent_prompt = file_import.build_prompt_with_attachment(
            attachment["filename"], attachment["text"], prompt)
        display = (f"📎 {attachment['filename']}\n\n{prompt}"
                   if prompt else f"📎 {attachment['filename']}")
    chat["messages"].append({"role": "user", "content": display})
    with st.chat_message("user"):
        st.markdown(display)
    with st.chat_message("assistant"):
        with st.spinner("Consultant is thinking..."):
            out = agent_obj.respond(
                agent_prompt,
                project_id=chat.get("project_id"),
                customer_id=cid,
            )
        st.markdown(out["reply"])
    chat["messages"].append({"role": "assistant", "content": out["reply"]})
    if out.get("project_id"):
        chat["project_id"] = out["project_id"]
        st.success(f"Project brief #{out['project_id']} created — find it under 'My Projects'.")
    # Persist user + assistant messages and agent state.
    conv_id = chat.get("conversation_id")
    if conv_id is None:
        conv = conversations.create_conversation(cid)
        conv_id = conv["id"]
        chat["conversation_id"] = conv_id
    stored_user = display
    if attachment:
        stored_user = (f"[Attached document: {attachment['filename']}]\n"
                       + (prompt or "")).strip()
    conversations.append_message(conv_id, cid, "user", stored_user)
    conversations.append_message(conv_id, cid, "assistant", out["reply"])
    _persist_chat(chat)


def _chat_sidebar(actor, chat):
    """Collapsible conversation panel: brand, New chat, history list."""
    cid = actor.get("customer_id")
    c_top, c_close = st.columns([3, 1])
    c_top.markdown(
        '<div style="font-weight:800;font-size:1.05rem;color:#19110D;letter-spacing:-.01em">'
        'BuildConsult</div>'
        '<div style="font-size:.72rem;color:#595350;margin-bottom:12px">AI Consultant</div>',
        unsafe_allow_html=True,
    )
    if c_close.button("✕", key="chat_sb_close", help="Close history"):
        st.session_state["chat_sb_open"] = False
        st.rerun()
    if st.button("＋ New chat", use_container_width=True, type="primary", key="new_chat"):
        st.session_state["cust_chat"] = _fresh_chat(cid)
        st.session_state["chat_sb_open"] = False
        st.rerun()
    st.markdown('<div class="bc-chat-history-label">Chat history</div>', unsafe_allow_html=True)
    convos = conversations.list_conversations(cid)
    if not convos:
        st.caption("No previous conversations yet.")
        return
    current = chat.get("conversation_id")
    for c in convos[:30]:
        is_active = c["id"] == current
        label = ("● " if is_active else "") + c["title"]
        if st.button(label, key=f"conv_{c['id']}", use_container_width=True,
                     help=f"{c['message_count']} messages"):
            loaded = _load_chat(cid, c["id"])
            if loaded:
                st.session_state["cust_chat"] = loaded
                st.session_state["chat_sb_open"] = False
                st.rerun()


def _chat_main(actor, chat):
    """Main conversation area: messages + composer (no header chrome)."""
    for msg in chat["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if not chat["messages"]:
        st.markdown(
            '<div class="bc-welcome"><h3 style="margin:0">How can I help you build?</h3>'
            '<div style="font-size:.85rem;color:#595350;margin-top:4px">Try asking:</div></div>',
            unsafe_allow_html=True,
        )
        cols = st.columns(3)
        for i, s in enumerate(_SUGGESTIONS):
            if cols[i].button(s, key=f"sug_{i}", use_container_width=True):
                _send_chat(actor, chat, s)
                st.rerun()

    # Composer: [+] attach button beside the chat input (ChatGPT-style).
    col_attach, col_input = st.columns([0.7, 11.3])
    with col_attach:
        if st.button("＋", key="attach_open", help="Attach a PDF or DOCX document"):
            st.session_state["import_open"] = True
            st.rerun()
    with col_input:
        prompt = st.chat_input("Describe your dream home...")

    # Attachment panel - only visible after pressing + or while a file is staged.
    uploaded = st.session_state.get("chat_import")
    if st.session_state.get("import_open") or uploaded is not None:
        uploaded = st.file_uploader(
            "Attach a document",
            type=["pdf", "docx"],
            accept_multiple_files=False,
            key="chat_import",
            label_visibility="collapsed",
            help="PDF or DOCX, max 5 MB. Text is extracted and included with your message.",
        )
        if uploaded is not None:
            c_name, c_remove = st.columns([5, 1])
            c_name.caption(f"📎 {uploaded.name} ({uploaded.size / 1024:.0f} KB)")
            if c_remove.button("✕", key="import_remove", help="Remove attachment"):
                st.session_state.pop("chat_import", None)
                st.session_state["import_open"] = False
                st.rerun()
        else:
            if st.button("Cancel", key="import_cancel"):
                st.session_state["import_open"] = False
                st.rerun()

    if prompt:
        attachment = None
        if uploaded is not None:
            try:
                text = file_import.extract_text(uploaded.name, uploaded.getvalue())
                attachment = {"filename": uploaded.name, "text": text}
            except file_import.ImportError_ as exc:
                st.error(str(exc))
                st.stop()
        _send_chat(actor, chat, prompt, attachment=attachment)
        st.session_state.pop("chat_import", None)
        st.session_state["import_open"] = False
        st.rerun()


def _ai_consultant(actor):
    cid = actor.get("customer_id")
    ai_status = get_ai_service_status()
    if not ai_status["configured"]:
        st.warning(ai_status["message"])

    # Session state holds the live chat; DB holds history.
    if "cust_chat" not in st.session_state or st.session_state.cust_chat.get("customer_id") != cid:
        st.session_state["cust_chat"] = _fresh_chat(cid)
    chat = st.session_state["cust_chat"]

    if st.session_state.get("chat_sb_open"):
        left, right = st.columns([1, 3.4])
        with left:
            _chat_sidebar(actor, chat)
        with right:
            _chat_main(actor, chat)
    else:
        if st.button("☰ Chat history", key="chat_sb_toggle"):
            st.session_state["chat_sb_open"] = True
            st.rerun()
        _chat_main(actor, chat)


def _my_projects(actor):
    st.title("My projects")
    projects = _own_projects(actor)
    if not projects:
        theme.empty_state("📋", "No projects yet",
                          "Start a project from the AI Consultant page.")
        return
    for p in projects:
        with st.container(border=True):
            st.markdown(theme.project_header(p, _STEPPER_LABELS.get(p["status"], p["status"])),
                        unsafe_allow_html=True)
            _progress_stepper(p["status"])

            brief = customer_tools.get_project_brief(p["id"])
            if "error" not in brief:
                with st.expander("View brief"):
                    st.write(f"**Requirements:** {brief.get('requirements') or '-'}")
                    st.write(f"**Land owned:** {'Yes' if brief.get('land_owned') else 'No'}")

            budget = budget_tools.assess_budget_feasibility(p["id"])
            if "error" not in budget and budget.get("status") == "no_data":
                st.caption(f"Budget assessment unavailable: {budget.get('reason', '')}")
            elif "error" not in budget and budget.get("status") != "insufficient_data":
                with st.expander("Budget assessment (illustrative)"):
                    st.write(f"Estimated cost: **${budget['estimated_construction_cost']:,.0f}** vs budget ${budget.get('customer_budget') or 0:,.0f} — {budget.get('status','').replace('_',' ').title()}")
                    st.write(f"- Project area: {budget['estimated_area_sqm']} sqm")
                    st.write(f"- Rate used: ${budget['cost_per_sqm_used']:,.0f}/sqm ({budget['cost_assumption_location']} / {budget['cost_assumption_house_type']})")
                    if budget.get("source_note"):
                        st.caption(f"Rate source: {budget['source_note']}")
                    if budget.get("match_note"):
                        st.warning(f"Note: {budget['match_note']}")
                    st.caption(budget["disclaimer"])
                    st.caption("Rates are sample assumptions stored in the database — not verified Hargeisa market prices.")

            if p["status"] in {"draft", "pending_review", "rejected"}:
                if st.button(f"Submit #{p['id']} to companies", key=f"submit_{p['id']}"):
                    res = customer_submit_project(p["id"], actor)
                    if "error" in res:
                        st.error(res["error"])
                    else:
                        st.success(res["message"])
                        st.rerun()

            with st.expander("Review notes"):
                try:
                    reviews = get_project_reviews(p["id"], actor)
                except PermissionError_:
                    reviews = []
                if not reviews:
                    st.caption("No review notes yet.")
                for rv in reviews:
                    decision = "✅ Approved" if rv["decision"] == "approved" else "❌ Rejected"
                    st.write(f"**{decision}** by {rv['consultant_name']} — {str(rv['reviewed_at'])[:10]}")
                    if rv.get("review_notes"):
                        st.write(f"Notes: {rv['review_notes']}")

            with st.expander("Journey timeline"):
                try:
                    history = get_status_history(p["id"], actor)
                    for h in history:
                        st.write(f"- **{h['to_status']}** by {h['actor']} — {h['created_at'][:10]} {h['note'] or ''}")
                except PermissionError_ as e:
                    st.error(str(e))


def _assigned_companies(actor):
    st.title("Historical company assignments")
    st.caption("Construction companies recorded as assigned to your projects. "
               "Current marketplace projects are open to eligible companies, "
               "and you review proposals under 'Proposals & Decision'.")
    rows = list_customer_assigned_companies(actor)
    if not rows:
        theme.empty_state("🏢", "No company assignments recorded",
                          "Current marketplace projects are open to eligible construction "
                          "companies. Historical assignments, when present, appear here.")
        return
    # Group by project for readability.
    by_project = {}
    for r in rows:
        by_project.setdefault((r["project_id"], r["house_type"], r["project_location"], r["project_status"]), []).append(r)
    for (pid, house_type, location, pstatus), items in by_project.items():
        st.markdown(f"### Project #{pid} — {house_type or 'Project'} in {location or 'location TBD'}")
        st.caption(f"Project status: {_status_badge(pstatus)}")
        for r in items:
            with st.container(border=True):
                name = r["company_name"] + (" 🧪" if r.get("is_demo") else "")
                st.markdown(f"### {name}")
                details = []
                if r.get("location"):
                    details.append(f"Location: {r['location']}")
                if r.get("services"):
                    details.append(f"Services: {r['services']}")
                if details:
                    st.caption(" • ".join(details))
                st.caption(f"Assigned {str(r['assigned_at'])[:10]} — awaiting their quotation")


def _proposals(actor):
    st.title("Proposals & your decision")
    st.caption("All proposals submitted by construction companies for your project.")
    projects = _own_projects(actor)
    if not projects:
        st.info("No projects yet.")
        return
    opts = _project_options(projects)
    sel = st.selectbox("Select project", list(opts.keys()))
    pid = opts[sel]
    project = next((p for p in projects if p["id"] == pid), None)

    proposals = list_visible_proposals(actor, pid)
    if not proposals:
        theme.empty_state("📋", "No proposals yet",
                          "Construction companies can submit quotations here once your project is open.")
    else:
        st.subheader("Compare proposals")
        project_budget = project.get("budget") if project else None
        for prop in proposals:
            with st.container(border=True):
                st.markdown(
                    f"### {prop['company_name']} "
                    + theme.pill("Demo company" if prop.get("company_is_demo") else "Directory listing",
                                 "draft"),
                    unsafe_allow_html=True,
                )
                c1, c2 = st.columns(2)
                c1.metric("Price", f"${prop['proposed_price']:,.0f}")
                c2.metric("Duration", f"{prop['estimated_months']} months")
                # Budget comparison - informational only, never a rejection.
                if project_budget is not None and prop.get("proposed_price") is not None:
                    diff = float(prop["proposed_price"]) - float(project_budget)
                    if diff <= 0:
                        st.success(f"${abs(diff):,.0f} below your ${float(project_budget):,.0f} budget")
                    else:
                        st.warning(f"${diff:,.0f} above your ${float(project_budget):,.0f} budget")
                elif project_budget is None:
                    st.caption("No budget recorded for this project - comparison unavailable.")
                st.write(f"**Includes:** {prop['included_scope']}")
                st.write(f"**Excludes:** {prop['exclusions']}")
                if prop.get("proposal_notes"):
                    st.write(f"**Notes:** {prop['proposal_notes']}")
                st.caption("Fictional demonstration quotation" if prop.get("company_is_demo") else "Proposal data as submitted")

        project = next((p for p in projects if p["id"] == pid), None)
        if project and project["status"] in {"open_for_proposals", "proposals_received", "proposals_shared", "company_assigned"}:
            st.markdown("---")
            st.subheader("Which company do you prefer?")
            st.caption("This records your selection — you will sign a direct agreement with the company. It is not a binding contract with us.")
            companies = {p["company_name"]: p["company_id"] for p in proposals}
            choice = st.selectbox("Select company", list(companies.keys()))
            note = st.text_input("Optional note for the company")
            if st.button("Select this company", type="primary"):
                res = customer_set_preference(pid, actor, companies[choice], note)
                if "error" in res:
                    st.error(res["error"])
                else:
                    st.success(res["message"])
                    st.rerun()

    _ai_comparison(actor, pid, project)

    prefs = get_preferences(pid, actor)
    if prefs:
        st.markdown("**Your recorded preferences**")
        for pr in prefs:
            st.write(f"- {pr['company_name']} — {pr['created_at'][:10]} {pr['note'] or ''}")

    if project:
        if project["status"] == "customer_selected":
            st.info("You selected a company — they will contact you directly to arrange the next steps.")
        elif project["status"] == "introduced":
            st.success("Introduction recorded — you can now contract directly with the company.")
        elif project["status"] == "closed":
            st.caption("This consultancy is completed. Your agreement is directly with the construction company.")


def _render_report(report_text: str) -> None:
    """Render the AI report's Markdown sections with clear hierarchy.

    Every section produced by the comparison engine is preserved - the
    report is split on its headings for readability, never shortened.
    """
    parts = re.split(r"(?m)^(#{1,3}\s+.+)$", report_text)
    if len(parts) <= 1:
        st.markdown(report_text)
        return
    for i in range(1, len(parts), 2):
        heading = parts[i].lstrip("#").strip()
        body = parts[i + 1].strip() if i + 1 < len(parts) else ""
        st.markdown(f"#### {heading}")
        st.markdown(body)


def _notifications(actor):
    st.title("Notifications")
    st.caption("Updates about your projects - proposals received and your selections.")
    unread = unread_notification_count(actor)
    if unread:
        st.markdown(f"**{unread} unread**")
    notes = list_notifications(actor)
    if not notes:
        theme.empty_state("🔔", "No notifications yet",
                          "You'll be notified when companies submit proposals or when your selection is confirmed.")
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
                if cols[1].button("Mark read", key=f"nr_{n['id']}"):
                    mark_notification_read(n["id"], actor)
                    st.rerun()


def _ai_comparison(actor, project_id: int, project) -> None:
    """AI Proposal Comparison section - customer-triggered, owner-only.

    Uses the existing comparison engine (comparison.py). Reports are
    immutable snapshots; history is listed newest-first and each report
    shows which proposals it included.
    """
    st.markdown("---")
    st.subheader("🤖 AI Proposal Comparison")
    st.caption(
        "BuildConsult AI compares every submitted proposal against your original "
        "brief - objectively, with no winner picked. The final decision is yours."
    )
    try:
        proposals = list_visible_proposals(actor, project_id)
    except PermissionError_:
        proposals = []
    if not proposals:
        theme.empty_state(
            "🤖", "Comparison not available yet",
            "AI comparison becomes available after construction companies submit proposals.",
        )
        return
    st.write(f"**{len(proposals)} proposal(s)** received for this project — "
             "all are compared, and you can still review each one above.")

    try:
        history = comparison.list_comparisons(project_id, actor)
    except PermissionError_:
        history = []

    busy_key = f"cmp_busy_{project_id}"
    if st.button(
        "Generate AI Comparison",
        key=f"gen_cmp_{project_id}",
        type="primary",
        disabled=st.session_state.get(busy_key, False),
        help="Analyses all current proposals. Previous reports are kept unchanged.",
    ):
        st.session_state[busy_key] = True
        try:
            with st.spinner("Analysing proposals with AI — this can take up to a minute..."):
                res = comparison.generate_comparison(project_id, actor)
        finally:
            st.session_state[busy_key] = False
        if "error" in res:
            st.error(res["error"])
        else:
            st.success(res["message"])
        st.rerun()

    if not history:
        st.caption("No AI comparison has been generated for this project yet.")
        return

    st.markdown("**Comparison history**")
    labels = {
        f"#{c['id']} — {str(c['created_at'])[:16].replace('T', ' ')} "
        f"({len(c.get('proposal_ids') or [])} proposals)": c["id"]
        for c in history
    }
    choice = st.selectbox(
        "Open a comparison report", list(labels.keys()),
        key=f"cmp_hist_{project_id}",
    )
    try:
        comp = comparison.get_comparison(labels[choice], actor)
    except PermissionError_ as e:
        st.error(str(e))
        return
    # Which proposals this report snapshot includes
    snap = comp.get("proposals_snapshot") or {}
    names = [p.get("company_name", f"proposal {p.get('proposal_id')}")
             for p in (snap.get("proposals") or [])]
    if names:
        st.caption("This report includes proposals from: " + ", ".join(names))
    st.caption(f"Generated {str(comp.get('created_at'))[:16].replace('T', ' ')} "
               f"• model: {comp.get('model')} • report #{comp['id']} (immutable)")
    with st.container(border=True):
        _render_report(comp.get("report_text") or "")
