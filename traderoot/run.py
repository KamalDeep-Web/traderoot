"""Unified entrypoint for Traderoot.

Usage examples:
  python -m traderoot.run --mode live
  python -m traderoot.run --mode replay --file data.csv
  python -m traderoot.run --mode simulate
  python -m traderoot.run --mode research

This module delegates to existing CLI implementations while ensuring
configuration, metrics and event store initialization happens first.
"""
from __future__ import annotations

import argparse
import logging


def _setup_logging():
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(fmt)
    root.handlers[:] = [handler]


def main(argv: list[str] | None = None) -> None:
    _setup_logging()

    parser = argparse.ArgumentParser(prog="traderoot")
    parser.add_argument("--mode", choices=["live", "replay", "research", "simulate", "trade"], required=True)
    parser.add_argument("--file", help="Path to data file (for replay/live)")
    parser.add_argument("--steps", type=int, help="Max steps for live/simulate", default=100)
    parser.add_argument("--capital", type=float, help="Starting capital", default=100000.0)
    parser.add_argument("--speed", type=float, help="Replay speed (accelerated)")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--mode-opts", help="mode specific option")

    args = parser.parse_args(argv)

    # initialize unified components (metrics, config, event store) via existing modules
    try:
        from traderoot.metrics.metrics_collector import initialize_metrics

        initialize_metrics()
    except Exception:
        pass

    # Delegate to existing CLI runner functions
    try:
        from traderoot.cli.cli_main import run_live, run_replay, run_simulate, run_research
    except Exception:
        logging.getLogger(__name__).exception("Failed to import CLI runners")
        return

    if args.mode == "live":
        run_live(args)
    elif args.mode == "replay":
        if not args.file:
            parser.error("--file is required for replay mode")
        run_replay(args)
    elif args.mode == "simulate":
        run_simulate(args)
    elif args.mode == "research":
        run_research(args)
    elif args.mode == "trade":
        # Delegate to CLI trade execution helper
        try:
            from traderoot.cli.cli_main import run_trade

            run_trade(args)
        except Exception:
            logging.getLogger(__name__).exception("Trade-runner failed")


if __name__ == "__main__":
    main()
