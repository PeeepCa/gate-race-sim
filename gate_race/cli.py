import argparse

from gate_race import VERSION


def main():
    parser = argparse.ArgumentParser(prog="gate-race", description="A small drone gate-race simulator.")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.parse_args()
