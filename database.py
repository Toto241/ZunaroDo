"""
Datenschicht - SQLite, optional verschluesselt mit SQLCipher.

Diese Schicht kennt nur Speicherung. Sie weiss nichts vom KI-Assistenten.
Der Zugriff laeuft ueber das Repository, das Domaenenobjekte zurueckgibt.

Verschluesselung (Datenschutz-Leitprinzip):
  - Wird ALLTAGSHELFER_DB_KEY gesetzt UND ist 'sqlcipher3' installiert,
    nutzt Database SQLCipher. Daraus folgt: ohne den Schluessel ist die
    Datei nicht mehr lesbar.
  - Ist der Key gesetzt, sqlcipher3 aber NICHT installiert, weigert sich
    Database zu starten - es waere unsicher, transparent unverschluesselt
    weiterzulaufen.
  - Ohne Key bleibt der bisherige Klartext-Modus aktiv.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from models import (AssistantLogEntry, AuditLogEntry, CalendarEvent,
                    Contract, DayEntry, Expense, FamilyMember,
                    HouseholdOrder, HouseholdTask, Note, PriceMemory,
                    Proposal, ShoppingItem, SocialContact, TaskTemplate)


def _now_utc_iso() -> str:
    """
    Aktueller Zeitpunkt als UTC-ISO-String. Wird fuer alle internen
    Zeitstempel-Felder verwendet (created_at, updated_at, changed_at).

    Hintergrund: Sync-Events nutzen bereits UTC; bei den DB-internen
    Stempeln war es bisher gemischt (lokale Zeit). Mit dieser Funktion
    sind alle Zeitstempel zonenunabhaengig und ueber Geraete hinweg
    sortierbar.
    """
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _existing_owner_id(conn, owner_id):
    """Liefert owner_id nur, wenn das Mitglied wirklich existiert - sonst
    None. Verhindert, dass ein verwaister owner_id (z.B. aus einem
    Sync-Replay von einem Geraet mit anderem Mitglieder-Stand) den ganzen
    INSERT/UPDATE per FOREIGN-KEY-IntegrityError abbrechen laesst."""
    if not owner_id:
        return None
    row = conn.execute(
        "SELECT 1 FROM family_members WHERE id=?", (owner_id,)).fetchone()
    return owner_id if row else None

SCHEMA = """
CREATE TABLE IF NOT EXISTS contracts (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT NOT NULL,
    category             TEXT NOT NULL,
    provider             TEXT DEFAULT '',
    customer_number      TEXT DEFAULT '',
    start_date           TEXT,
    minimum_term_months  INTEGER DEFAULT 12,
    notice_period_months INTEGER DEFAULT 3,
    auto_renew_months    INTEGER DEFAULT 12,
    monthly_cost         REAL DEFAULT 0.0,
    currency             TEXT DEFAULT 'EUR',
    notes                TEXT DEFAULT '',
    status               TEXT DEFAULT 'active',
    owner_id             INTEGER,
    created_at           TEXT,
    updated_at           TEXT,
    FOREIGN KEY (owner_id) REFERENCES family_members(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS price_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    contract_id INTEGER NOT NULL,
    old_cost    REAL,
    new_cost    REAL,
    changed_at  TEXT,
    FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    amount      REAL NOT NULL,
    category    TEXT DEFAULT 'sonstiges',
    spent_on    TEXT,
    owner_id    INTEGER,
    created_at  TEXT,
    FOREIGN KEY (owner_id) REFERENCES family_members(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS family_members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    role       TEXT DEFAULT 'erwachsen',
    birthday   TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS household_tasks (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    interval_days INTEGER DEFAULT 7,
    next_due      TEXT,
    current_index INTEGER DEFAULT 0,
    created_at    TEXT
);

CREATE TABLE IF NOT EXISTS task_rotation (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id   INTEGER NOT NULL,
    member_id INTEGER NOT NULL,
    position  INTEGER NOT NULL,
    FOREIGN KEY (task_id)   REFERENCES household_tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (member_id) REFERENCES family_members(id)  ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS household_orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    assignee_id INTEGER,
    due_date    TEXT,
    description TEXT DEFAULT '',
    status      TEXT DEFAULT 'offen',
    priority    TEXT DEFAULT 'normal',
    category    TEXT DEFAULT '',
    created_at  TEXT,
    FOREIGN KEY (assignee_id) REFERENCES family_members(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS shopping_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    quantity    TEXT DEFAULT '',
    added_by_id INTEGER,
    bought      INTEGER DEFAULT 0,
    created_at  TEXT,
    FOREIGN KEY (added_by_id) REFERENCES family_members(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS proposals (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    source            TEXT,
    summary           TEXT,
    target_capability TEXT,
    payload           TEXT,
    status            TEXT DEFAULT 'offen',
    created_at        TEXT
);

CREATE TABLE IF NOT EXISTS calendar_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL,
    due_date        TEXT NOT NULL,
    category        TEXT DEFAULT 'termin',
    description     TEXT DEFAULT '',
    recurrence_days INTEGER,
    person_id       INTEGER,
    created_at      TEXT,
    FOREIGN KEY (person_id) REFERENCES family_members(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS social_contacts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    relation       TEXT DEFAULT '',
    cadence_days   INTEGER DEFAULT 30,
    last_contacted TEXT,
    notes          TEXT DEFAULT '',
    created_at     TEXT
);

CREATE TABLE IF NOT EXISTS price_memory (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product    TEXT NOT NULL UNIQUE,
    last_price REAL,
    last_seen  TEXT,
    category   TEXT DEFAULT 'sonstiges',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS assistant_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    role       TEXT,
    content    TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    content     TEXT DEFAULT '',
    entity_type TEXT,
    entity_id   INTEGER,
    created_at  TEXT,
    updated_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_notes_entity
    ON notes(entity_type, entity_id);

CREATE TABLE IF NOT EXISTS module_states (
    module_id  TEXT PRIMARY KEY,
    enabled    INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS day_entries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT NOT NULL UNIQUE,
    level      INTEGER NOT NULL,
    note       TEXT DEFAULT '',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT PRIMARY KEY,
    value      TEXT,
    updated_at TEXT
);
"""


def _columns(conn, table: str) -> set[str]:
    """Liest die existierenden Spaltennamen einer Tabelle."""
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _ensure_column(conn, table: str,
                   column: str, ddl_type: str) -> None:
    """Migration: fuegt eine Spalte hinzu, falls sie noch nicht existiert.

    'conn' ist entweder sqlite3.Connection oder _SafeConnection - beide
    bieten 'execute' und werden hier akzeptiert.
    """
    if column not in _columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}")


# =====================================================================
#  Schema-Versionierung
# =====================================================================
# 'CURRENT_SCHEMA_VERSION' ist die Version, die der Code erwartet. Wird
# bei jedem Open verglichen mit PRAGMA user_version - bei Bedarf
# laufen die Migrations-Steps nacheinander.
CURRENT_SCHEMA_VERSION = 3

# Migrations werden als (von, nach, SQL-Skript)-Tupel registriert.
# Schritt 1 -> 2: Soft-Delete-Spalten + Audit-Log + Task-Templates +
#                  Note-Attachments
_MIGRATION_2 = """
ALTER TABLE contracts ADD COLUMN deleted_at TEXT;
ALTER TABLE expenses ADD COLUMN deleted_at TEXT;
ALTER TABLE calendar_events ADD COLUMN deleted_at TEXT;
ALTER TABLE social_contacts ADD COLUMN deleted_at TEXT;
ALTER TABLE family_members ADD COLUMN deleted_at TEXT;
ALTER TABLE household_orders ADD COLUMN deleted_at TEXT;
ALTER TABLE notes ADD COLUMN deleted_at TEXT;

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    action      TEXT NOT NULL,
    entity_type TEXT,
    entity_id   INTEGER,
    details     TEXT,
    actor       TEXT,
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS task_templates (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    interval_days INTEGER NOT NULL DEFAULT 7,
    description   TEXT DEFAULT '',
    created_at    TEXT
);

CREATE TABLE IF NOT EXISTS note_attachments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id     INTEGER NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id   INTEGER NOT NULL,
    created_at  TEXT,
    FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_note_attachments_entity
    ON note_attachments(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_note_attachments_note
    ON note_attachments(note_id);
"""


def _migrate_schema(conn) -> tuple[int, int]:
    """
    Wendet alle ausstehenden Migrationen an. Liefert (alte_version,
    neue_version) zurueck. Idempotent: wiederholter Aufruf ist ein
    No-Op.
    """
    row = conn.execute("PRAGMA user_version").fetchone()
    current = row[0] if row else 0
    target = CURRENT_SCHEMA_VERSION
    if current >= target:
        return current, current

    if current < 2:
        # Vor Version 2: alle additiven Spalten via _ensure_column,
        # damit alte DBs nicht crashen (ALTER TABLE wuerde sonst werfen
        # weil Spalten teilweise schon existieren).
        for table, column in [
            ("contracts", "deleted_at"),
            ("expenses", "deleted_at"),
            ("calendar_events", "deleted_at"),
            ("social_contacts", "deleted_at"),
            ("family_members", "deleted_at"),
            ("household_orders", "deleted_at"),
            ("notes", "deleted_at"),
        ]:
            _ensure_column(conn, table, column, "TEXT")
        # Neue Tabellen via executescript (idempotent durch IF NOT EXISTS)
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            action      TEXT NOT NULL,
            entity_type TEXT,
            entity_id   INTEGER,
            details     TEXT,
            actor       TEXT,
            created_at  TEXT
        );
        CREATE TABLE IF NOT EXISTS task_templates (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            title         TEXT NOT NULL,
            interval_days INTEGER NOT NULL DEFAULT 7,
            description   TEXT DEFAULT '',
            created_at    TEXT
        );
        CREATE TABLE IF NOT EXISTS note_attachments (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            note_id     INTEGER NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id   INTEGER NOT NULL,
            created_at  TEXT,
            FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_note_attachments_entity
            ON note_attachments(entity_type, entity_id);
        CREATE INDEX IF NOT EXISTS idx_note_attachments_note
            ON note_attachments(note_id);
        """)
    if current < 3:
        # Schritt 2 -> 3: Prioritaet + Kategorie fuer einmalige Auftraege
        # (R3). Additiv via _ensure_column, damit Bestands-DBs nicht crashen.
        _ensure_column(conn, "household_orders", "priority",
                       "TEXT DEFAULT 'normal'")
        _ensure_column(conn, "household_orders", "category",
                       "TEXT DEFAULT ''")
    conn.execute(f"PRAGMA user_version = {target}")
    conn.commit()
    return current, target


class _SafeConnection:
    """
    Thread-sicherer Wrapper um sqlite3.Connection.

    Hintergrund: Die App ruft 'execute' aus mehreren Threads heraus
    (APScheduler, PeriodicSyncWorker, GUI-Chat-Worker, IMAP-Worker).
    sqlite3.Connection ist ohne 'check_same_thread=False' nicht
    thread-safe; selbst mit dem Flag braucht es eine Sperre, sonst
    koennen sich Cursor und Lastrowid mischen.

    Der Wrapper haelt einen RLock und reicht alle Aufrufe weiter.
    Multi-Statement-Transaktionen koennen ueber 'with db.lock' explizit
    geklammert werden.
    """

    def __init__(self, conn: sqlite3.Connection, lock: threading.RLock):
        self._conn = conn
        self._lock = lock

    def execute(self, *args, **kwargs):
        with self._lock:
            return self._conn.execute(*args, **kwargs)

    def executescript(self, *args, **kwargs):
        with self._lock:
            return self._conn.executescript(*args, **kwargs)

    def executemany(self, *args, **kwargs):
        with self._lock:
            return self._conn.executemany(*args, **kwargs)

    def commit(self):
        with self._lock:
            return self._conn.commit()

    def close(self):
        with self._lock:
            return self._conn.close()

    @property
    def row_factory(self):
        return self._conn.row_factory

    @row_factory.setter
    def row_factory(self, value):
        self._conn.row_factory = value

    def __getattr__(self, name):
        # Alles uebrige unveraendert durchreichen.
        return getattr(self._conn, name)


def _open_connection(path: str,
                     encryption_key: Optional[str]) -> tuple[sqlite3.Connection, str]:
    """
    Oeffnet die DB-Verbindung. Wenn ein Schluessel uebergeben wurde, wird
    SQLCipher verwendet - sonst Klartext-SQLite.

    'check_same_thread=False' ist hier zwingend - DB-Operationen kommen
    aus mehreren Threads (siehe _SafeConnection).

    Schluessel-Einspeisung: PRAGMA key akzeptiert keine ?-Parameter-
    Bindung. Wir reichen den Schluessel daher als Hex-Form
    'x'<hex-bytes>'' ein - so spielen NUL-Bytes, Backslashes, einfache
    Anfuehrungszeichen oder exotische Unicode-Sequenzen im Passwort
    keine Rolle mehr. SQLCipher behandelt einen Hex-Wert mit
    delimiter-Klammerung als Roh-Schluessel; die Passphrase-Ableitung
    via PBKDF2 entfaellt damit. Das ist der Preis fuer die Robustheit -
    der effektive Schluesselraum bleibt unveraendert.
    """
    if not encryption_key:
        return sqlite3.connect(path, check_same_thread=False), "plain"
    # Sanity: NUL-Bytes sind in Passwoertern selten und in SQLite nicht
    # erlaubt - klar verweigern statt unerklaerlich crashen.
    if "\x00" in encryption_key:
        raise ValueError("ALLTAGSHELFER_DB_KEY darf kein NUL-Byte enthalten")
    if len(encryption_key) < 8:
        raise ValueError(
            "ALLTAGSHELFER_DB_KEY ist zu kurz (mindestens 8 Zeichen)")
    try:
        import sqlcipher3 as cipher                       # type: ignore[import-not-found]
    except Exception as exc:
        raise RuntimeError(
            "ALLTAGSHELFER_DB_KEY ist gesetzt, aber 'sqlcipher3' ist nicht "
            "installiert. Entweder Paket installieren (pip install "
            "sqlcipher3-binary) oder den Key entfernen, um unverschluesselt "
            "weiterzuarbeiten."
        ) from exc
    conn = cipher.connect(                                  # type: ignore[attr-defined]
        path, check_same_thread=False)
    # Hex-Form: x'48656c6c6f'  -> [0x48, 0x65, ...]
    hex_key = encryption_key.encode("utf-8").hex()
    conn.execute(f"PRAGMA key = \"x'{hex_key}'\"")
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except Exception as exc:
        conn.close()
        raise RuntimeError(
            "DB konnte nicht entschluesselt werden - falscher "
            "ALLTAGSHELFER_DB_KEY oder DB ist nicht SQLCipher.") from exc
    return conn, "sqlcipher"


class Database:
    """Duenne Wrapper-Klasse um die SQLite-Verbindung."""

    def __init__(self, path: str = "alltagshelfer.db",
                 encryption_key: Optional[str] = None):
        self.path = path
        self.lock = threading.RLock()
        key = encryption_key or os.environ.get("ALLTAGSHELFER_DB_KEY")
        raw_conn, mode = _open_connection(path, key)
        raw_conn.row_factory = sqlite3.Row
        self.conn = _SafeConnection(raw_conn, self.lock)
        self.encryption_mode = mode
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Schema-Migrationen: zuerst additiv-historisch, dann
        versionierte Migrations-Schritte ueber user_version."""
        # Historische Spalten-Ergaenzungen (vor Version 1)
        _ensure_column(self.conn, "contracts", "owner_id", "INTEGER")
        _ensure_column(self.conn, "expenses", "owner_id", "INTEGER")
        _ensure_column(self.conn, "family_members", "birthday", "TEXT")
        # Versionierte Migration
        before, after = _migrate_schema(self.conn)
        self.schema_version = after
        self._migration_jump = (before, after)

    def wipe_all_data(self, include_settings: bool = True) -> dict[str, int]:
        """
        Loescht *alle* Nutzerdaten aus der DB (DSGVO Art. 17 / Play Store
        Data-Deletion). Das Schema bleibt erhalten, die DB ist danach
        wie frisch angelegt.

        - leert dynamisch alle Tabellen aus sqlite_master (so wird keine
          neue Tabelle vergessen),
        - `include_settings=False` laesst 'app_settings' unangetastet
          (z.B. um die Spracheinstellung zu behalten),
        - laeuft mit abgeschalteten Foreign-Keys, damit die Loeschreihen-
          folge egal ist, und ruft am Ende VACUUM, um die Daten auch
          physisch aus den DB-Seiten zu entfernen.

        Liefert ein Dict {tabelle: geloeschte_zeilen}.
        """
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'").fetchall()
        tables = [r["name"] for r in rows]
        if not include_settings and "app_settings" in tables:
            tables.remove("app_settings")

        report: dict[str, int] = {}
        # 'PRAGMA foreign_keys' ist verbindungsweit (eine geteilte Connection
        # ueber alle Threads). Waehrend des Wipes FKs auszuschalten, darf sich
        # nicht mit Schreibzugriffen anderer Threads ueberschneiden - sonst
        # koennten diese FK-verletzende Zeilen einschleusen. Deshalb haelt der
        # gesamte Wipe (inkl. VACUUM) die Sperre.
        with self.lock:
            # PRAGMA foreign_keys laesst sich nur ausserhalb einer Transaktion
            # umschalten -> vorher sicher committen.
            self.conn.commit()
            self.conn.execute("PRAGMA foreign_keys = OFF")
            try:
                for table in tables:
                    # Tabellennamen stammen aus sqlite_master (vertrauenswuerdig),
                    # zusaetzlich defensiv auf Bezeichner-Form pruefen.
                    if not table.replace("_", "").isalnum():
                        continue
                    # SQLite cannot bind identifiers. The value comes from
                    # sqlite_master and passed the identifier check above.
                    count_query = (
                        f"SELECT COUNT(*) AS n FROM \"{table}\""  # nosec B608
                    )
                    delete_query = f"DELETE FROM \"{table}\""  # nosec B608
                    before = self.conn.execute(count_query).fetchone()["n"]
                    self.conn.execute(delete_query)
                    report[table] = before
                self.conn.commit()
            finally:
                self.conn.execute("PRAGMA foreign_keys = ON")
            # VACUUM ausserhalb jeder Transaktion - reclaimt + ueberschreibt Seiten.
            self.conn.execute("VACUUM")
        return report

    def close(self) -> None:
        self.conn.close()


# =====================================================================
#  Vertraege (Modul A)
# =====================================================================
class ContractRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, c: Contract) -> Contract:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            """INSERT INTO contracts
               (name, category, provider, customer_number, start_date,
                minimum_term_months, notice_period_months, auto_renew_months,
                monthly_cost, currency, notes, status, owner_id,
                created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (c.name, c.category, c.provider, c.customer_number,
             c.start_date.isoformat() if c.start_date else None,
             c.minimum_term_months, c.notice_period_months,
             c.auto_renew_months, c.monthly_cost, c.currency,
             c.notes, c.status,
             _existing_owner_id(self.db.conn, c.owner_id), now, now),
        )
        self.db.conn.commit()
        c.id = cur.lastrowid
        return c

    def update_cost(self, contract_id: int, new_cost: float) -> None:
        old = self.get(contract_id)
        if old is None:
            raise ValueError(f"Vertrag {contract_id} existiert nicht")
        now = _now_utc_iso()
        # Preis-Historie + Kostenaktualisierung gehoeren zusammen: unter
        # db.lock geklammert, damit kein Fremd-Thread mit eigenem commit()
        # den History-Eintrag ohne die Kostenaktualisierung (oder umgekehrt)
        # persistiert.
        with self.db.lock:
            self.db.conn.execute(
                "INSERT INTO price_history (contract_id, old_cost, new_cost, changed_at)"
                " VALUES (?,?,?,?)",
                (contract_id, old.monthly_cost, new_cost, now),
            )
            self.db.conn.execute(
                "UPDATE contracts SET monthly_cost=?, updated_at=? WHERE id=?",
                (new_cost, now, contract_id),
            )
            self.db.conn.commit()

    def set_status(self, contract_id: int, status: str) -> None:
        self.db.conn.execute(
            "UPDATE contracts SET status=?, updated_at=? WHERE id=?",
            (status, _now_utc_iso(), contract_id),
        )
        self.db.conn.commit()

    def set_owner(self, contract_id: int, owner_id: Optional[int]) -> None:
        self.db.conn.execute(
            "UPDATE contracts SET owner_id=?, updated_at=? WHERE id=?",
            (_existing_owner_id(self.db.conn, owner_id),
             _now_utc_iso(), contract_id))
        self.db.conn.commit()

    def get(self, contract_id: int) -> Optional[Contract]:
        row = self.db.conn.execute(
            "SELECT c.*, m.name AS owner_name FROM contracts c"
            " LEFT JOIN family_members m ON m.id = c.owner_id AND m.deleted_at IS NULL"
            " WHERE c.id=?", (contract_id,)
        ).fetchone()
        return self._row_to_contract(row) if row else None

    def list_all(self, only_active: bool = True,
                  include_deleted: bool = False) -> list[Contract]:
        sql = ("SELECT c.*, m.name AS owner_name FROM contracts c"
               " LEFT JOIN family_members m ON m.id = c.owner_id AND m.deleted_at IS NULL")
        clauses = []
        if only_active:
            clauses.append("c.status='active'")
        if not include_deleted:
            clauses.append("c.deleted_at IS NULL")
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY c.name"
        return [self._row_to_contract(r) for r in self.db.conn.execute(sql)]

    def delete(self, contract_id: int) -> bool:
        """Loescht einen Vertrag samt Preis-Historie. True = vorhanden gewesen."""
        cur = self.db.conn.execute(
            "DELETE FROM contracts WHERE id=?", (contract_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def soft_delete(self, contract_id: int) -> bool:
        """Markiert Vertrag als geloescht (Papierkorb). Endgueltig erst
        ueber 'delete'."""
        cur = self.db.conn.execute(
            "UPDATE contracts SET deleted_at=?, updated_at=?"
            " WHERE id=? AND deleted_at IS NULL",
            (_now_utc_iso(), _now_utc_iso(), contract_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def restore(self, contract_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE contracts SET deleted_at=NULL, updated_at=?"
            " WHERE id=? AND deleted_at IS NOT NULL",
            (_now_utc_iso(), contract_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def list_deleted(self) -> list[Contract]:
        """Listet die im Papierkorb liegenden Vertraege."""
        rows = self.db.conn.execute(
            "SELECT c.*, m.name AS owner_name FROM contracts c"
            " LEFT JOIN family_members m ON m.id = c.owner_id AND m.deleted_at IS NULL"
            " WHERE c.deleted_at IS NOT NULL ORDER BY c.deleted_at DESC")
        return [self._row_to_contract(r) for r in rows]

    def price_changes(self, contract_id: int) -> list[dict]:
        rows = self.db.conn.execute(
            "SELECT old_cost, new_cost, changed_at FROM price_history"
            " WHERE contract_id=? ORDER BY changed_at DESC",
            (contract_id,),
        )
        return [dict(r) for r in rows]

    @staticmethod
    def _row_to_contract(row: sqlite3.Row) -> Contract:
        return Contract(
            id=row["id"],
            name=row["name"],
            category=row["category"],
            provider=row["provider"],
            customer_number=row["customer_number"],
            start_date=date.fromisoformat(row["start_date"]) if row["start_date"] else None,
            minimum_term_months=row["minimum_term_months"],
            notice_period_months=row["notice_period_months"],
            auto_renew_months=row["auto_renew_months"],
            monthly_cost=row["monthly_cost"],
            currency=row["currency"],
            notes=row["notes"],
            status=row["status"],
            owner_id=row["owner_id"],
            owner_name=(row["owner_name"] or "") if "owner_name" in row.keys() else "",
        )


# =====================================================================
#  Finanzen (Modul B)
# =====================================================================
class ExpenseRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, e: Expense) -> Expense:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO expenses (description, amount, category, spent_on,"
            " owner_id, created_at) VALUES (?,?,?,?,?,?)",
            (e.description, e.amount, e.category,
             e.spent_on.isoformat() if e.spent_on else None,
             _existing_owner_id(self.db.conn, e.owner_id), now),
        )
        self.db.conn.commit()
        e.id = cur.lastrowid
        return e

    def list_all(self, include_deleted: bool = False) -> list[Expense]:
        sql = ("SELECT e.*, m.name AS owner_name FROM expenses e"
               " LEFT JOIN family_members m ON m.id = e.owner_id AND m.deleted_at IS NULL")
        if not include_deleted:
            sql += " WHERE e.deleted_at IS NULL"
        sql += " ORDER BY e.spent_on DESC, e.id DESC"
        return [self._row_to_expense(r) for r in self.db.conn.execute(sql)]

    def delete(self, expense_id: int) -> bool:
        cur = self.db.conn.execute(
            "DELETE FROM expenses WHERE id=?", (expense_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def soft_delete(self, expense_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE expenses SET deleted_at=? WHERE id=? "
            "AND deleted_at IS NULL", (_now_utc_iso(), expense_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def restore(self, expense_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE expenses SET deleted_at=NULL WHERE id=? "
            "AND deleted_at IS NOT NULL", (expense_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def list_deleted(self) -> list[Expense]:
        rows = self.db.conn.execute(
            "SELECT e.*, m.name AS owner_name FROM expenses e"
            " LEFT JOIN family_members m ON m.id = e.owner_id AND m.deleted_at IS NULL"
            " WHERE e.deleted_at IS NOT NULL"
            " ORDER BY e.deleted_at DESC")
        return [self._row_to_expense(r) for r in rows]

    def list_in_month(self, year: int, month: int) -> list[Expense]:
        prefix = f"{year:04d}-{month:02d}"
        rows = self.db.conn.execute(
            "SELECT e.*, m.name AS owner_name FROM expenses e"
            " LEFT JOIN family_members m ON m.id = e.owner_id AND m.deleted_at IS NULL"
            " WHERE e.spent_on LIKE ? ORDER BY e.spent_on DESC",
            (prefix + "%",),
        )
        return [self._row_to_expense(r) for r in rows]

    @staticmethod
    def _row_to_expense(row: sqlite3.Row) -> Expense:
        return Expense(
            id=row["id"],
            description=row["description"],
            amount=row["amount"],
            category=row["category"],
            spent_on=date.fromisoformat(row["spent_on"]) if row["spent_on"] else None,
            owner_id=row["owner_id"],
            owner_name=(row["owner_name"] or "") if "owner_name" in row.keys() else "",
        )


class PriceMemoryRepository:
    """Preisgedaechtnis fuer wiederkehrende Einkaeufe (Modul B)."""

    def __init__(self, db: Database):
        self.db = db

    def remember(self, product: str, price: float,
                 category: str = "sonstiges",
                 seen_on: Optional[date] = None) -> PriceMemory:
        seen = (seen_on or date.today()).isoformat()
        now = _now_utc_iso()
        self.db.conn.execute(
            "INSERT INTO price_memory (product, last_price, last_seen, "
            "category, created_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(product) DO UPDATE SET "
            "last_price=excluded.last_price, last_seen=excluded.last_seen, "
            "category=excluded.category",
            (product, price, seen, category, now))
        self.db.conn.commit()
        return PriceMemory(product=product, last_price=price,
                           last_seen=seen_on or date.today(),
                           category=category)

    def list_all(self) -> list[PriceMemory]:
        rows = self.db.conn.execute(
            "SELECT * FROM price_memory ORDER BY product")
        return [PriceMemory(
            id=r["id"], product=r["product"], last_price=r["last_price"],
            last_seen=date.fromisoformat(r["last_seen"]) if r["last_seen"] else None,
            category=r["category"]) for r in rows]


# =====================================================================
#  Familie & Haushalt (Modul D)
# =====================================================================
class FamilyRepository:
    def __init__(self, db: Database):
        self.db = db

    # ---- Mitglieder ----------------------------------------------------
    def add_member(self, m: FamilyMember) -> FamilyMember:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO family_members (name, role, birthday, created_at)"
            " VALUES (?,?,?,?)",
            (m.name, m.role,
             m.birthday.isoformat() if m.birthday else None, now),
        )
        self.db.conn.commit()
        m.id = cur.lastrowid
        return m

    def list_members(self,
                       include_deleted: bool = False) -> list[FamilyMember]:
        sql = "SELECT * FROM family_members"
        if not include_deleted:
            sql += " WHERE deleted_at IS NULL"
        sql += " ORDER BY id"
        return [self._row_to_member(r) for r in self.db.conn.execute(sql)]

    def get_member(self, member_id: int) -> Optional[FamilyMember]:
        r = self.db.conn.execute(
            "SELECT * FROM family_members WHERE id=?", (member_id,)
        ).fetchone()
        return self._row_to_member(r) if r else None

    def delete_member(self, member_id: int) -> bool:
        """
        Endgueltige Loeschung. Referenzen (assignee_id in Auftraegen,
        owner_id in Vertraegen/Ausgaben, person_id in Terminen) werden
        ueber ON DELETE SET NULL automatisch entkoppelt.

        Aufgaben-Rotationen (`task_rotation`) haengen per ON DELETE CASCADE
        am Mitglied: beim Loeschen verschwinden dessen Rotationszeilen. Damit
        der gespeicherte `current_index` der betroffenen Aufgaben nicht auf
        eine falsche Person zeigt (und keine Positions-Luecken entstehen),
        werden diese Aufgaben nach dem Loeschen renormalisiert - der bisher
        aktuelle Verantwortliche bleibt aktuell, sofern er nicht selbst das
        geloeschte Mitglied war.
        """
        # Betroffene Aufgaben + bisher aktuellen Verantwortlichen merken,
        # SOLANGE die Rotationszeilen noch existieren (vor dem CASCADE).
        affected: list[tuple[int, Optional[int]]] = []
        for r in self.db.conn.execute(
                "SELECT DISTINCT task_id FROM task_rotation WHERE member_id=?",
                (member_id,)).fetchall():
            task_id = r["task_id"]
            rotation = [x["member_id"] for x in self.db.conn.execute(
                "SELECT member_id FROM task_rotation WHERE task_id=?"
                " ORDER BY position", (task_id,))]
            trow = self.db.conn.execute(
                "SELECT current_index FROM household_tasks WHERE id=?",
                (task_id,)).fetchone()
            current_member = None
            if rotation and trow is not None:
                current_member = rotation[trow["current_index"] % len(rotation)]
            affected.append((task_id, current_member))

        # Loeschung + Renormalisierung der betroffenen Rotationen sind eine
        # logische Einheit: unter db.lock geklammert, damit kein Fremd-Thread
        # mit eigenem commit() den Zwischenstand (Mitglied weg, current_index
        # noch nicht angepasst) persistiert.
        with self.db.lock:
            cur = self.db.conn.execute(
                "DELETE FROM family_members WHERE id=?", (member_id,))
            deleted = cur.rowcount > 0
            if deleted:
                for task_id, current_member in affected:
                    self._renormalize_rotation(task_id, current_member)
            self.db.conn.commit()
        return deleted

    def _renormalize_rotation(self, task_id: int,
                               keep_current_member: Optional[int] = None) -> None:
        """Positionen luecklos neu vergeben und `current_index` an die
        (ggf. geschrumpfte) Rotation anpassen.

        - `keep_current_member` (falls noch vorhanden) bleibt der aktuelle
          Verantwortliche.
        - War der bisherige Verantwortliche selbst das geloeschte Mitglied,
          uebernimmt der naechste in der neuen Reihenfolge (alter Index
          modulo neuer Laenge).
        """
        members = [r["member_id"] for r in self.db.conn.execute(
            "SELECT member_id FROM task_rotation WHERE task_id=?"
            " ORDER BY position", (task_id,))]
        for new_pos, member_id in enumerate(members):
            self.db.conn.execute(
                "UPDATE task_rotation SET position=?"
                " WHERE task_id=? AND member_id=?",
                (new_pos, task_id, member_id))
        n = len(members)
        if (keep_current_member is not None
                and keep_current_member in members):
            new_index = members.index(keep_current_member)
        elif n:
            trow = self.db.conn.execute(
                "SELECT current_index FROM household_tasks WHERE id=?",
                (task_id,)).fetchone()
            new_index = (trow["current_index"] % n) if trow else 0
        else:
            new_index = 0
        self.db.conn.execute(
            "UPDATE household_tasks SET current_index=? WHERE id=?",
            (new_index, task_id))

    def soft_delete_member(self, member_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE family_members SET deleted_at=? WHERE id=? "
            "AND deleted_at IS NULL", (_now_utc_iso(), member_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def restore_member(self, member_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE family_members SET deleted_at=NULL WHERE id=? "
            "AND deleted_at IS NOT NULL", (member_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def list_deleted_members(self) -> list[FamilyMember]:
        rows = self.db.conn.execute(
            "SELECT * FROM family_members"
            " WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC")
        return [self._row_to_member(r) for r in rows]

    def find_member_by_name(self, name: str) -> Optional[FamilyMember]:
        r = self.db.conn.execute(
            "SELECT * FROM family_members WHERE name=? COLLATE NOCASE", (name,)
        ).fetchone()
        return self._row_to_member(r) if r else None

    @staticmethod
    def _row_to_member(r: sqlite3.Row) -> FamilyMember:
        bday = r["birthday"] if "birthday" in r.keys() else None
        return FamilyMember(
            id=r["id"], name=r["name"], role=r["role"],
            birthday=date.fromisoformat(bday) if bday else None,
        )

    # ---- Wiederkehrende Aufgaben --------------------------------------
    def add_task(self, t: HouseholdTask) -> HouseholdTask:
        now = _now_utc_iso()
        # Aufgabe + Rotationszeilen sind eine logische Einheit. Unter
        # db.lock geklammert, damit kein Fremd-Thread mit eigenem commit()
        # zwischen den INSERTs eine Aufgabe ohne (vollstaendige) Rotation
        # persistiert (RLock -> verschachtelte execute()-Aufrufe sind ok).
        with self.db.lock:
            cur = self.db.conn.execute(
                "INSERT INTO household_tasks (title, interval_days, next_due,"
                " current_index, created_at) VALUES (?,?,?,?,?)",
                (t.title, t.interval_days,
                 t.next_due.isoformat() if t.next_due else None,
                 t.current_index, now),
            )
            task_id = cur.lastrowid
            for position, member_id in enumerate(t.rotation):
                self.db.conn.execute(
                    "INSERT INTO task_rotation (task_id, member_id, position)"
                    " VALUES (?,?,?)",
                    (task_id, member_id, position),
                )
            self.db.conn.commit()
        t.id = task_id
        return t

    def list_tasks(self) -> list[HouseholdTask]:
        tasks: list[HouseholdTask] = []
        for row in self.db.conn.execute(
                "SELECT * FROM household_tasks ORDER BY next_due"):
            rotation = [r["member_id"] for r in self.db.conn.execute(
                "SELECT member_id FROM task_rotation WHERE task_id=?"
                " ORDER BY position", (row["id"],))]
            task = HouseholdTask(
                id=row["id"],
                title=row["title"],
                interval_days=row["interval_days"],
                next_due=(date.fromisoformat(row["next_due"])
                          if row["next_due"] else None),
                rotation=rotation,
                current_index=row["current_index"],
            )
            if rotation:
                member = self.get_member(rotation[task.current_index % len(rotation)])
                task.current_assignee_name = member.name if member else "?"
            tasks.append(task)
        return tasks

    def complete_task(self, task_id: int) -> HouseholdTask:
        """
        Hakt eine Aufgabe ab und plant die naechste Faelligkeit.

        Verpasste Zyklen: wenn die Aufgabe schon mehrere Intervalle
        ueberfaellig ist, rueckt die Rotation entsprechend oft weiter -
        Anna haette in der Zwischenzeit ja auch mehrmals dran sein
        koennen. So wird die Reihenfolge fair fortgesetzt, statt einen
        einzelnen Cycle ueber lange Pausen hinweg zu konservieren.
        """
        row = self.db.conn.execute(
            "SELECT * FROM household_tasks WHERE id=?", (task_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Aufgabe {task_id} existiert nicht")
        rotation = [r["member_id"] for r in self.db.conn.execute(
            "SELECT member_id FROM task_rotation WHERE task_id=? ORDER BY position",
            (task_id,))]
        # interval_days wird an den Eingabepunkten (modules/family,
        # modules/templates) auf >=1 validiert. Ein aus Sync, einer
        # manuellen DB-Bearbeitung oder einer Migration stammender Wert
        # <=0 wuerde die Catch-up-Schleife unten nie verlassen und den
        # aufrufenden Thread einfrieren - defensiv auf >=1 klemmen.
        interval = max(1, int(row["interval_days"] or 1))
        current_due = (date.fromisoformat(row["next_due"])
                       if row["next_due"] else date.today())
        # Mindestens ein Zyklus weiter; wenn die Aufgabe ueberfaellig
        # war, weiter rollen, bis next_due in der Zukunft liegt.
        new_due = current_due + timedelta(days=interval)
        cycles = 1
        today = date.today()
        while new_due <= today:
            new_due = new_due + timedelta(days=interval)
            cycles += 1
        new_index = ((row["current_index"] + cycles) % len(rotation)
                     if rotation else 0)
        self.db.conn.execute(
            "UPDATE household_tasks SET current_index=?, next_due=? WHERE id=?",
            (new_index, new_due.isoformat(), task_id),
        )
        self.db.conn.commit()
        updated = self.get_task(task_id)
        assert updated is not None    # gerade aktualisiert
        return updated

    def get_task(self, task_id: int) -> Optional[HouseholdTask]:
        for task in self.list_tasks():
            if task.id == task_id:
                return task
        return None

    # ---- Einmalige Auftraege ------------------------------------------
    def add_order(self, o: HouseholdOrder) -> HouseholdOrder:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO household_orders (title, assignee_id, due_date,"
            " description, status, priority, category, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (o.title, o.assignee_id,
             o.due_date.isoformat() if o.due_date else None,
             o.description, o.status, o.priority, o.category, now),
        )
        self.db.conn.commit()
        o.id = cur.lastrowid
        return o

    def list_orders(self, only_open: bool = False,
                    category: Optional[str] = None) -> list[HouseholdOrder]:
        sql = "SELECT * FROM household_orders"
        conditions = []
        params: list = []
        if only_open:
            conditions.append("status='offen'")
        if category:
            conditions.append("LOWER(category)=LOWER(?)")
            params.append(category)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        # Sortierung: hoehere Prioritaet zuerst, dann nach Faelligkeit.
        sql += (" ORDER BY CASE priority WHEN 'hoch' THEN 0"
                " WHEN 'mittel' THEN 1 ELSE 2 END, due_date")
        orders = []
        for row in self.db.conn.execute(sql, params):
            order = HouseholdOrder(
                id=row["id"],
                title=row["title"],
                assignee_id=row["assignee_id"],
                due_date=(date.fromisoformat(row["due_date"])
                          if row["due_date"] else None),
                description=row["description"],
                status=row["status"],
                priority=row["priority"] if "priority" in row.keys()
                else "normal",
                category=row["category"] if "category" in row.keys() else "",
            )
            if order.assignee_id:
                member = self.get_member(order.assignee_id)
                order.assignee_name = member.name if member else "?"
            orders.append(order)
        return orders

    def complete_order(self, order_id: int) -> Optional[HouseholdOrder]:
        self.db.conn.execute(
            "UPDATE household_orders SET status='erledigt' WHERE id=?",
            (order_id,))
        self.db.conn.commit()
        for o in self.list_orders():
            if o.id == order_id:
                return o
        return None


class ShoppingRepository:
    """Gemeinsame Einkaufsliste (Modul D)."""

    def __init__(self, db: Database):
        self.db = db

    def add(self, item: ShoppingItem) -> ShoppingItem:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO shopping_items (name, quantity, added_by_id,"
            " bought, created_at) VALUES (?,?,?,?,?)",
            (item.name, item.quantity, item.added_by_id,
             int(bool(item.bought)), now))
        self.db.conn.commit()
        item.id = cur.lastrowid
        return item

    def list(self, include_bought: bool = True) -> list[ShoppingItem]:
        sql = ("SELECT s.*, m.name AS added_by_name FROM shopping_items s"
               " LEFT JOIN family_members m ON m.id = s.added_by_id AND m.deleted_at IS NULL")
        if not include_bought:
            sql += " WHERE s.bought=0"
        sql += " ORDER BY s.bought ASC, s.id ASC"
        result: list[ShoppingItem] = []
        for row in self.db.conn.execute(sql):
            result.append(ShoppingItem(
                id=row["id"], name=row["name"], quantity=row["quantity"],
                added_by_id=row["added_by_id"],
                bought=bool(row["bought"]),
                added_by_name=(row["added_by_name"] or "")
                              if "added_by_name" in row.keys() else "",
            ))
        return result

    def mark_bought(self, item_id: int, bought: bool = True) -> None:
        self.db.conn.execute(
            "UPDATE shopping_items SET bought=? WHERE id=?",
            (int(bought), item_id))
        self.db.conn.commit()

    def remove(self, item_id: int) -> None:
        self.db.conn.execute(
            "DELETE FROM shopping_items WHERE id=?", (item_id,))
        self.db.conn.commit()


# =====================================================================
#  Vorschlaege (Posteingang)
# =====================================================================
class ProposalRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, p: Proposal) -> Proposal:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO proposals (source, summary, target_capability,"
            " payload, status, created_at) VALUES (?,?,?,?,?,?)",
            (p.source, p.summary, p.target_capability,
             json.dumps(p.payload, ensure_ascii=False), p.status, now),
        )
        self.db.conn.commit()
        p.id = cur.lastrowid
        return p

    def list(self, status: Optional[str] = None) -> list[Proposal]:
        sql = "SELECT * FROM proposals"
        params: tuple = ()
        if status:
            sql += " WHERE status=?"
            params = (status,)
        sql += " ORDER BY id DESC"
        return [self._row_to_proposal(r)
                for r in self.db.conn.execute(sql, params)]

    def get(self, proposal_id: int) -> Optional[Proposal]:
        r = self.db.conn.execute(
            "SELECT * FROM proposals WHERE id=?", (proposal_id,)
        ).fetchone()
        return self._row_to_proposal(r) if r else None

    def set_status(self, proposal_id: int, status: str) -> None:
        self.db.conn.execute(
            "UPDATE proposals SET status=? WHERE id=?", (status, proposal_id))
        self.db.conn.commit()

    def delete(self, proposal_id: int) -> bool:
        cur = self.db.conn.execute(
            "DELETE FROM proposals WHERE id=?", (proposal_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def delete_by_status(self, status: str) -> int:
        """Massen-Loeschung aller Vorschlaege mit gegebenem Status (N6)."""
        cur = self.db.conn.execute(
            "DELETE FROM proposals WHERE status=?", (status,))
        self.db.conn.commit()
        return cur.rowcount

    def update_payload(self, proposal_id: int, summary: str,
                        payload: dict) -> Optional[Proposal]:
        """
        Aktualisiert den Vorschlag in der Ablage - aber NUR im Status
        'offen'. Bereits uebernommene/abgelehnte Eintraege bleiben
        unveraendert (Audit-Trail).
        """
        existing = self.get(proposal_id)
        if existing is None or existing.status != "offen":
            return None
        self.db.conn.execute(
            "UPDATE proposals SET summary=?, payload=? WHERE id=?",
            (summary, json.dumps(payload, ensure_ascii=False),
             proposal_id))
        self.db.conn.commit()
        return self.get(proposal_id)

    @staticmethod
    def _row_to_proposal(row: sqlite3.Row) -> Proposal:
        created_raw = (row["created_at"]
                       if "created_at" in row.keys() else None)
        created_at = None
        if created_raw:
            try:
                created_at = datetime.fromisoformat(created_raw)
            except ValueError:
                created_at = None
        return Proposal(
            id=row["id"],
            source=row["source"],
            summary=row["summary"],
            target_capability=row["target_capability"],
            payload=json.loads(row["payload"]) if row["payload"] else {},
            status=row["status"],
            created_at=created_at,
        )


# =====================================================================
#  Termine & Kalender (Modul C)
# =====================================================================
class CalendarRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, e: CalendarEvent) -> CalendarEvent:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO calendar_events (title, due_date, category,"
            " description, recurrence_days, person_id, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (e.title, e.due_date.isoformat(), e.category, e.description,
             e.recurrence_days, e.person_id, now))
        self.db.conn.commit()
        e.id = cur.lastrowid
        return e

    def list_all(self, include_deleted: bool = False) -> list[CalendarEvent]:
        sql = ("SELECT c.*, m.name AS person_name FROM calendar_events c"
               " LEFT JOIN family_members m ON m.id = c.person_id AND m.deleted_at IS NULL")
        if not include_deleted:
            sql += " WHERE c.deleted_at IS NULL"
        sql += " ORDER BY c.due_date"
        return [self._row_to_event(r) for r in self.db.conn.execute(sql)]

    def list_upcoming(self, horizon_days: int = 90) -> list[CalendarEvent]:
        """
        Liefert die naechsten Auftreten aller Termine. Read-only:
        eine Kopie mit verschobener due_date wird zurueckgegeben - das
        Originalobjekt bleibt unveraendert.
        """
        events: list[CalendarEvent] = []
        today = date.today()
        for e in self.list_all():
            next_occurrence = self._next_occurrence(e, today)
            if next_occurrence is None:
                continue
            days = (next_occurrence - today).days
            if days <= horizon_days:
                events.append(CalendarEvent(
                    id=e.id, title=e.title, due_date=next_occurrence,
                    category=e.category, description=e.description,
                    recurrence_days=e.recurrence_days,
                    person_id=e.person_id, person_name=e.person_name,
                ))
        events.sort(key=lambda x: x.due_date)
        return events

    @staticmethod
    def _next_occurrence(e: CalendarEvent, today: date) -> Optional[date]:
        if not e.recurrence_days or e.recurrence_days <= 0:
            return e.due_date if e.due_date >= today - timedelta(days=30) else None
        d = e.due_date
        while d < today:
            d = d + timedelta(days=e.recurrence_days)
        return d

    def delete(self, event_id: int) -> None:
        self.db.conn.execute(
            "DELETE FROM calendar_events WHERE id=?", (event_id,))
        self.db.conn.commit()

    def soft_delete(self, event_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE calendar_events SET deleted_at=? WHERE id=?"
            " AND deleted_at IS NULL", (_now_utc_iso(), event_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def restore(self, event_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE calendar_events SET deleted_at=NULL WHERE id=?"
            " AND deleted_at IS NOT NULL", (event_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def list_deleted(self) -> list[CalendarEvent]:
        rows = self.db.conn.execute(
            "SELECT c.*, m.name AS person_name FROM calendar_events c"
            " LEFT JOIN family_members m ON m.id = c.person_id AND m.deleted_at IS NULL"
            " WHERE c.deleted_at IS NOT NULL"
            " ORDER BY c.deleted_at DESC")
        return [self._row_to_event(r) for r in rows]

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> CalendarEvent:
        return CalendarEvent(
            id=row["id"], title=row["title"],
            due_date=date.fromisoformat(row["due_date"]),
            category=row["category"], description=row["description"],
            recurrence_days=row["recurrence_days"],
            person_id=row["person_id"],
            person_name=(row["person_name"] or "")
                          if "person_name" in row.keys() else "",
        )


# =====================================================================
#  Soziale Pflege (Modul E)
# =====================================================================
class SocialRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, c: SocialContact) -> SocialContact:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO social_contacts (name, relation, cadence_days,"
            " last_contacted, notes, created_at) VALUES (?,?,?,?,?,?)",
            (c.name, c.relation, c.cadence_days,
             c.last_contacted.isoformat() if c.last_contacted else None,
             c.notes, now))
        self.db.conn.commit()
        c.id = cur.lastrowid
        return c

    def list_all(self, include_deleted: bool = False) -> list[SocialContact]:
        sql = "SELECT * FROM social_contacts"
        if not include_deleted:
            sql += " WHERE deleted_at IS NULL"
        sql += " ORDER BY name"
        return [self._row_to_contact(r) for r in self.db.conn.execute(sql)]

    def get(self, contact_id: int) -> Optional[SocialContact]:
        r = self.db.conn.execute(
            "SELECT * FROM social_contacts WHERE id=?", (contact_id,)
        ).fetchone()
        return self._row_to_contact(r) if r else None

    def delete(self, contact_id: int) -> bool:
        cur = self.db.conn.execute(
            "DELETE FROM social_contacts WHERE id=?", (contact_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def soft_delete(self, contact_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE social_contacts SET deleted_at=? WHERE id=? "
            "AND deleted_at IS NULL", (_now_utc_iso(), contact_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def restore(self, contact_id: int) -> bool:
        cur = self.db.conn.execute(
            "UPDATE social_contacts SET deleted_at=NULL WHERE id=? "
            "AND deleted_at IS NOT NULL", (contact_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def list_deleted(self) -> list[SocialContact]:
        rows = self.db.conn.execute(
            "SELECT * FROM social_contacts"
            " WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC")
        return [self._row_to_contact(r) for r in rows]

    def mark_contacted(self, contact_id: int,
                       contacted_on: Optional[date] = None) -> None:
        self.db.conn.execute(
            "UPDATE social_contacts SET last_contacted=? WHERE id=?",
            ((contacted_on or date.today()).isoformat(), contact_id))
        self.db.conn.commit()

    @staticmethod
    def _row_to_contact(row: sqlite3.Row) -> SocialContact:
        last = row["last_contacted"]
        return SocialContact(
            id=row["id"], name=row["name"], relation=row["relation"],
            cadence_days=row["cadence_days"],
            last_contacted=date.fromisoformat(last) if last else None,
            notes=row["notes"],
        )


# =====================================================================
#  Assistenten-Log
# =====================================================================
class AssistantLogRepository:
    """
    Persistiert Gespraeche mit dem Assistenten.

    Rotation: 'append' loescht alte Eintraege, sobald die Tabelle die
    weiche Obergrenze 'max_entries' uebersteigt. Standard ist 5000, ein
    Wert, der auch nach mehreren Monaten Alltagsbetrieb klein bleibt.
    """

    def __init__(self, db: Database, max_entries: int = 5000):
        self.db = db
        self.max_entries = max_entries

    def append(self, role: str, content: str) -> AssistantLogEntry:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO assistant_log (role, content, created_at)"
            " VALUES (?,?,?)", (role, content, now))
        self.db.conn.commit()
        self._rotate()
        return AssistantLogEntry(id=cur.lastrowid, role=role, content=content)

    def _rotate(self) -> None:
        count = self.db.conn.execute(
            "SELECT COUNT(*) AS n FROM assistant_log").fetchone()["n"]
        if count <= self.max_entries:
            return
        to_drop = count - self.max_entries
        self.db.conn.execute(
            "DELETE FROM assistant_log WHERE id IN ("
            " SELECT id FROM assistant_log ORDER BY id ASC LIMIT ?)",
            (to_drop,))
        self.db.conn.commit()

    def tail(self, limit: int = 20) -> list[AssistantLogEntry]:
        rows = self.db.conn.execute(
            "SELECT * FROM assistant_log ORDER BY id DESC LIMIT ?",
            (limit,))
        out: list[AssistantLogEntry] = []
        for r in rows:
            out.append(AssistantLogEntry(
                id=r["id"], role=r["role"], content=r["content"]))
        return list(reversed(out))


class ModuleStateRepository:
    """Persistiert den Aktivierungszustand der Module."""

    def __init__(self, db: Database):
        self.db = db

    def disabled_modules(self) -> set[str]:
        rows = self.db.conn.execute(
            "SELECT module_id FROM module_states WHERE enabled=0")
        return {r["module_id"] for r in rows}

    def set_enabled(self, module_id: str, enabled: bool) -> None:
        now = _now_utc_iso()
        self.db.conn.execute(
            "INSERT INTO module_states (module_id, enabled, updated_at)"
            " VALUES (?,?,?)"
            " ON CONFLICT(module_id) DO UPDATE SET"
            " enabled=excluded.enabled, updated_at=excluded.updated_at",
            (module_id, int(bool(enabled)), now))
        self.db.conn.commit()


class DayEntryRepository:
    """Persistente Energie-Eintraege (Modul Tagesstruktur)."""

    def __init__(self, db: Database):
        self.db = db

    def upsert(self, entry: DayEntry) -> DayEntry:
        now = _now_utc_iso()
        self.db.conn.execute(
            "INSERT INTO day_entries (day, level, note, created_at)"
            " VALUES (?,?,?,?)"
            " ON CONFLICT(day) DO UPDATE SET"
            " level=excluded.level, note=excluded.note",
            (entry.day.isoformat(), entry.level, entry.note, now))
        self.db.conn.commit()
        return entry

    def list_recent(self, limit: int = 30) -> list[DayEntry]:
        rows = self.db.conn.execute(
            "SELECT * FROM day_entries ORDER BY day DESC LIMIT ?",
            (limit,))
        return [DayEntry(id=r["id"],
                          day=date.fromisoformat(r["day"]),
                          level=r["level"], note=r["note"])
                for r in rows]

    def has_entry_for(self, day: date) -> bool:
        r = self.db.conn.execute(
            "SELECT 1 FROM day_entries WHERE day=?", (day.isoformat(),)
        ).fetchone()
        return r is not None


class NoteRepository:
    """Repository fuer Freitext-Notizen, optional an Entitaeten geheftet."""

    def __init__(self, db: Database):
        self.db = db

    def add(self, note: Note) -> Note:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO notes (title, content, entity_type, entity_id,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (note.title, note.content, note.entity_type, note.entity_id,
             now, now))
        self.db.conn.commit()
        note.id = cur.lastrowid
        return note

    def update(self, note_id: int, title: Optional[str] = None,
                content: Optional[str] = None) -> Optional[Note]:
        existing = self.get(note_id)
        if existing is None:
            return None
        new_title = existing.title if title is None else title
        new_content = existing.content if content is None else content
        self.db.conn.execute(
            "UPDATE notes SET title=?, content=?, updated_at=? WHERE id=?",
            (new_title, new_content, _now_utc_iso(), note_id))
        self.db.conn.commit()
        return self.get(note_id)

    def attach(self, note_id: int, entity_type: Optional[str],
                entity_id: Optional[int]) -> Optional[Note]:
        if self.get(note_id) is None:
            return None
        self.db.conn.execute(
            "UPDATE notes SET entity_type=?, entity_id=?, updated_at=?"
            " WHERE id=?",
            (entity_type, entity_id, _now_utc_iso(), note_id))
        self.db.conn.commit()
        return self.get(note_id)

    def delete(self, note_id: int) -> bool:
        cur = self.db.conn.execute(
            "DELETE FROM notes WHERE id=?", (note_id,))
        self.db.conn.commit()
        return cur.rowcount > 0

    def delete_for_entity(self, entity_type: str, entity_id: int) -> int:
        """Loescht alle Notizen, die an die angegebene Entitaet geheftet
        sind. Verhindert verwaiste Notizen (M7)."""
        cur = self.db.conn.execute(
            "DELETE FROM notes WHERE entity_type=? AND entity_id=?",
            (entity_type, entity_id))
        self.db.conn.commit()
        return cur.rowcount

    def get(self, note_id: int) -> Optional[Note]:
        row = self.db.conn.execute(
            "SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        return self._row_to_note(row) if row else None

    def list_all(self) -> list[Note]:
        rows = self.db.conn.execute(
            "SELECT * FROM notes ORDER BY updated_at DESC, id DESC")
        return [self._row_to_note(r) for r in rows]

    def list_attached(self, entity_type: str,
                       entity_id: Optional[int] = None) -> list[Note]:
        if entity_id is None:
            rows = self.db.conn.execute(
                "SELECT * FROM notes WHERE entity_type=?"
                " ORDER BY updated_at DESC", (entity_type,))
        else:
            rows = self.db.conn.execute(
                "SELECT * FROM notes WHERE entity_type=? AND entity_id=?"
                " ORDER BY updated_at DESC", (entity_type, entity_id))
        return [self._row_to_note(r) for r in rows]

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> Note:
        return Note(
            id=row["id"], title=row["title"], content=row["content"],
            entity_type=row["entity_type"], entity_id=row["entity_id"],
        )


class AuditLogRepository:
    """Audit-Log fuer destruktive/aenderne Aktionen (B: Audit-Log)."""

    def __init__(self, db: Database):
        self.db = db

    def append(self, action: str,
                entity_type: Optional[str] = None,
                entity_id: Optional[int] = None,
                details: str = "",
                actor: str = "local") -> AuditLogEntry:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO audit_log (action, entity_type, entity_id,"
            " details, actor, created_at) VALUES (?,?,?,?,?,?)",
            (action, entity_type, entity_id, details, actor, now))
        self.db.conn.commit()
        return AuditLogEntry(
            id=cur.lastrowid, action=action, entity_type=entity_type,
            entity_id=entity_id, details=details, actor=actor)

    def tail(self, limit: int = 200) -> list[AuditLogEntry]:
        rows = self.db.conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
        out: list[AuditLogEntry] = []
        for r in rows:
            out.append(AuditLogEntry(
                id=r["id"], action=r["action"],
                entity_type=r["entity_type"], entity_id=r["entity_id"],
                details=r["details"], actor=r["actor"]))
        return list(reversed(out))


class TaskTemplateRepository:
    """Vorlagen fuer wiederkehrende Haushaltsaufgaben (C: Templates)."""

    def __init__(self, db: Database):
        self.db = db

    def add(self, t: TaskTemplate) -> TaskTemplate:
        now = _now_utc_iso()
        cur = self.db.conn.execute(
            "INSERT INTO task_templates (title, interval_days,"
            " description, created_at) VALUES (?,?,?,?)",
            (t.title, t.interval_days, t.description, now))
        self.db.conn.commit()
        t.id = cur.lastrowid
        return t

    def list_all(self) -> list[TaskTemplate]:
        rows = self.db.conn.execute(
            "SELECT * FROM task_templates ORDER BY title")
        return [TaskTemplate(
            id=r["id"], title=r["title"],
            interval_days=r["interval_days"],
            description=r["description"] or "")
            for r in rows]

    def get(self, template_id: int) -> Optional[TaskTemplate]:
        r = self.db.conn.execute(
            "SELECT * FROM task_templates WHERE id=?", (template_id,)
        ).fetchone()
        if r is None:
            return None
        return TaskTemplate(
            id=r["id"], title=r["title"],
            interval_days=r["interval_days"],
            description=r["description"] or "")

    def delete(self, template_id: int) -> bool:
        cur = self.db.conn.execute(
            "DELETE FROM task_templates WHERE id=?", (template_id,))
        self.db.conn.commit()
        return cur.rowcount > 0


class NoteAttachmentRepository:
    """N:M-Anhaenge zwischen Notizen und Entitaeten (C: Multi-Attach)."""

    def __init__(self, db: Database):
        self.db = db

    def attach(self, note_id: int, entity_type: str,
                entity_id: int) -> None:
        # Idempotent: gleiche Verknuepfung doppelt anlegen ist OK
        existing = self.db.conn.execute(
            "SELECT 1 FROM note_attachments WHERE note_id=?"
            " AND entity_type=? AND entity_id=?",
            (note_id, entity_type, entity_id)).fetchone()
        if existing:
            return
        self.db.conn.execute(
            "INSERT INTO note_attachments (note_id, entity_type,"
            " entity_id, created_at) VALUES (?,?,?,?)",
            (note_id, entity_type, entity_id, _now_utc_iso()))
        self.db.conn.commit()

    def detach(self, note_id: int, entity_type: str,
                entity_id: int) -> bool:
        cur = self.db.conn.execute(
            "DELETE FROM note_attachments WHERE note_id=? AND"
            " entity_type=? AND entity_id=?",
            (note_id, entity_type, entity_id))
        self.db.conn.commit()
        return cur.rowcount > 0

    def list_for_note(self, note_id: int) -> list[dict]:
        rows = self.db.conn.execute(
            "SELECT entity_type, entity_id FROM note_attachments"
            " WHERE note_id=?", (note_id,))
        return [{"entity_type": r["entity_type"],
                  "entity_id": r["entity_id"]} for r in rows]

    def list_for_entity(self, entity_type: str,
                         entity_id: int) -> list[int]:
        rows = self.db.conn.execute(
            "SELECT note_id FROM note_attachments WHERE entity_type=?"
            " AND entity_id=?", (entity_type, entity_id))
        return [r["note_id"] for r in rows]

    def delete_for_entity(self, entity_type: str, entity_id: int) -> int:
        cur = self.db.conn.execute(
            "DELETE FROM note_attachments WHERE entity_type=?"
            " AND entity_id=?", (entity_type, entity_id))
        self.db.conn.commit()
        return cur.rowcount


class SettingsRepository:
    """Einfacher Key-Value-Speicher fuer App-Einstellungen."""

    def __init__(self, db: Database):
        self.db = db

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        r = self.db.conn.execute(
            "SELECT value FROM app_settings WHERE key=?", (key,)
        ).fetchone()
        return r["value"] if r else default

    def set(self, key: str, value: Optional[str]) -> None:
        if value is None:
            self.db.conn.execute(
                "DELETE FROM app_settings WHERE key=?", (key,))
        else:
            now = _now_utc_iso()
            self.db.conn.execute(
                "INSERT INTO app_settings (key, value, updated_at)"
                " VALUES (?,?,?)"
                " ON CONFLICT(key) DO UPDATE SET"
                " value=excluded.value, updated_at=excluded.updated_at",
                (key, value, now))
        self.db.conn.commit()

    def all(self) -> dict[str, str]:
        rows = self.db.conn.execute("SELECT key, value FROM app_settings")
        return {r["key"]: r["value"] for r in rows}
