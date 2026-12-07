"""Initialize runtime directories and primary metadata tables."""
from config.settings import Settings
from core.writer import SingleWriter

def main():
    settings = Settings()
    settings.storage.mkdir(parents=True, exist_ok=True)
    for name in ('replicas', 'snapshots', 'logs'):
        (settings.storage / name).mkdir(exist_ok=True)
    with SingleWriter(settings.storage / 'primary.db'):
        pass
    print(f'Initialized {settings.storage}')

if __name__ == '__main__':
    main()
