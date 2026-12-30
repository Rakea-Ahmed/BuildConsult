"""AI Construction Consultancy Platform - two role-based portals.

One Streamlit app, one SQLite database, two marketplace portals:
- Customer website      (portal_customer.py)
- Company portal        (portal_company.py)

The consultant portal is retired (Phase 2g): consultant accounts and all
historical consultant data are preserved, but consultants can no longer
log in or reach any active portal. Admin is an internal permission
(users.is_admin), not a role.

Authentication is DEMO-ONLY (seeded accounts + PINs) and every data-access
decision is enforced in Python (auth.py / workflow.py), not just the UI.
"""

import streamlit as st

import admin_panel
import database
import portal_company
import portal_customer
import theme
from auth import (
    AuthError,
    authenticate,
    get_user,
    register_company,
    register_customer,
)

database.init_db_safe()

theme.inject_theme()

st.set_page_config(page_title="BuildConsult — AI Construction Consultancy", page_icon="🏗️", layout="wide")

PORTALS = {
    "customer": (portal_customer, "Customer Portal"),
    "company": (portal_company, "Company Portal"),
}


def _refresh_session_user() -> bool:
    """Refresh session fields from the authoritative users row."""
    user = st.session_state.get("user")
    if not user or user.get("id") is None:
        return False
    fresh = get_user(user["id"])
    if fresh is None:
        return False
    st.session_state["user"] = _session_user(fresh)
    return True

DEMO_ACCOUNTS = {
    "customer": ("customer_demo", "demo123"),
    "company": ("company_demo", "demo123"),
}


PORTAL_CARDS = {
    "customer": ("🏠", "Customer", "Plan your home, chat with the AI consultant, compare proposals"),
    "company": ("🏗️", "Company", "Browse open projects and submit proposals"),
    "administration": ("⚙️", "Administration", "Review company registrations and manage platform administration"),
}


def _card(icon: str, title: str, body: str) -> str:
    return (f'<div class="bc-card" style="height:100%"><div style="font-size:1.6rem">{icon}</div>'
            f'<h4 style="margin-top:8px">{title}</h4>'
            f'<p style="font-size:.88rem;margin:0">{body}</p></div>')


def _about_page():
    """Dedicated About Us page."""
    if st.button("← Back to home", key="about_back"):
        st.session_state["landing_view"] = "home"
        st.rerun()
    theme.hero(
        eyebrow="About BuildConsult",
        title="A clearer path from idea to home",
        subtitle="BuildConsult is an AI-assisted construction consultancy for Hargeisa. "
                  "We help customers organise their building project, coordinate with "
                  "construction companies, and make confident decisions.",
        art=False,
    )
    blocks = [
        ("🏗️", "The problem we solve",
         "Building a home is one of the biggest decisions a family makes — yet requirements "
         "are often scattered across conversations, budgets are unclear, and comparing "
         "contractors is confusing. BuildConsult brings everything into one organised process."),
        ("🤖", "How AI helps",
         "Our AI consultant talks with you naturally, captures your requirements, and turns "
         "them into a structured project brief. It can estimate costs illustratively and "
         "surface suitable companies — but it never approves projects or contacts builders "
         "on its own."),
        ("🧑‍💼", "How consultants coordinate",
         "Every brief is reviewed by a human consultant who checks details, assesses budget "
         "feasibility, assigns suitable companies, shares proposals, and arranges introductions. "
         "Human judgement stays at the centre of every decision."),
        ("🏢", "How companies participate",
         "Construction companies see only the projects assigned to them, review the brief, "
         "and submit structured quotations. They never see customer details unless the "
         "consultant explicitly shares them."),
        ("✅", "How you decide",
         "You receive shared proposals, compare price, timeline, included and excluded scope, "
         "and choose the company you want to build with. The consultant records the "
         "introduction — the contract is between you and the builder."),
    ]
    for icon, title, body in blocks:
        st.markdown(_card(icon, title, body), unsafe_allow_html=True)
    st.markdown(
        '<div class="bc-hero" style="padding:30px 36px;margin-top:1.5rem">'
        '<h1 style="font-size:1.4rem">See it in action</h1>'
        '<p>Head back home and choose a portal to explore the platform.</p></div>',
        unsafe_allow_html=True,
    )


