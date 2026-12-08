"""Coordinator registry uses monotonic clocks, not cross-node wall clock time."""
import threading
import time
from datetime import datetime, timezone

class NodeRegistry:
    def __init__(self, offline_timeout=6):
        self.offline_timeout = offline_timeout
        self.lock = threading.RLock()
        self.nodes = {}

    def register(self, payload):
        node_id, host, port = payload['node_id'], payload['host'], payload['port']
        if not isinstance(node_id, str) or not node_id or len(node_id) > 80:
            raise ValueError('Invalid node_id')
        if not isinstance(host, str) or not host or type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('Invalid worker address')
        versions = payload.get('versions', [])
        if not isinstance(versions, list) or any(type(v) is not int or v < 1 for v in versions):
            raise ValueError('Invalid available versions')
        with self.lock:
            self.nodes[node_id] = dict(node_id=node_id, host=host, port=port,
                versions=versions, active_tasks=payload.get('active_tasks', []),
                seen=time.monotonic(), last_seen=datetime.now(timezone.utc).isoformat())
        return self.get(node_id)

    def get(self, node_id):
        with self.lock:
            node = dict(self.nodes[node_id])
        node['status'] = 'ONLINE' if time.monotonic() - node.pop('seen') < self.offline_timeout else 'OFFLINE'
        return node

    def all(self):
        with self.lock:
            return [self.get(node_id) for node_id in sorted(self.nodes)]

    def eligible(self, version=None):
        return [node for node in self.all() if node['status'] == 'ONLINE'
                and (version is None or version in node['versions'])]

    def synced(self, node_id, version):
        with self.lock:
            node = self.nodes[node_id]
            node['versions'] = sorted(set(node['versions']) | {version})
