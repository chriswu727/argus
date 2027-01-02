"""Build local Claude and Codex plugins for Argus Live from this checkout or a wheel."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "argus-live"
DESCRIPTION = (
    "Review project tests, browser automation and Computer Use in Argus Live. "
    "Pause, pin feedback and draft Jira issues."
)
LAUNCHER = [
    "uv",
    "run",
    "--isolated",
    "--no-project",
    "--no-config",
    "--python",
    "3.12",
]


def live_wheel(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_file() or not re.fullmatch(
        r"argus_testing-[\w.+!]+-py3-none-any\.whl", path.name
    ):
        raise argparse.ArgumentTypeError("Expected a local argus_testing-*-py3-none-any.whl file.")
    try:
        with zipfile.ZipFile(path) as archive:
            archive.getinfo("argus/application/computer_use.py")
            archive.getinfo("argus/adapters/assets/live.html")
    except (KeyError, OSError, zipfile.BadZipFile) as exc:
        raise argparse.ArgumentTypeError("Expected an Argus wheel with Live support.") from exc
    return path


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def build_plugin(output: Path, host: str, wheel: Path | None = None) -> None:
    source = ROOT / "plugins" / host
    bundle = output / host
    claude = host == "claude"
    manifest_path = ".claude-plugin/plugin.json" if claude else "plugin.json"
    config_path = ".mcp.json" if claude else "mcp.json"
    market_path = (
        ".claude-plugin/marketplace.json" if claude else ".agents/plugins/marketplace.json"
    )
    manifest = json.loads((source / manifest_path).read_text(encoding="utf-8"))
    market = json.loads((ROOT / market_path).read_text(encoding="utf-8"))
    config = json.loads((source / config_path).read_text(encoding="utf-8"))
    market["name"] = manifest["name"] = NAME
    manifest["description"] = DESCRIPTION
    manifest["keywords"].extend(["computer-use", "live-review"])
    (entry,) = market["plugins"]
    entry["name"] = NAME
    if claude:
        entry["source"] = "./claude"
        entry["description"] = DESCRIPTION
        market["metadata"]["description"] = "Local preview of Argus Live"
    else:
        entry["source"]["path"] = "./codex"
        market["interface"]["displayName"] = "Argus Live"
        interface = manifest["extensions"]["com.openai"]["interface"]
        interface["displayName"] = "Argus Live"
        interface["shortDescription"] = "Watch, pause and annotate a test as it runs."
        interface["defaultPrompt"] = [
            "Run the project tests and check user journeys in Argus Live. Summarize failures and gaps.",
            "Use Computer Use to walk through checkout in Argus Live. Stop before placing an order.",
        ]
    if wheel:
        root = "${CLAUDE_PLUGIN_ROOT}" if claude else "."
        launcher = [*LAUNCHER, "--with", f"{root}/{wheel.name}"]
    else:
        launcher = [*LAUNCHER, "--with-editable", str(ROOT)]
    server = config["mcpServers"].pop("argus")
    server["args"] = [*launcher[1:], "argus-mcp", "--tool-profile", "web", "--live"]
    config["mcpServers"][NAME] = server
    write_json(output / market_path, market)
    write_json(bundle / manifest_path, manifest)
    write_json(bundle / config_path, config)
    if wheel:
        shutil.copyfile(wheel, bundle / wheel.name)
    if claude:
        icon = ".claude-plugin/icon.png"
        shutil.copyfile(source / icon, bundle / icon)

    skill = source / "skills" / ("test" if claude else "argus-test") / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    text = text.replace("mcp__plugin_argus-testing_argus__", f"mcp__plugin_{NAME}_{NAME}__")
    # Browser installation and diagnostics must use the same runtime as the preview.
    setup = shlex.join(launcher)
    if wheel and claude:
        setup = f'{shlex.join(launcher[:-1])} "{launcher[-1]}"'
    elif wheel:
        text = text.replace(
            "## 2. Start\n",
            "## 2. Start\n\nRun the uv commands below from the installed plugin root, "
            "two directories above this skill's directory.\n",
        )
    text = re.sub(
        r"\buvx? [^\n`]+(?= (?:python -m playwright install chromium|argus-mcp --doctor))",
        lambda _: setup,
        text,
    )
    if not claude:
        text = text.replace("name: argus-test\n", "name: argus-live-test\n", 1)
    target = bundle / "skills" / ("test" if claude else "argus-live-test") / "SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the local marketplaces")
    parser.add_argument(
        "--wheel", type=live_wheel, help="Bundle this local Argus wheel for portability"
    )
    args = parser.parse_args()
    output = args.output.expanduser().absolute()
    try:
        output.mkdir(mode=0o700, parents=True)
    except FileExistsError:
        parser.error(f"{output} already exists. Choose a new directory.")
    for host in ("claude", "codex"):
        build_plugin(output, host, args.wheel)
    location = str(output) if args.wheel else f"{ROOT} and {output}"
    print(f"Keep {location} in place. Choose one host and run its commands.")
    print(f"\nclaude plugin marketplace add {shlex.quote(str(output))}")
    print(f"claude plugin install {NAME}@{NAME}\n")
    print(f"codex plugin marketplace add {shlex.quote(str(output))}")
    print(f"codex plugin add {NAME}@{NAME}")


if __name__ == "__main__":
    main()