def _footer():
    year = __import__("datetime").datetime.now().year
    st.markdown(
        f"""
        <div class="bc-footer">
          <div class="bc-footer-brand">
            <div class="bc-footer-logo">BuildConsult</div>
            <p>AI-assisted construction consultancy for Hargeisa — describe your project,
               compare company proposals with AI, and choose your builder.</p>
          </div>
          <div class="bc-footer-col">
            <div class="bc-footer-h">Portals</div>
            <span>Customer</span><span>Company</span>
          </div>
          <div class="bc-footer-col">
            <div class="bc-footer-h">Platform</div>
            <span>How it works</span><span>AI consultant</span><span>Proposals</span>
          </div>
          <div class="bc-footer-col">
            <div class="bc-footer-h">Note</div>
            <span>Demonstration mode</span><span>Fictional demo data</span>
          </div>
        </div>
        <div class="bc-footer-bottom">© {year} BuildConsult — demonstration application</div>
        """,
        unsafe_allow_html=True,
    )


def _login_screen():
    # Sticky navbar links navigate via the `nav` query param.
    nav = st.query_params.get("nav")
    if nav:
        st.query_params.clear()
        if nav == "about":
            st.session_state["landing_view"] = "about"
            st.session_state.pop("login_role", None)
            st.session_state.pop("auth_mode", None)
            st.session_state.pop("admin_login", None)
            st.session_state.pop("account_signin", None)
        else:  # home
            st.session_state["landing_view"] = "home"
            st.session_state.pop("login_role", None)
            st.session_state.pop("auth_mode", None)
            st.session_state.pop("account_signin", None)
        st.rerun()

    view = st.session_state.get("landing_view", "home")
    theme.navbar(active=view)

    role = st.session_state.get("login_role")

    if role is None:
        if view == "about":
            _about_page()
            _footer()
            return
        theme.hero(
            eyebrow="AI-assisted construction consultancy",
            title="Build Your Dream Home With Confidence.",
            subtitle="From your first idea to connecting with the right construction company, "
                      "BuildConsult helps organize your building journey with AI assistance "
                      "and human expertise.",
            meta="Hargeisa, Somaliland • Demonstration mode — fictional demo data only",
            art=False,
            image=True,
        )
        sign_in_col, _ = st.columns([1.6, 3])
        if sign_in_col.button("Already have an account? Sign in", key="existing_account_signin", use_container_width=True):
            st.session_state["account_signin"] = True
            st.session_state["landing_view"] = "home"
            st.rerun()
        if st.session_state.get("account_signin"):
            st.markdown("**Already have an account? Choose your portal to sign in:**")
            c1, c2 = st.columns(2)
            if c1.button("Customer sign-in", key="account_customer_signin", use_container_width=True):
                st.session_state["login_role"] = "customer"
                st.session_state["auth_mode"] = "signin"
                st.session_state.pop("account_signin", None)
                st.rerun()
            if c2.button("Company sign-in", key="account_company_signin", use_container_width=True):
                st.session_state["login_role"] = "company"
                st.session_state["auth_mode"] = "signin"
                st.session_state.pop("account_signin", None)
                st.rerun()
        st.markdown('<div class="bc-section"><h2>Choose Your Portal</h2></div>', unsafe_allow_html=True)
        st.markdown('<div class="bc-portal-grid">', unsafe_allow_html=True)
        cols = st.columns(3)
        for i, (r, (icon, label, desc)) in enumerate(PORTAL_CARDS.items()):
            with cols[i]:
                st.markdown(
                    f'<div class="bc-portal-card" data-role="{r}">'
                    f'<div class="bc-pc-icon">{icon}</div>'
                    f'<div class="bc-pc-title">{label}</div>'
                    f'<div class="bc-pc-desc">{desc}</div></div>',
                    unsafe_allow_html=True,
                )
                if st.button(f"Enter {label} portal", key=f"role_{r}", use_container_width=True):
                    st.session_state["login_role"] = r
                    st.session_state["auth_mode"] = "signin"
                    st.session_state.pop("account_signin", None)
                    st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        _footer()
        return

    if role not in PORTALS and role != "administration":
        st.session_state.pop("login_role", None)
        st.rerun()

    icon, label, _ = PORTAL_CARDS[role]
    mode = st.session_state.get("auth_mode", "signin")
    admin_login = role == "administration"
    auth_role = None if admin_login else role
    if admin_login:
        default_user, default_pin = "", ""
    else:
        default_user, default_pin = DEMO_ACCOUNTS[auth_role]

    # Centered auth card
    _, mid, _ = st.columns([1, 2.2, 1])
    with mid:
        st.markdown(
            '<div style="text-align:center;margin-bottom:14px">'
            '<div style="font-weight:800;font-size:1.5rem;color:#19110D;letter-spacing:-.01em">'
            'Build<span style="color:#AE5A3A">Consult</span></div>'
            '<div style="font-size:.82rem;color:#595350">AI-assisted construction consultancy</div></div>',
            unsafe_allow_html=True,
        )
        if mode == "signup":
            _signup_form(role, icon, label)
        else:
            if admin_login:
                st.markdown("### Administrator sign-in")
            else:
                st.markdown(f"### {icon} Sign in — {label}")
            st.caption("Administration" if admin_login else f"{PORTALS[role][1]}")
            with st.form("login_form"):
                username = st.text_input("Username", value=default_user)
                show = st.checkbox("Show password")
                pin = st.text_input("Password / PIN", value=default_pin,
                                    type="default" if show else "password")
                c1, c2 = st.columns([1, 4])
                submitted = c1.form_submit_button("Sign in", type="primary")
                if c2.form_submit_button("← Choose a different portal"):
                    st.session_state.pop("admin_login", None)
                    st.session_state.pop("login_role", None)
                    st.session_state.pop("auth_mode", None)
                    st.rerun()
            if submitted:
                user = authenticate(username, pin)
                if user is None:
                    st.error("Invalid demo credentials.")
                elif user["role"] not in PORTALS:
                    st.error("This account type is no longer available on BuildConsult.")
                elif not admin_login and user["role"] != auth_role:
                    st.error(f"That account is a '{user['role']}' account — use the {user['role']} portal.")
                elif admin_login and (
                    user["role"] not in PORTALS
                    or not user.get("is_admin")
                    or user.get("approval_status") != "approved"
                ):
                    st.error("This account is not an approved administrator.")
                else:
                    st.session_state["user"] = {
                        "id": user["id"],
                        "username": user["username"],
                        "role": user["role"],
                        "full_name": user.get("full_name"),
                        "customer_id": user.get("customer_id"),
                        "company_id": user.get("company_id"),
                        "is_demo": user.get("is_demo", 1),
                        "approval_status": user.get("approval_status", "approved"),
                        "is_admin": user.get("is_admin", 0),
                    }
                    st.session_state.pop("login_role", None)
                    st.session_state.pop("auth_mode", None)
                    st.session_state.pop("admin_login", None)
                    if admin_login:
                        st.session_state["admin_mode"] = True
                    st.rerun()
            if role == "customer" and not admin_login:
                st.markdown("New to BuildConsult?")
                if st.button("Create a customer account", key="go_signup"):
                    st.session_state["auth_mode"] = "signup"
                    st.rerun()
            elif role == "company" and not admin_login:
                st.markdown("Does your company build homes?")
                if st.button("Register your company", key="go_signup"):
                    st.session_state["auth_mode"] = "signup"
                    st.rerun()
            if not admin_login:
                st.caption("Demo accounts: customer_demo / company_demo — PIN demo123")


