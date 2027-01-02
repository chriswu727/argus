import base64
import json
import re
import tomllib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]


def test_release_metadata_stays_in_sync():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    server = json.loads((ROOT / "server.json").read_text())
    glama = json.loads((ROOT / "glama.json").read_text())
    version = project["project"]["version"]

    assert project["project"]["requires-python"] == ">=3.11"
    dependencies = project["project"]["dependencies"]
    assert "pyvips>=3.2.0,<4" in dependencies
    assert "pyvips-binary>=8.18.8,<9" in dependencies
    assert not any(package.lower().startswith("pillow") for package in dependencies)
    assert "filelock>=4.2.4,<5" in project["project"]["dependencies"]

    assert server["name"] == "io.github.chriswu727/argus"
    assert server["version"] == version
    assert server["packages"][0]["identifier"] == project["project"]["name"]
    assert server["packages"][0]["version"] == version
    assert project["project"]["scripts"]["argus-testing"] == "argus.mcp_server:main"
    assert project["project"]["urls"]["Homepage"] == server["websiteUrl"]
    identity = "testing plugin for claude code and codex"
    readme = (ROOT / "README.md").read_text()
    for description in (project["project"]["description"], server["description"], readme):
        assert all(term in description.lower() for term in (identity, "bugs", "evidence"))
    assert "playwright" in project["project"]["description"].lower()
    assert identity in server["title"].lower()
    assert len(server["description"]) <= 100
    assert "MCP" in server["description"]
    assert f"mcp-name: {server['name']}" in readme
    assert "chriswu727" in glama["maintainers"]
    from argus import __version__
    from argus.bootstrap import create_runtime
    from argus.entrypoints.mcp.server import create_server

    assert __version__ == version
    assert (
        create_server(create_runtime())._mcp_server.create_initialization_options().server_version
        == version
    )


def test_usage_reference_covers_every_public_tool_profile():
    from argus.entrypoints.mcp.server import tool_names
    from argus.mcp_server import mcp

    readme = (ROOT / "docs/usage.md").read_text()
    documented_tools = set(re.findall(r"`([a-z][a-z0-9_]*)`", readme))
    full_tools = set(mcp._tool_manager._tools)

    assert full_tools <= documented_tools
    live = tool_names("web", live=True)
    assert live <= documented_tools
    assert f"of {len(live)} tools" in readme
    for profile in ("web", "advanced", "screen", "full"):
        assert re.search(rf"\| `{profile}` \| {len(tool_names(profile))} \|", readme), profile
    assert "uvx --from argus-testing argus-mcp" in readme


def test_plugin_installation_and_live_are_consistent_across_guides():
    for name in ("README.md", "llms-install.md", "docs/usage.md"):
        guide = " ".join((ROOT / name).read_text().split())
        assert "testing plugin for Claude Code and Codex" in guide
        for host, command in (("claude", "install"), ("codex", "add")):
            assert f"{host} plugin marketplace add chriswu727/argus" in guide
            assert f"{host} plugin {command} argus-testing@argus" in guide
        assert "ARGUS_LIVE_AUTO_OPEN=0" in guide and "Argus Live" in guide
        assert "Computer Use" in guide and "Jira" in guide
        assert "/argus-testing:test" in guide and "argus-test" in guide


def test_release_documentation_is_current_and_english():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    version = project["project"]["version"]
    readme = (ROOT / "README.md").read_text()
    usage = (ROOT / "docs/usage.md").read_text()
    assert f"**{version}**" in readme
    agent_install = (ROOT / "llms-install.md").read_text()
    assert f"The current release is {version}." in agent_install
    assert f"argus-testing=={version}" in agent_install
    assert f"## {version} - " in (ROOT / "CHANGELOG.md").read_text()
    overhead = json.loads((ROOT / "examples/response-overhead.json").read_text())
    assert overhead["argus_version"] == version
    assert f"{overhead['aggregate']['reduction_percent']:.2f}%" in usage
    included = project["tool"]["hatch"]["build"]["targets"]["sdist"]["only-include"]
    assert "docs/usage.md" in included
    assert "README.zh-CN.md" not in included
    assert not (ROOT / "README.zh-CN.md").exists()
    assert "docs/usage.md" in readme
    for path in [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md")]:
        assert not re.search(r"[\u3400-\u9fff]", path.read_text()), path.name


def test_client_install_examples_start_the_published_stdio_server():
    readme = (ROOT / "README.md").read_text()
    agent_install = (ROOT / "llms-install.md").read_text()
    example = json.loads((ROOT / "examples" / "mcp-config.json").read_text())
    expected = {"command": "uvx", "args": ["--from", "argus-testing", "argus-mcp"]}

    assert example["mcpServers"]["argus"] == expected
    assert "claude mcp add argus -- uvx --from argus-testing argus-mcp" in readme
    assert "codex mcp add argus -- uvx --from argus-testing argus-mcp" in readme
    assert "claude mcp add argus -- uvx --from argus-testing argus-mcp" in agent_install
    assert "codex mcp add argus -- uvx --from argus-testing argus-mcp" in agent_install
    assert "web` profile with 29 tools" in agent_install

    usage = (ROOT / "docs/usage.md").read_text()
    cursor_url = re.search(r"https://cursor\.com/install-mcp\?name=argus&config=[^)]+", usage)
    assert cursor_url is not None
    encoded = parse_qs(urlparse(cursor_url.group()).query)["config"][0]
    assert json.loads(base64.b64decode(encoded)) == expected


def test_docker_image_installs_only_chromium_dependencies():
    dockerfile = (ROOT / "Dockerfile").read_text()

    assert "playwright install --with-deps chromium" in dockerfile
    assert "playwright install-deps" not in dockerfile


def test_every_mcp_tool_has_display_and_risk_metadata():
    from argus.mcp_server import (
        _DESTRUCTIVE_TOOL_NAMES,
        _READ_ONLY_TOOL_NAMES,
        _TOOL_TITLES,
        mcp,
    )

    assert set(_TOOL_TITLES) == set(mcp._tool_manager._tools)
    for name, tool in mcp._tool_manager._tools.items():
        assert tool.title, name
        assert tool.annotations is not None, name
        assert tool.annotations.readOnlyHint is (name in _READ_ONLY_TOOL_NAMES), name
        assert tool.annotations.destructiveHint is (name in _DESTRUCTIVE_TOOL_NAMES), name
        assert tool.annotations.idempotentHint is (name in _READ_ONLY_TOOL_NAMES), name
