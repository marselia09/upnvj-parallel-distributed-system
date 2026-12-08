"""Database setup entrypoint; scripts.run_cluster launches the integrated app."""
import argparse
from scripts.setup import initialize

def main():
    parser = argparse.ArgumentParser(description='Student processing system')
    parser.add_argument('command', choices=['setup'])
    parser.parse_args()
    print(initialize())

if __name__ == '__main__':
    main()