def _session_user(user: dict) -> dict:
    return {
        "id": user["id"], "username": user["username"], "role": user["role"],
        "full_name": user.get("full_name"), "customer_id": user.get("customer_id"),
        "company_id": user.get("company_id"), "is_demo": user.get("is_demo", 0),
        "approval_status": user.get("approval_status", "approved"),
        "is_admin": user.get("is_admin", 0),
    }


def _signup_form(role: str, icon: str, label: str) -> None:
    """Role-specific registration form inside the existing auth card."""
    titles = {
        "customer": "Create your account",
        "company": "Register your company",
    }
    captions = {
        "customer": "Customer registration — your projects and conversations are private to you.",
        "company": "Company registration — your account becomes active after approval by an administrator. You will not receive projects until then.",
    }
    st.markdown(f"### {icon} {titles[role]}")
    st.caption(captions[role])
    with st.form("signup_form"):
        if role == "company":
            company_name = st.text_input("Company name *")
            contact_name = st.text_input("Contact person full name *")
            email = st.text_input("Email address *")
            phone = st.text_input("Phone number *")
            location = st.text_input("Business address / location *")
            description = st.text_area("Company description *")
            business_details = st.text_area("Relevant business details / services *")
        else:
            full_name = st.text_input("Full name *")
        username = st.text_input("Username *", help="3-30 characters: letters, numbers, dot, dash or underscore")
        password = st.text_input("Password *", type="password", help="At least 6 characters")
        confirm = st.text_input("Confirm password *", type="password")
        c1, c2 = st.columns([1, 4])
        submitted = c1.form_submit_button("Create account", type="primary")
        if c2.form_submit_button("← Back to sign in"):
            st.session_state["auth_mode"] = "signin"
            st.rerun()
    if not submitted:
        return
    if password != confirm:
        st.error("Passwords do not match.")
        return
    try:
        if role == "company":
            user = register_company(company_name, contact_name, email, phone,
                                    location, description, business_details,
                                    username, password)
        else:
            user = register_customer(full_name, username, password)
    except AuthError as e:
        st.error(str(e))
        return
    if user:
        st.session_state["user"] = _session_user(user)
        st.session_state.pop("login_role", None)
        st.session_state.pop("auth_mode", None)
        if user.get("approval_status") == "pending":
            st.success("Registration received — your account is pending approval.")
        else:
            st.success("Account created — welcome!")
        st.rerun()
    st.error("Registration failed. Please try again.")


