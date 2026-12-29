"""SQLite-Schema des Vogelhauses.

events        ein Ereignis = zusammenhaengende Bewegung vor der Kamera (Beginn/Ende, Clip)
sightings     eine Sichtung = ein Vogel in einem Ereignis: Art + Sicherheit + Top-5, Ausschnitt, Rahmen, Clip, MERKMALSVEKTOR (embedding, float32-Bytes,
              embedding_model/-dim benennen das Modell - so lassen sich spaeter neue Modelle nachziehen) und individual_id fuer die spaetere
              Wiedererkennung einzelner Voegel (zuerst Kohlmeisen)
individuals   einzelne, wiedererkannte Tiere (Phase 3)
species_manual: vom Nutzer korrigierte Art - ueberschreibt die erkannte (effektive Art = COALESCE(species_manual, species)).
demo = 1 kennzeichnet Testdaten (aus Fotos), die nicht zur echten Statistik gehoeren sollen.
"""
import sqlite3

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_start TEXT NOT NULL, ts_end TEXT, camera TEXT,
    motion_frames INTEGER DEFAULT 0, sightings INTEGER DEFAULT 0, clip TEXT, demo INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS individuals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    species TEXT NOT NULL, name TEXT, created_at TEXT NOT NULL, notes TEXT
);
CREATE TABLE IF NOT EXISTS sightings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER REFERENCES events(id),
    ts TEXT NOT NULL, camera TEXT,
    species TEXT, species_de TEXT, species_score REAL, top5 TEXT, outside_list TEXT,
    det_score REAL, bbox TEXT, frames INTEGER DEFAULT 1,
    crop TEXT, clip TEXT,
    embedding BLOB, embedding_model TEXT, embedding_dim INTEGER,
    species_manual TEXT, species_manual_de TEXT,
    individual_id INTEGER REFERENCES individuals(id),
    notes TEXT, demo INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_sightings_ts ON sightings(ts);
CREATE INDEX IF NOT EXISTS idx_sightings_species ON sightings(species);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts_start);
"""

# effektive Art (Korrektur vor Erkennung)
SP = "COALESCE(species_manual, species)"
SP_DE = "COALESCE(species_manual_de, species_de)"


def connect(path):
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    conn.commit()
    return conn
