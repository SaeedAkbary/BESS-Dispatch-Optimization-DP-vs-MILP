import argparse

from .data import download
from .experiments import evaluate, study


def main():
    parser = argparse.ArgumentParser(description="Reproducible battery arbitrage optimization benchmark")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("download")
    fetch.add_argument("--output", default="data/historical")
    fetch.add_argument("--start", default="2024-03-24T00:00Z")
    fetch.add_argument("--end", default="2024-04-07T00:00Z")
    run = commands.add_parser("evaluate")
    run.add_argument("--prices", default="data/historical/prices.csv")
    run.add_argument("--output", default="results")
    bench = commands.add_parser("study")
    bench.add_argument("--output", default="grid_timing.csv")
    args = parser.parse_args()
    if args.command == "download":
        print(f"Downloaded {len(download(args.output, args.start, args.end))} validated intervals")
    elif args.command == "evaluate":
        print(evaluate(args.prices, args.output).to_string(index=False))
    else:
        study(args.output)


if __name__ == "__main__":
    main()