def _pending_screen():
    """Shown to signed-in accounts awaiting approval (company/consultant)."""
    _, mid, _ = st.columns([1, 2.2, 1])
    with mid:
        st.markdown(
            '<div class="bc-card" style="text-align:center;padding:36px 28px">'
            '<div style="font-size:2rem">⏳</div>'
            '<h3 style="margin:10px 0 6px">Account pending approval</h3>'
            '<p style="color:#595350;font-size:.92rem;margin:0 0 18px">'
            'Your registration was received. An administrator will review and '
            'approve your account. You will be able to sign in once approved.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("Sign out", use_container_width=True):
            for key in ("user", "cust_chat", "cust_agent", "login_role"):
                st.session_state.pop(key, None)
            st.rerun()


def _shell():
    user = st.session_state["user"]
    module, portal_name = PORTALS[user["role"]]
    admin_mode = bool(st.session_state.get("admin_mode"))
    if admin_mode and not user.get("is_admin"):
        st.session_state.pop("admin_mode", None)
        admin_mode = False
    if admin_mode:
        portal_name = "Administration"

    with st.sidebar:
        st.markdown(
            f'<div style="padding:4px 0 10px"><span style="font-weight:800;font-size:1.05rem;'
            f'color:#fff;letter-spacing:-.01em">BuildConsult</span><br>'
            f'<span style="font-size:.72rem;color:rgba(255,255,255,.55)">{portal_name}</span></div>',
            unsafe_allow_html=True,
        )
        st.caption(f"Signed in as **{user.get('full_name') or user['username']}** ({user['role']})")
        if user.get("is_demo"):
            st.caption("Demo account")
        st.divider()
        pages = list(module.PAGES)
        if user.get("is_admin"):
            pages = pages + ["Admin approvals"]
        default_index = pages.index("Admin approvals") if admin_mode and "Admin approvals" in pages else 0
        page = st.radio("Navigate", pages, index=default_index, label_visibility="collapsed")
        st.divider()
        if st.button("Sign out"):
            for key in ("user", "cust_chat", "cust_agent", "login_role", "admin_mode"):
                st.session_state.pop(key, None)
            st.rerun()

    if page == "Admin approvals":
        admin_panel.render(user)
    else:
        module.render(page, user)


def _blocked_screen():
    """Shown to signed-in accounts whose role has no active portal
    (e.g. legacy consultant sessions). They can only sign out."""
    _, mid, _ = st.columns([1, 2.2, 1])
    with mid:
        st.markdown(
            '<div class="bc-card" style="text-align:center;padding:36px 28px">'
            '<div style="font-size:2rem">🚫</div>'
            '<h3 style="margin:10px 0 6px">Portal no longer available</h3>'
            '<p style="color:#595350;font-size:.92rem;margin:0 0 18px">'
            'This account type is not part of the BuildConsult marketplace. '
            'Please sign out.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("Sign out", use_container_width=True):
            for key in ("user", "cust_chat", "cust_agent", "login_role"):
                st.session_state.pop(key, None)
            st.rerun()


def main():
    if "user" not in st.session_state:
        _login_screen()
    elif not _refresh_session_user():
        st.session_state.pop("user", None)
        st.rerun()
    elif st.session_state["user"].get("role") not in PORTALS:
        _blocked_screen()
    elif st.session_state["user"].get("approval_status") in ("pending", "rejected"):
        _pending_screen()
    else:
        _shell()


main()
