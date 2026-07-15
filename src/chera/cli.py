"""chera command-line interface.

The CLI is the *engine* surface (scan, watch, exports). The main consumption
surface is the local web app: ``chera ui``.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from chera import __version__
from chera.core.ask import ask
from chera.core.store import TWIN_DIR, load_twin, scan
from chera.errors import CheraError
from chera.learn import build_learn, build_report

_CLASS_BADGE = {"documented": "[doc]", "hypothesis": "[hyp]", "unknown": "[???]", "anomaly": "[!!!]"}


def _root(args: argparse.Namespace) -> Path:
    return Path(getattr(args, "path", None) or ".").resolve()


def _require_twin(root: Path) -> dict:
    twin = load_twin(root)
    if twin is None:
        raise CheraError("no twin found \u2014 run `chera scan` first (or `chera ui`).")
    return twin


def _cmd_scan(args: argparse.Namespace) -> int:
    root = _root(args)
    twin = scan(root, narrate=args.narrate)
    project = twin["project"]
    print(
        f"scanned {project['name']}: {project['commit_count']} commits, "
        f"{project['session_count']} sessions -> {len(twin['episodes'])} episodes, "
        f"{len(twin['decisions'])} decisions ({TWIN_DIR}/twin.json)"
    )
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    from chera.server import serve

    root = _root(args)
    if not args.no_scan:
        scan(root, narrate=args.narrate)
    serve(root, port=args.port, open_browser=not args.no_browser)
    return 0


def _cmd_watch(args: argparse.Namespace) -> int:
    from chera.watch import watch

    root = _root(args)
    print(f"watching {root} every {args.interval}s \u2014 Ctrl+C to stop")
    try:
        watch(
            root,
            interval=args.interval,
            iterations=args.iterations,
            narrate=args.narrate,
            on_update=lambda: print(f"twin updated at {datetime.now(timezone.utc).isoformat()[:19]}Z"),
        )
    except KeyboardInterrupt:
        pass
    return 0


def _parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise CheraError(f"invalid --since date: {value} (expected YYYY-MM-DD)") from exc


def _cmd_timeline(args: argparse.Namespace) -> int:
    twin = _require_twin(_root(args))
    since = _parse_since(args.since)
    episodes_by_id = {episode["id"]: episode for episode in twin["episodes"]}
    decisions_by_episode: dict[str, list[dict]] = {}
    for decision in twin["decisions"]:
        decisions_by_episode.setdefault(decision["episode_id"], []).append(decision)

    def keep(episode: dict) -> bool:
        if since and datetime.fromisoformat(episode["end"]) < since:
            return False
        if args.path_prefix:
            return any(path.startswith(args.path_prefix) for path in episode["files"])
        return True

    for era in twin["eras"]:
        era_episodes = [episodes_by_id[eid] for eid in era["episode_ids"] if keep(episodes_by_id[eid])]
        if not era_episodes:
            continue
        print(f"{era['title']}  ({len(era_episodes)} episodes)")
        if args.depth == "era":
            continue
        for episode in era_episodes:
            why = episode["why"]
            badge = _CLASS_BADGE.get(why["class"], "[???]")
            print(
                f"  {episode['id']:>6} {episode['start'][:10]} \u00b7 {episode['title']} "
                f"({episode['kind']}) {badge} {why['confidence']}% \u00b7 "
                f"{len(episode['commit_shas'])}c/{len(episode['session_ids'])}s"
            )
            if args.depth == "decision":
                for decision in decisions_by_episode.get(episode["id"], []):
                    print(f"          {decision['id']} [{decision['status_now']}] {decision['title']}")
    return 0


def _print_answer(result: dict) -> None:
    print(result["answer"])
    if result["found"] and len(result["results"]) > 1:
        print("\nOther matches:")
        for item in result["results"][1:]:
            print(f"- {item['id']} [{item['status_now']}] {item['title']} (score {item['score']})")


def _cmd_ask(args: argparse.Namespace) -> int:
    twin = _require_twin(_root(args))
    result = ask(twin, " ".join(args.question))
    _print_answer(result)
    return 0 if result["found"] else 2


def _cmd_learn(args: argparse.Namespace) -> int:
    root = _root(args)
    twin = _require_twin(root)
    out_dir = Path(args.out) if args.out else root / TWIN_DIR / "learn"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in build_learn(twin).items():
        (out_dir / name).write_text(content, encoding="utf-8")
    print(f"learn course written to {out_dir}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    root = _root(args)
    twin = _require_twin(root)
    out = Path(args.out) if args.out else root / TWIN_DIR / "report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_report(twin), encoding="utf-8")
    print(f"report written to {out}")
    return 0


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--path", dest="path", default=None, help="project root (default: cwd)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chera",
        description="chera (\u0686\u0631\u0627) answers the WHY of your codebase \u2014 "
        "a local, evidence-first story of how your project came to be.",
    )
    parser.add_argument("--version", action="version", version=f"chera {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="build/refresh the project twin from git + agent sessions")
    p_scan.add_argument("--narrate", action="store_true", help="narrate new episodes with your LLM (BYOK)")
    _add_common(p_scan)
    p_scan.set_defaults(func=_cmd_scan)

    p_ui = sub.add_parser("ui", help="scan (unless --no-scan) and open the local web app")
    p_ui.add_argument("--port", type=int, default=7345)
    p_ui.add_argument("--no-browser", action="store_true")
    p_ui.add_argument("--no-scan", action="store_true")
    p_ui.add_argument("--narrate", action="store_true")
    _add_common(p_ui)
    p_ui.set_defaults(func=_cmd_ui)

    p_watch = sub.add_parser("watch", help="keep the twin in sync as the project evolves")
    p_watch.add_argument("--interval", type=float, default=30.0)
    p_watch.add_argument("--iterations", type=int, default=None, help=argparse.SUPPRESS)
    p_watch.add_argument("--narrate", action="store_true")
    _add_common(p_watch)
    p_watch.set_defaults(func=_cmd_watch)

    p_timeline = sub.add_parser("timeline", help="print the story as a timeline in the terminal")
    p_timeline.add_argument("--depth", choices=["era", "episode", "decision"], default="episode")
    p_timeline.add_argument("--since", default=None, help="YYYY-MM-DD")
    p_timeline.add_argument("--path-prefix", default=None, help="only episodes touching this path prefix")
    _add_common(p_timeline)
    p_timeline.set_defaults(func=_cmd_timeline)

    p_ask = sub.add_parser("ask", help="ask a free-form question, answered only from evidence")
    p_ask.add_argument("question", nargs="+")
    _add_common(p_ask)
    p_ask.set_defaults(func=_cmd_ask)

    p_why = sub.add_parser("why", help="alias of ask: why <topic>")
    p_why.add_argument("question", nargs="+")
    _add_common(p_why)
    p_why.set_defaults(func=_cmd_ask)

    p_learn = sub.add_parser("learn", help="generate the chaptered learn course (Markdown)")
    p_learn.add_argument("--out", default=None)
    _add_common(p_learn)
    p_learn.set_defaults(func=_cmd_learn)

    p_report = sub.add_parser("report", help="generate a single-file Markdown report")
    p_report.add_argument("--out", default=None)
    _add_common(p_report)
    p_report.set_defaults(func=_cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except CheraError as exc:
        print(f"chera: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
