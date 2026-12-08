"""Chunked verified transfers for immutable SQLite snapshots and task JSON."""
import base64
import hashlib
import os
import re
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from config.settings import Settings
from distributed.protocol import decode_json, encode_json

CHUNK_BYTES = Settings().chunk_bytes
MAX_TRANSFER_BYTES = 256 * 1024 * 1024

def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()

def validate_snapshot(path, version, record_count):
    with closing(sqlite3.connect(f'{Path(path).resolve().as_uri()}?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Snapshot integrity_check failed')
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('Snapshot foreign key check failed')
        manifest = db.execute('SELECT version, record_count FROM snapshot_manifest').fetchall()
        if len(manifest) != 1 or tuple(manifest[0]) != (version, record_count):
            raise ValueError('Snapshot manifest/version mismatch')
        if db.execute('SELECT COUNT(*) FROM grades').fetchone()[0] != record_count:
            raise ValueError('Snapshot record count mismatch')

class TransferReceiver:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.active, self.completed = {}, {}

    def _id(self, value):
        if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value):
            raise ValueError('Invalid transfer_id')
        return value

    def _clean(self):
        now = time.monotonic()
        for transfer_id, state in list(self.active.items()):
            if now - state['seen'] > 120:
                state['path'].unlink(missing_ok=True)
                del self.active[transfer_id]
        for transfer_id, state in list(self.completed.items()):
            if now - state['seen'] > 120:
                if state['meta']['kind'] == 'result':
                    state['path'].unlink(missing_ok=True)
                del self.completed[transfer_id]

    def begin(self, metadata):
        with self.lock:
            self._clean()
            transfer_id = self._id(metadata['transfer_id'])
            if transfer_id in self.active or transfer_id in self.completed:
                raise ValueError('Duplicate transfer ID')
            if len(self.active) >= 16 or len(self.completed) >= 256:
                raise ValueError('Transfer capacity exceeded')
            size = metadata['byte_size']
            if type(size) is not int or not 0 < size <= MAX_TRANSFER_BYTES:
                raise ValueError('Transfer size must be 1..256 MiB')
            if metadata['kind'] not in ('snapshot', 'result'):
                raise ValueError('Unknown transfer kind')
            if not isinstance(metadata.get('sha256'), str) or not re.fullmatch('[a-f0-9]{64}', metadata['sha256']):
                raise ValueError('Invalid SHA-256')
            if metadata['kind'] == 'snapshot':
                for field in ('version', 'record_count'):
                    if type(metadata.get(field)) is not int or metadata[field] < (1 if field == 'version' else 0):
                        raise ValueError(f'Invalid {field}')
            path = self.root / f'{transfer_id}.part'
            with path.open('xb'):
                pass
            self.active[transfer_id] = dict(meta=dict(metadata), path=path, offset=0, seen=time.monotonic())
            return {'next_offset': 0}

    def chunk(self, payload):
        with self.lock:
            transfer_id = self._id(payload['transfer_id'])
            state = self.active[transfer_id]
            try:
                if type(payload['offset']) is not int or payload['offset'] != state['offset']:
                    raise ValueError('Chunk offset mismatch')
                encoded = payload['data']
                if not isinstance(encoded, str) or len(encoded) > ((CHUNK_BYTES + 2) // 3) * 4:
                    raise ValueError('Chunk too large')
                raw = base64.b64decode(encoded, validate=True)
                if not raw or len(raw) > CHUNK_BYTES or state['offset'] + len(raw) > state['meta']['byte_size']:
                    raise ValueError('Invalid chunk size')
                with state['path'].open('ab') as stream:
                    stream.write(raw)
                state['offset'] += len(raw)
                state['seen'] = time.monotonic()
                return {'next_offset': state['offset']}
            except Exception:
                state['path'].unlink(missing_ok=True)
                del self.active[transfer_id]
                raise

    def end(self, payload):
        with self.lock:
            transfer_id = self._id(payload['transfer_id'])
            state = self.active.pop(transfer_id)
            path, metadata = state['path'], state['meta']
            try:
                if state['offset'] != metadata['byte_size'] or file_hash(path) != metadata['sha256']:
                    raise ValueError('CHECKSUM_MISMATCH: byte size or SHA-256 differs')
                if metadata['kind'] == 'snapshot':
                    validate_snapshot(path, metadata['version'], metadata['record_count'])
                    final = self.root / f"dataset_v{metadata['version']}.db"
                    if final.exists():
                        if file_hash(final) != metadata['sha256']:
                            raise ValueError('Immutable version already exists with different checksum')
                        path.unlink()
                    else:
                        os.replace(path, final)
                        final.chmod(0o444)
                else:
                    decode_json(path.read_bytes())
                    final = self.root / f'{transfer_id}.json'
                    os.replace(path, final)
                state['path'], state['seen'] = final, time.monotonic()
                self.completed[transfer_id] = state
                return dict(status='VERIFIED', checksum=metadata['sha256'])
            except Exception:
                path.unlink(missing_ok=True)
                raise

    def consume_result(self, transfer_id, task_id, attempt):
        with self.lock:
            state = self.completed[self._id(transfer_id)]
            meta = state['meta']
            if meta['kind'] != 'result' or meta.get('task_id') != task_id or meta.get('attempt') != attempt:
                raise ValueError('Result transfer task/attempt mismatch')
            result = decode_json(state['path'].read_bytes())
            state['path'].unlink()
            del self.completed[transfer_id]
            return result

def transfer_file(client, path, metadata):
    path = Path(path)
    transfer_id = str(uuid4())
    meta = dict(metadata, transfer_id=transfer_id, byte_size=path.stat().st_size, sha256=file_hash(path))
    client.request('TRANSFER_BEGIN', meta)
    offset = 0
    with path.open('rb') as stream:
        for raw in iter(lambda: stream.read(CHUNK_BYTES), b''):
            ack = client.request('TRANSFER_CHUNK', dict(transfer_id=transfer_id, offset=offset,
                                 data=base64.b64encode(raw).decode('ascii')))
            offset += len(raw)
            if ack['next_offset'] != offset:
                raise ValueError('Receiver chunk ACK mismatch')
    ack = client.request('TRANSFER_END', {'transfer_id': transfer_id})
    if ack.get('checksum') != meta['sha256']:
        raise ValueError('Receiver checksum ACK mismatch')
    return transfer_id
