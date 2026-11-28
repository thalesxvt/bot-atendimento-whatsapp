"""Memória do bot: conversas, mensagens já processadas e clientes pausados (SQLite)."""
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass
class Message:
    role: Literal["user", "assistant"]
    text: str


class History:
    def __init__(self, db_path: str):
        # check_same_thread=False: o FastAPI pode chamar de outra thread.
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT NOT NULL,
                role TEXT NOT NULL,
                text TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_phone ON messages(phone, id);
            CREATE TABLE IF NOT EXISTS seen_ids (msg_id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS pauses (phone TEXT PRIMARY KEY, until TEXT NOT NULL);
            -- A IA só enxerga mensagens com id > after_id (ver reset_context).
            CREATE TABLE IF NOT EXISTS context_start (phone TEXT PRIMARY KEY, after_id INTEGER NOT NULL);
            """
        )
        self.conn.commit()

    def add(self, phone: str, role: str, text: str) -> None:
        self.conn.execute(
            "INSERT INTO messages (phone, role, text) VALUES (?, ?, ?)", (phone, role, text)
        )
        self.conn.commit()

    def recent(self, phone: str, limit: int) -> list[Message]:
        # Pega as N mais novas (DESC) e depois inverte, pra ficar da mais antiga pra mais nova.
        rows = self.conn.execute(
            """SELECT role, text FROM messages
               WHERE phone = ?
                 AND id > COALESCE((SELECT after_id FROM context_start WHERE phone = ?), 0)
               ORDER BY id DESC LIMIT ?""",
            (phone, phone, limit),
        ).fetchall()
        return [Message(role=r, text=t) for r, t in reversed(rows)]

    def seen(self, msg_id: str) -> bool:
        """Marca a mensagem como vista. Retorna True se ela JÁ tinha sido vista antes."""
        cur = self.conn.execute("INSERT OR IGNORE INTO seen_ids (msg_id) VALUES (?)", (msg_id,))
        self.conn.commit()
        return cur.rowcount == 0

    def pause(self, phone: str, until: datetime) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO pauses (phone, until) VALUES (?, ?)", (phone, until.isoformat())
        )
        self.conn.commit()

    def is_paused(self, phone: str, now: datetime) -> bool:
        row = self.conn.execute("SELECT until FROM pauses WHERE phone = ?", (phone,)).fetchone()
        return row is not None and datetime.fromisoformat(row[0]) > now

    def reset_context(self, phone: str) -> None:
        """Faz a IA "esquecer" a conversa até aqui, sem apagar nada do banco.
        Usado quando um humano assume: o que ele conversou não está no histórico,
        e o rastro de "vou chamar alguém" fazia a IA chamar o dono de novo."""
        self.conn.execute(
            """INSERT OR REPLACE INTO context_start (phone, after_id)
               VALUES (?, COALESCE((SELECT MAX(id) FROM messages WHERE phone = ?), 0))""",
            (phone, phone),
        )
        self.conn.commit()

    def resume(self, phone: str) -> None:
        self.conn.execute("DELETE FROM pauses WHERE phone = ?", (phone,))
        self.conn.commit()
