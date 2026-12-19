"""Register tdmcp with AI clients (Claude Code, Codex, Antigravity).

`claude_link` keeps its historical module name and single-client signature when called with an
explicit `config`, `runner`, or `finder` (as in existing tests). When called from the TouchDesigner
component with defaults, it connects, disconnects, and reports across all detected AI clients.
"""

from . import ai_clients

NAME = ai_clients.NAME
POSIX_DIRS = ai_clients.POSIX_DIRS
WINDOWS_DIRS = ai_clients.WINDOWS_DIRS
TIMEOUT = ai_clients.TIMEOUT
SKILL = ai_clients.SKILL
ORDER = ai_clients.ORDER
CLIENTS = ai_clients.CLIENTS

url_for = ai_clients.url_for
search_dirs = ai_clients.search_dirs
run_cli = ai_clients.run_cli
install_skill = ai_clients.install_skill
connect_client = ai_clients.connect_client
disconnect_client = ai_clients.disconnect_client
describe_client = ai_clients.describe_client
status_rows = ai_clients.status_rows


def find_claude():
    return ai_clients.find_cli("claude")


def config_path():
    return ai_clients.claude_config_path()


def registered(config=None):
    """The URL tdmcp is registered with in Claude Code, or None."""
    return ai_clients.registered("claude", config=config)


def connect(port, runner=None, finder=None, config=None, repo=None, home=None):
    if config is not None or runner is not None or finder is not None:
        return ai_clients.connect_client(
            "claude", port, runner=runner, finder=finder, config=config, repo=repo, home=home
        )
    return ai_clients.connect_all(port, repo=repo, home=home)


def disconnect(runner=None, finder=None, config=None, home=None):
    if config is not None or runner is not None or finder is not None:
        return ai_clients.disconnect_client("claude", runner=runner, finder=finder, config=config, home=home)
    return ai_clients.disconnect_all(home=home)


def describe(port, config=None, home=None):
    """One line for the component's status parameter and the frog tooltip."""
    if config is not None:
        return ai_clients.describe_client("claude", port, config=config, home=home)
    return ai_clients.describe_all(port, home=home)
