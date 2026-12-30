"""Persistent AI chat conversations for customers.

Conversations are stored in chat_conversations / chat_messages and are
strictly scoped by customer_id - a customer can never read or write
another customer's conversations. Agent working state (DemoAgent intake
state / ClaudeAgent message history) is serialised into
chat_conversations.agent_state as JSON.
"""

import json

from database import get_connection, utc_now


def _title_from(text: str, max_len: int = 48) -> str:
    t = " ".join((text or "").split())
    return (t[:max_len] + "…") if len(t) > max_len else (t or "New conversation")


def create_conversation(customer_id: int) -> dict:
    conn = get_connection()
    try:
        now = utc_now()
        cur = conn.execute(
            """INSERT INTO chat_conversations
               (customer_id, title, project_id, agent_state, created_at, updated_at)
               VALUES (?, ?, NULL, NULL, ?, ?)""",
            (int(customer_id), "New conversation", now, now),
        )
        conn.commit()
        return get_conversation(cur.lastrowid, customer_id)
    finally:
        conn.close()


def list_conversations(customer_id: int) -> list[dict]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT c.id, c.title, c.project_id, c.created_at, c.updated_at,
                      (SELECT COUNT(*) FROM chat_messages m
                       WHERE m.conversation_id = c.id) AS message_count
               FROM chat_conversations c
               WHERE c.customer_id = ?
               ORDER BY c.updated_at DESC""",
            (int(customer_id),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_conversation(conversation_id: int, customer_id: int) -> dict | None:
    """Fetch a conversation ONLY if it belongs to this customer."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM chat_conversations WHERE id = ? AND customer_id = ?",
            (int(conversation_id), int(customer_id)),
        ).fetchone()
        if row is None:
            return None
        conv = dict(row)
        msgs = conn.execute(
            "SELECT role, content FROM chat_messages WHERE conversation_id = ? ORDER BY id",
            (conv["id"],),
        ).fetchall()
        conv["messages"] = [{"role": m["role"], "content": m["content"]} for m in msgs]
        return conv
    finally:
        conn.close()


def append_message(conversation_id: int, customer_id: int, role: str, content: str) -> None:
    """Append a message; bumps updated_at. No-op if conversation isn't owned."""
    conn = get_connection()
    try:
        owned = conn.execute(
            "SELECT id FROM chat_conversations WHERE id = ? AND customer_id = ?",
            (int(conversation_id), int(customer_id)),
        ).fetchone()
        if owned is None:
            return
        now = utc_now()
        conn.execute(
            "INSERT INTO chat_messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (int(conversation_id), role, content, now),
        )
        # First user message becomes the conversation title.
        conn.execute(
            """UPDATE chat_conversations SET updated_at = ?,
                   title = CASE WHEN title = 'New conversation'
                                AND (SELECT COUNT(*) FROM chat_messages
                                     WHERE conversation_id = ? AND role = 'user') = 1
                                THEN ? ELSE title END
               WHERE id = ?""",
            (now, int(conversation_id), _title_from(content), int(conversation_id)),
        )
        conn.commit()
    finally:
        conn.close()


def save_agent_state(conversation_id: int, customer_id: int, state: dict | None,
                     project_id: int | None = None) -> None:
    conn = get_connection()
    try:
        owned = conn.execute(
            "SELECT id FROM chat_conversations WHERE id = ? AND customer_id = ?",
            (int(conversation_id), int(customer_id)),
        ).fetchone()
        if owned is None:
            return
        # Only link a project that actually exists (FK safety).
        pid = None
        if project_id is not None:
            exists = conn.execute(
                "SELECT id FROM project_requests WHERE id = ?", (int(project_id),)
            ).fetchone()
            if exists:
                pid = int(project_id)
        conn.execute(
            """UPDATE chat_conversations
               SET agent_state = ?, project_id = COALESCE(?, project_id), updated_at = ?
               WHERE id = ?""",
            (json.dumps(state) if state is not None else None,
             pid, utc_now(), int(conversation_id)),
        )
        conn.commit()
    finally:
        conn.close()
