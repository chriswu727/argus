"""MCP process entry point and compatibility imports for Python integrations."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from argus import __version__
from argus.application.operations import OPERATIONS
from argus.bootstrap import create_runtime
from argus.entrypoints.mcp.catalog import (
    _CLOSED_WORLD_TOOL_NAMES as _CLOSED_WORLD_TOOL_NAMES,
)
from argus.entrypoints.mcp.catalog import (
    _DESTRUCTIVE_TOOL_NAMES as _DESTRUCTIVE_TOOL_NAMES,
)
from argus.entrypoints.mcp.catalog import (
    _READ_ONLY_TOOL_NAMES as _READ_ONLY_TOOL_NAMES,
)
from argus.entrypoints.mcp.catalog import (
    _SCREEN_TOOL_NAMES as _SCREEN_TOOL_NAMES,
)
from argus.entrypoints.mcp.catalog import (
    _TOOL_TITLES as _TOOL_TITLES,
)
from argus.entrypoints.mcp.catalog import (
    _WEB_TOOL_NAMES as _WEB_TOOL_NAMES,
)
from argus.entrypoints.mcp.catalog import PROFILE_ALIASES, PROFILES
from argus.entrypoints.mcp.server import bind_operation, create_server, resolve_profile, tool_names
from argus.settings import Settings

runtime = create_runtime(Settings())
mcp = create_server(runtime, "full")


def __getattr__(name):
    if name in OPERATIONS:
        return bind_operation(runtime, OPERATIONS[name])
    from argus import _compat

    if hasattr(_compat, name):
        return getattr(_compat, name)
    if name == "Reporter":
        from argus.adapters.reporting.reporter import Reporter

        return Reporter
    raise AttributeError(name)


def _argus_version() -> str:
    return __version__


def _apply_tool_profile(profile: str) -> tuple[int, int]:
    allowed = tool_names(profile)
    for name in set(OPERATIONS) - allowed:
        mcp.remove_tool(name)
    return len(OPERATIONS), len(allowed)


async def _open_live(started: asyncio.Event, url: str) -> None:
    import webbrowser

    await started.wait()
    try:
        if await asyncio.to_thread(webbrowser.open, url, new=2, autoraise=False):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"Argus Live (private): {url}", file=sys.stderr)


async def serve(settings: Settings, profile: str) -> None:
    instance = create_runtime(settings)
    server = create_server(instance, profile)
    monitor = None
    live = None
    opener = None
    try:
        if settings.live_port is not None and instance.live:
            from argus.adapters.live import LiveServer

            live = LiveServer(instance, settings.live_port)
            await live.start()
            if settings.live_open:
                opener = asyncio.create_task(_open_live(instance.live.started, live.url))
            else:
                print(f"Argus Live (private): {live.url}", file=sys.stderr)
        if settings.monitor_port is not None:
            from argus.adapters.monitoring import Monitor

            monitor = Monitor(instance, settings.monitor_port)
            await monitor.start()
            print(f"Argus monitor: {monitor.url}", file=sys.stderr)
        await server.run_stdio_async()
    finally:
        if opener:
            opener.cancel()
            await asyncio.gather(opener, return_exceptions=True)
        if live:
            await live.stop()
        await instance.shutdown()
        if monitor:
            await monitor.stop()


def main() -> None:
    import os

    import pyvips

    # Do not retain screenshot pixels in the process-wide cache across MCP sessions.
    pyvips.cache_set_max(0)
    parser = argparse.ArgumentParser(
        description="Local MCP server for the Argus testing plugin for Claude Code and Codex."
    )
    parser.add_argument("--version", "-V", action="version", version=f"argus-testing {__version__}")
    parser.add_argument("--doctor", action="store_true")
    parser.add_argument("--unsafe", action="store_true", default=None)
    profiles = (*PROFILES, *PROFILE_ALIASES)
    parser.add_argument(
        "--tool-profile",
        choices=profiles,
        default=os.environ.get("ARGUS_TOOL_PROFILE") or "web",
    )
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument(
        "--live",
        action="store_true",
        default=None,
        help="Open a private local Live page on the first test, including Computer Use tools",
    )
    parser.add_argument(
        "--live-port",
        type=int,
        help="Enable Live without auto-open and print a private URL (0 chooses a free port)",
    )
    parser.add_argument("--response-mode", choices=("compatible", "compact", "delta"))
    parser.add_argument(
        "--monitor-port", type=int, help="Enable local monitoring; 0 chooses a free port"
    )
    args = parser.parse_args()
    # argparse checks choices only for values given on the command line, not defaults.
    if args.tool_profile not in profiles:
        parser.error(
            f"ARGUS_TOOL_PROFILE={args.tool_profile!r} is not a tool profile "
            f"(choose from {', '.join(profiles)})"
        )
    if args.doctor:
        from argus.doctor import main as doctor

        sys.exit(doctor(resolve_profile(args.tool_profile)))
    try:
        settings = Settings.from_env(
            monitor_port=args.monitor_port,
            live_port=args.live_port,
            live_open=args.live,
            unsafe_eval=args.unsafe,
            response_mode=args.response_mode,
        )
    except ValueError as exc:
        parser.error(str(exc))
    if args.list_tools:
        names = sorted(tool_names(args.tool_profile, live=settings.live_port is not None))
        resolved = resolve_profile(args.tool_profile)
        alias = f"; legacy name {args.tool_profile!r}" if resolved != args.tool_profile else ""
        print(f"Argus tool profile: {resolved} ({len(names)} tools{alias})")
        print("\n".join(names))
        return
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    from argus.adapters.logging import configure_logging

    configure_logging()
    try:
        asyncio.run(serve(settings, args.tool_profile))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
