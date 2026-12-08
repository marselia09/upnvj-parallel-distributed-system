"""Primary metadata schema; academic schema remains owned by Gina."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS dataset_versions (
 version INTEGER PRIMARY KEY, seed INTEGER, record_count INTEGER NOT NULL,
 sha256 TEXT NOT NULL, snapshot_path TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
 job_id TEXT PRIMARY KEY, version INTEGER NOT NULL REFERENCES dataset_versions(version),
 mode TEXT NOT NULL, rules_hash TEXT NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL, finished_at TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS tasks (
 task_id TEXT PRIMARY KEY, job_id TEXT REFERENCES jobs(job_id), partition_id INTEGER,
 node_id TEXT, attempt INTEGER NOT NULL, status TEXT NOT NULL, error TEXT,
 UNIQUE(job_id, partition_id));
CREATE TABLE IF NOT EXISTS processing_results (
 job_id TEXT REFERENCES jobs(job_id), student_id INTEGER, result_json TEXT NOT NULL,
 PRIMARY KEY(job_id, student_id));
CREATE TABLE IF NOT EXISTS job_statistics (
 job_id TEXT PRIMARY KEY REFERENCES jobs(job_id), statistics_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS benchmark_results (
 benchmark_id TEXT PRIMARY KEY, job_id TEXT REFERENCES jobs(job_id), worker_count INTEGER,
 repeat_no INTEGER, elapsed_s REAL, record_count INTEGER, read_s REAL, write_s REAL);
CREATE TABLE IF NOT EXISTS nodes (
 node_id TEXT PRIMARY KEY, host TEXT, port INTEGER, last_seen TEXT, status TEXT,
 available_versions_json TEXT);
CREATE TABLE IF NOT EXISTS replication_logs (
 id INTEGER PRIMARY KEY, node_id TEXT REFERENCES nodes(node_id),
 version INTEGER REFERENCES dataset_versions(version), status TEXT, checksum TEXT,
 created_at TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS job_options (
 job_id TEXT PRIMARY KEY REFERENCES jobs(job_id), options_json TEXT NOT NULL);
"""

def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA busy_timeout=5000')
    return db
