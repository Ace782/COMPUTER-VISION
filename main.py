"""AutoCast Vision - command line entry point.

Examples
--------
    python main.py demo                      # make a demo video, analyse it, build a report
    python main.py run --video data/demo_match.mp4 --dry-run --report
    python main.py run --video match.mp4 --toolkit     # drive the PUBGM toolkit graphics
    python main.py run --screen --toolkit
    python main.py gui
    python main.py calibrate --video my_match.mp4
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from autocast.config import AppConfig
from autocast.evaluation import Evaluator
from autocast.exceptions import AutoCastError
from autocast.reports.report_generator import ReportGenerator
from autocast.services.factory import build_engine
from autocast.services.overlay_client import OverlayClient
from autocast.services.toolkit_client import ToolkitClient
from autocast.sources.screen_capture import ScreenCaptureSource
from autocast.sources.video_file import VideoFileSource
from autocast.sources.webcam import WebcamSource

BASE = Path(__file__).resolve().parent


def _load_config(path: str | None) -> AppConfig:
    cfg_path = Path(path) if path else BASE / "config" / "default_config.json"
    return AppConfig.load(cfg_path)


def _make_source(args):
    if args.video:
        return VideoFileSource(args.video, start_s=args.start or 0.0)
    if args.screen:
        return ScreenCaptureSource()
    if args.camera is not None:
        return WebcamSource(args.camera)
    raise AutoCastError("Choose a source: --video FILE, --screen or --camera N")


def cmd_run(args) -> int:
    config = _load_config(args.config)
    if args.overlay_url:
        config.overlay_url = args.overlay_url
    engine = build_engine(config, base_dir=BASE, ocr_backend=args.ocr)
    if args.toolkit:
        client = ToolkitClient(config, dry_run=args.dry_run, auto_start=not args.no_auto_start)
    else:
        client = OverlayClient(config, dry_run=args.dry_run)
    engine.subscribe(lambda ev: print(ev.describe()))
    engine.subscribe(client)
    source = _make_source(args)
    state = engine.run(source, max_seconds=args.seconds)
    stats = engine.stats
    print(f"\nProcessed {stats.frames_processed} frames in {stats.elapsed_s:.1f}s "
          f"({stats.processing_fps:.1f} fps) | events: {stats.events} | "
          f"frames skipped (no match HUD): {stats.frames_gated} | "
          f"overlay failures: {client.failures}")
    if args.toolkit and not args.dry_run:
        print(f"Toolkit actions sent: {len(client.actions)} | refused: {len(client.rejected)} | "
              f"unmatched team tags: {client.unmatched or 'none'}")
        for msg in client.rejected:
            print("  refused ->", msg)
    if args.truth:
        ev = Evaluator()
        print("\nAccuracy vs ground truth:")
        print(ev.format(ev.evaluate(state.history, ev.load_truth(args.truth))))
    if args.report:
        name = args.video or "live source"
        paths = ReportGenerator(state, source_name=str(name)).generate(BASE / "output")
        print(f"\nReport saved: {paths['pdf']}\nEvent log   : {paths['csv']}")
    return 0


def cmd_demo(args) -> int:
    from autocast.tools.make_demo_video import generate
    paths = generate(BASE / "data")
    args.video, args.screen, args.camera = str(paths["video"]), False, None
    args.truth, args.report, args.dry_run = str(paths["truth"]), True, True
    args.config, args.overlay_url = None, None
    args.toolkit, args.no_auto_start = False, False
    args.start, args.seconds = None, None
    return cmd_run(args)


def cmd_gui(args) -> int:
    from autocast.gui.app import launch
    launch(BASE)
    return 0


def cmd_calibrate(args) -> int:
    from autocast.tools.calibrate import run_calibration
    run_calibration(args.video, args.config or str(BASE / "config" / "default_config.json"),
                    BASE / "templates", args.time)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="autocast", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="analyse a video / screen / camera")
    run.add_argument("--video")
    run.add_argument("--screen", action="store_true")
    run.add_argument("--camera", type=int)
    run.add_argument("--start", type=float, help="video file: start at this second")
    run.add_argument("--seconds", type=float, help="stop after this many seconds")
    run.add_argument("--config")
    run.add_argument("--overlay-url")
    run.add_argument("--dry-run", action="store_true", help="do not contact the overlay server")
    run.add_argument("--toolkit", action="store_true",
                     help="send events to the PUBGM Broadcast Toolkit (eliminations + Chicken Dinner)")
    run.add_argument("--no-auto-start", action="store_true",
                     help="with --toolkit: do not start the toolkit match automatically")
    run.add_argument("--report", action="store_true", help="write CSV + PDF report")
    run.add_argument("--truth", help="ground-truth JSON for accuracy evaluation")
    run.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "template"])
    run.set_defaults(func=cmd_run)

    demo = sub.add_parser("demo", help="generate a demo video and analyse it")
    demo.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "template"])
    demo.set_defaults(func=cmd_demo)

    gui = sub.add_parser("gui", help="open the Tkinter interface")
    gui.set_defaults(func=cmd_gui)

    cal = sub.add_parser("calibrate", help="draw the ROIs on a frame of your own video")
    cal.add_argument("--video", required=True)
    cal.add_argument("--config")
    cal.add_argument("--time", type=float, default=5.0, help="frame time in seconds")
    cal.set_defaults(func=cmd_calibrate)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        return args.func(args)
    except AutoCastError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
