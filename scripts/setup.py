"""Idempotent SQLite setup: preserve existing academic data and publish a snapshot."""
import argparse
from pathlib import Path
from config.settings import Settings
from core.writer import SingleWriter
from data_management.data_service import DataService, validate_main_dataset
from data_management.generator import generate_dataset

def initialize(storage=None, seed=42):
    storage = Path(storage or Settings().storage)
    storage.mkdir(parents=True, exist_ok=True)
    for name in ('replicas', 'snapshots', 'logs', 'benchmarks'):
        (storage / name).mkdir(exist_ok=True)
    with SingleWriter(storage / 'primary.db') as writer:
        data = DataService(writer, storage)
        if not data.count_records():
            data.replace_all(generate_dataset(2500, seed))
        records = data.load_primary_records()
        validate_main_dataset(records)
        version = writer.submit(lambda db: db.execute('SELECT MAX(version) FROM dataset_versions').fetchone()[0]).result()
        if version is None:
            version = data.publish_snapshot(seed).version
        else:
            if not data.verify_snapshot(version):
                raise ValueError('Registered snapshot missing/corrupted; inspect storage before starting cluster')
            if data.load_records(version) != records:
                version = data.publish_snapshot().version
        return dict(storage=str(storage), version=version, students=500, courses=5, record_count=len(records))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--storage', type=Path, default=Settings().storage)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    print(initialize(args.storage, args.seed))

if __name__ == '__main__':
    main()
