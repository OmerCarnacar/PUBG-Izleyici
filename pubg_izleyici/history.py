"""Oturum ve 60 saniyelik test geçmişi. Eski JSON dosyası değiştirilmez."""
import json
import logging
import math
import sqlite3
from contextlib import closing
from pathlib import Path

_FIELDS = ('date', 'type', 'fps', 'low1', 'low01', 'st', 'cpu', 'gpu', 'hs', 'gfx')
_INSERT = "INSERT INTO history (" + ",".join(_FIELDS) + ") VALUES (?,?,?,?,?,?,?,?,?,?)"


def _values(row):
    if not isinstance(row, dict) or not isinstance(row.get('date'), str):
        raise ValueError('Geçersiz geçmiş kaydı')
    values = [row['date'], str(row.get('type', ''))]
    for key in _FIELDS[2:-1]:
        value = row.get(key) or 0
        if not isinstance(value, (float, int)) or not math.isfinite(value) or value < 0:
            raise ValueError('Geçersiz ölçüm')
        values.append(value)
    return (*values, str(row.get('gfx', '')))


class History:
    def __init__(self, folder):
        self.path = Path(folder) / 'gecmis.sqlite3'
        self.legacy = Path(folder) / 'gecmis.json'

    def _initialize(self, db):
        db.execute('BEGIN IMMEDIATE')
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version == 1:
            return
        if version:
            raise ValueError('Desteklenmeyen geçmiş sürümü')
        db.execute("""CREATE TABLE history (
            id INTEGER PRIMARY KEY, date TEXT, type TEXT, fps REAL, low1 REAL, low01 REAL,
            st INTEGER, cpu REAL, gpu REAL, hs REAL, gfx TEXT)""")
        if self.legacy.exists():
            try:
                rows = json.loads(self.legacy.read_text(encoding='utf-8-sig'))
                if not isinstance(rows, list):
                    raise ValueError('Geçmiş liste olmalı')
            except (ValueError, OSError):
                logging.warning('Eski geçmiş okunamadı. JSON dosyası korundu.')
            else:
                for row in rows[-200:]:
                    try:
                        db.execute(_INSERT, _values(row))
                    except (ValueError, OverflowError):
                        logging.warning('Bozuk geçmiş kaydı atlandı')
        db.execute('PRAGMA user_version = 1')

    def append(self, row):
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            self._initialize(db)
            db.execute(_INSERT, _values(row))
            db.execute('DELETE FROM history WHERE id <= (SELECT id FROM history ORDER BY id DESC LIMIT 1 OFFSET 200)')

    def recent(self):
        try:
            with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
                db.row_factory = sqlite3.Row
                if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                    self._initialize(db)
                return [dict(r) for r in db.execute('SELECT * FROM history ORDER BY id')]
        except (sqlite3.Error, OSError, ValueError):
            logging.exception('Performans geçmişi okunamadı')
            return []
