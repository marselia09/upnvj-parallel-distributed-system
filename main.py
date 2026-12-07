"""Foundation CLI; network/UI commands become available after owner integration."""
import argparse
from scripts.setup import main as setup

def main():
    parser = argparse.ArgumentParser(description='Student processing system')
    parser.add_argument('command', choices=['setup'])
    parser.parse_args()
    setup()

if __name__ == '__main__':
    main()
