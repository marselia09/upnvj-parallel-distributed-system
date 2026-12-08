"""Adapter syncs immutable version before scheduler dispatch."""
class DistributedService:
    def __init__(self, registry, scheduler, sync_node):
        self.registry, self.scheduler, self.sync_node = registry, scheduler, sync_node

    def run(self, records, rules, options):
        version = options['_version']
        for node in self.registry.eligible():
            if version not in node['versions']:
                try:
                    self.sync_node(node['node_id'], version)
                except (OSError, ValueError):
                    pass
        return self.scheduler.run(records, rules, options)
