from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "scripts" / "preview_plugins.py"
LIVE_TOOLS = {
    "start_computer_use",
    "computer_use_step",
    "live_checkpoint",
    "start_session",
    "record_test_suite",
}


@pytest.fixture(scope="module", params=["checkout", "wheel"])
def wheel(request, tmp_path_factory):
    if request.param == "checkout":
        return None
    dist = tmp_path_factory.mktemp("dist")
    subprocess.run(["uv", "build", "--wheel", "--out-dir", dist, ROOT], cwd=dist, check=True)
    (built,) = dist.glob("*.whl")
    return built


@pytest.fixture
def preview(tmp_path, wheel):
    output = tmp_path / "Live plugins"
    args = ["--wheel", wheel] if wheel else []
    subprocess.run([sys.executable, GENERATOR, output.name, *args], cwd=tmp_path, check=True)
    if wheel:
        return output.rename(tmp_path / "Relocated plugins")
    return output


def test_preview_rejects_invalid_wheel_before_creating_output(tmp_path):
    wheel = tmp_path / "argus_testing-0.1-py3-none-any.whl"
    wheel.write_text("not a wheel")
    output = tmp_path / "preview"
    result = subprocess.run(
        [sys.executable, GENERATOR, output, "--wheel", wheel], capture_output=True, text=True
    )
    assert result.returncode and "Argus wheel" in result.stderr
    assert not output.exists()


def test_preview_never_overwrites_existing_files(preview):
    path = preview / "claude/.mcp.json"
    path.write_text("user settings")
    result = subprocess.run([sys.executable, GENERATOR, preview], capture_output=True, text=True)
    assert result.returncode and "already exists" in result.stderr
    assert path.read_text() == "user settings"


@pytest.mark.parametrize("host", ["claude", "codex"])
async def test_installed_preview_runs_live(
    host, preview, tmp_path, wheel, live_environment, exercise_live
):
    claude = host == "claude"
    market = preview / (".claude-plugin" if claude else ".agents/plugins") / "marketplace.json"
    catalog = json.loads(market.read_text())
    (entry,) = catalog["plugins"]
    source = entry["source"] if claude else entry["source"]["path"]
    bundle = preview / source
    assert bundle == preview / host
    manifest = bundle / (".claude-plugin/plugin.json" if claude else "plugin.json")
    assert (
        json.loads(manifest.read_text())["name"] == entry["name"] == catalog["name"] == "argus-live"
    )
    config = json.loads((bundle / (".mcp.json" if claude else "mcp.json")).read_text())
    server = config["mcpServers"]["argus-live"]
    command = [server["command"], *server["args"]]
    assert "--live" in command and "--isolated" in command
    launcher = shlex.join(command[: command.index("argus-mcp")])
    skill = (bundle / "skills" / ("test" if claude else "argus-live-test") / "SKILL.md").read_text()
    assert f"provider `{host}`" in skill and "live_checkpoint" in skill
    if wheel:
        assert (bundle / wheel.name).read_bytes() == wheel.read_bytes()
        for path in (ROOT, wheel.parent, tmp_path):
            assert str(path) not in str(config) and str(path) not in skill
        root = "${CLAUDE_PLUGIN_ROOT}" if claude else "."
        assert command[command.index("--with") + 1] == f"{root}/{wheel.name}"
        if claude:
            launcher = launcher.replace("'", '"')
            command = [arg.replace(root, str(bundle)) for arg in command]
        else:
            assert "from the installed plugin root" in skill
    else:
        assert command[command.index("--with-editable") + 1] == str(ROOT)
    assert f"{launcher} python -m playwright install chromium" in skill
    if claude:
        assert "mcp__plugin_argus-live_argus-live__" in skill
        icon = ".claude-plugin/icon.png"
        assert (bundle / icon).read_bytes() == (ROOT / "plugins/claude" / icon).read_bytes()
    else:
        assert "name: argus-live-test\n" in skill
        assert f"{launcher} argus-mcp --doctor" in skill

    # The tested application's uv configuration must not affect the plugin environment.
    (tmp_path / "uv.toml").write_text("invalid = [")
    cwd = server.get("cwd", str(tmp_path)).replace("${PLUGIN_ROOT}", str(bundle))
    listed = subprocess.run(
        [*command, "--list-tools"], cwd=cwd, capture_output=True, text=True, check=True
    )
    assert LIVE_TOOLS <= set(listed.stdout.splitlines())
    params = StdioServerParameters(
        command=server["command"],
        args=command[1:],
        cwd=cwd,
        env={
            **{k: v for k, v in os.environ.items() if k.startswith("UV_") or k.endswith("_PROXY")},
            **live_environment,
        },
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        assert LIVE_TOOLS <= {tool.name for tool in (await client.list_tools()).tools}
        await exercise_live(client, host)
