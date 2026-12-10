from contextlib import contextmanager
from pathlib import Path
import sqlite3


SCHEMA = '''
CREATE TABLE IF NOT EXISTS yards (
    name TEXT PRIMARY KEY,
    configuration TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    yard TEXT NOT NULL REFERENCES yards(name),
    kind TEXT NOT NULL CHECK(kind IN ('weight','screen')),
    delivery TEXT NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY(yard,kind,delivery)
);
CREATE TABLE IF NOT EXISTS bags (
    yard TEXT NOT NULL REFERENCES yards(name),
    bag TEXT NOT NULL,
    bed TEXT NOT NULL,
    work TEXT NOT NULL,
    seal TEXT NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY(yard,bag),
    UNIQUE(yard,bed),
    UNIQUE(yard,work),
    UNIQUE(yard,seal)
);
CREATE TABLE IF NOT EXISTS sites (
    yard TEXT NOT NULL,
    bag TEXT NOT NULL,
    receipt TEXT NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY(yard,bag),
    UNIQUE(yard,receipt),
    FOREIGN KEY(yard,bag) REFERENCES bags(yard,bag)
);
CREATE TABLE IF NOT EXISTS stock_movements (
    yard TEXT NOT NULL REFERENCES yards(name),
    bag TEXT NOT NULL,
    bed TEXT NOT NULL,
    grade TEXT NOT NULL,
    kg INTEGER NOT NULL,
    origin TEXT NOT NULL,
    evidence TEXT,
    destination TEXT NOT NULL
);
'''


class YardBook:
    def __init__(self,path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as database:
            database.execute('PRAGMA journal_mode = WAL')
            database.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        database = sqlite3.connect(self.path,isolation_level=None)
        database.row_factory = sqlite3.Row
        database.execute('PRAGMA foreign_keys=ON')
        try:
            yield database
        finally:
            database.close()

    @contextmanager
    def transaction(self, mutation):
        with self.connect() as database:
            database.execute('BEGIN IMMEDIATE' if mutation else 'BEGIN')
            try:
                yield database
                database.commit()
            except BaseException:
                database.rollback()
                raise
