"""Transfer verification must preserve old replica on any failure."""
import base64
import hashlib
import tempfile
import unittest
from pathlib import Path

from data_management.data_service import DataService
from tests.fixtures import academic_fixture
from distributed.replication import TransferReceiver


class ReplicationTests(unittest.TestCase):
    def test_corrupt_transfer_offset_and_version_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source.db'
            DataService._build_snapshot(source, academic_fixture(), 1, 42)
            raw = source.read_bytes()
            receiver = TransferReceiver(root / 'replicas')
            metadata = dict(transfer_id='first', kind='snapshot', version=1,
                            record_count=3, byte_size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            receiver.begin(metadata)
            receiver.chunk(dict(transfer_id='first', offset=0, data=base64.b64encode(raw).decode()))
            receiver.end({'transfer_id': 'first'})
            original = (root / 'replicas/dataset_v1.db').read_bytes()
            receiver.begin(dict(metadata, transfer_id='bad', version=2))
            with self.assertRaises(ValueError):
                receiver.chunk(dict(transfer_id='bad', offset=1, data='YWJj'))
            receiver.begin(dict(metadata, transfer_id='corrupt', version=2))
            damaged = raw[:-1] + bytes([raw[-1] ^ 1])
            receiver.chunk(dict(transfer_id='corrupt', offset=0, data=base64.b64encode(damaged).decode()))
            with self.assertRaises(ValueError):
                receiver.end({'transfer_id': 'corrupt'})
            receiver.begin(dict(metadata, transfer_id='wrong-version', version=2))
            receiver.chunk(dict(transfer_id='wrong-version', offset=0, data=base64.b64encode(raw).decode()))
            with self.assertRaises(ValueError):
                receiver.end({'transfer_id': 'wrong-version'})
            self.assertEqual((root / 'replicas/dataset_v1.db').read_bytes(), original)
            self.assertFalse((root / 'replicas/dataset_v2.db').exists())

    def test_oversized_chunk_incomplete_transfer_and_conflicting_version(self):
        from distributed.replication import CHUNK_BYTES
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receiver = TransferReceiver(root / 'replicas')
            def metadata(transfer_id, raw, kind='result', **kwargs):
                return dict(transfer_id=transfer_id, kind=kind, byte_size=len(raw),
                            sha256=hashlib.sha256(raw).hexdigest(), **kwargs)
            raw = b'{}'
            receiver.begin(metadata('incomplete', raw, task_id='t', attempt=1))
            with self.assertRaises(ValueError):
                receiver.end({'transfer_id': 'incomplete'})
            large = b'x' * (CHUNK_BYTES + 1)
            receiver.begin(metadata('large', large))
            with self.assertRaises(ValueError):
                receiver.chunk(dict(transfer_id='large', offset=0, data=base64.b64encode(large).decode()))
            source = root / 'source.db'
            DataService._build_snapshot(source, academic_fixture(), 1, 42)
            raw = source.read_bytes()
            def publish(transfer_id, content):
                receiver.begin(metadata(transfer_id, content, kind='snapshot', version=1, record_count=3))
                receiver.chunk(dict(transfer_id=transfer_id, offset=0, data=base64.b64encode(content).decode()))
                return receiver.end({'transfer_id': transfer_id})
            publish('valid', raw)
            # A different valid SQLite snapshot cannot replace the same immutable version.
            other = root / 'other.db'
            from dataclasses import replace
            records = academic_fixture()
            records[0] = replace(records[0], nilai=12.34)
            DataService._build_snapshot(other, records, 1, 42)
            with self.assertRaises(ValueError):
                publish('conflict', other.read_bytes())
            self.assertEqual((root / 'replicas/dataset_v1.db').read_bytes(), raw)
