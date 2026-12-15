import base64
import json
import re
import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest
import requests
from click.testing import CliRunner


@pytest.mark.parametrize(
    "mode,failure",
    [("sandbox", None), ("live", None), ("live", "add-ons"), ("live", "initdb")],
)
def test_deploy_prebuilt_image(tmp_path, monkeypatch, mode, failure):
    """Run the CLI with real Git and simulated Heroku CLI and HTTP responses."""
    module = import_module("dallinger.command_line.docker")
    image = "ghcr.io/example/study@sha256:" + "a" * 64
    app_url = "https://study-123.herokuapp.com"
    password = "quotes' and spaces"
    config = {
        "auto_recruit": False,
        "prolific_api_token": None,
        "database_size": "essential-0",
        "redis_size": "mini",
        "clock_on": mode == "live",
        "num_dynos_worker": 2,
    }
    monkeypatch.setattr(module, "get_config", lambda **kwargs: config)
    monkeypatch.setattr(module.heroku, "auth_token", lambda: "cli-token")
    # Heroku builds the image remotely; this command must work without the SDK.
    monkeypatch.setitem(sys.modules, "docker", None)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    remote = tmp_path / "heroku.git"
    subprocess.check_call(["git", "init", "--bare", "--quiet", remote])

    commands = []
    requests_seen = []
    app_name = repo = None

    def create_app(command, cwd):
        nonlocal app_name, repo
        app_name = command[2]
        repo = Path(cwd)
        assert re.fullmatch(r"dlgr-[0-9a-f]{8}", app_name)
        assert command == [
            "heroku",
            "apps:create",
            app_name,
            "--stack",
            "container",
            "--json",
        ]
        subprocess.check_call(["git", "remote", "add", "heroku", remote], cwd=cwd)
        return json.dumps(
            {
                "web_url": "http://study-123.herokuapp.com/",
                "owner": {"email": "test@example.com"},
            }
        )

    def run(command, cwd):
        if command[0] == "git":
            if command[1] == "push":
                assert requests_seen == ["GET", "GET", "PATCH"]
            return subprocess.check_call(command, cwd=cwd)
        commands.append(command[1:])
        if command[1] == "run" and failure == "initdb":
            raise subprocess.CalledProcessError(1, command)

    def respond(session, request, **kwargs):
        requests_seen.append(request.method)
        if request.url == f"{app_url}/launch":
            assert commands[-1][0] == "ps:scale"
            assert request.method == "POST"
            expected_auth = base64.b64encode(f"admin:{password}".encode()).decode()
            assert request.headers["Authorization"] == f"Basic {expected_auth}"
            data = {"recruitment_msg": "Recruitment started"}
        else:
            assert request.url == f"https://api.heroku.com/apps/{app_name}/config-vars"
            assert request.headers["Authorization"] == "Bearer cli-token"
            assert kwargs["timeout"] == 30
            data = {"DATABASE_URL": "postgres://example/db"}
            if request.method == "PATCH":
                values = json.loads(request.body)
                assert values["HOST"] == "study-123.herokuapp.com"
                assert values["CREATOR"] == "test@example.com"
                assert values["auto_recruit"] == "False"
                assert values["dashboard_password"] == password
                assert values["mode"] == mode
                assert values["recruiter"] == "hotair"
                assert not (
                    {"REDIS_URL", "DATABASE_URL", "prolific_api_token"} & values.keys()
                )
            elif failure != "add-ons" and requests_seen.count("GET") == 2:
                data["REDIS_URL"] = "rediss://example/0"
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(data).encode()
        return response

    monkeypatch.setattr(module, "check_output", create_app)
    monkeypatch.setattr(module, "check_call", run)
    monkeypatch.setattr(requests.Session, "send", respond)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    if failure == "add-ons":
        monkeypatch.setattr(module, "HEROKU_ADDON_TIMEOUT", 0)

    result = CliRunner().invoke(
        module.docker,
        [
            "deploy-image",
            "--image",
            image,
            *([] if mode == "sandbox" else ["--live"]),
            "-c",
            "recruiter",
            "hotair",
            "-c",
            "dashboard_password",
            password,
            "-c",
            "REDIS_URL",
            "redis://ignored",
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == (0 if failure is None else 1), result.output
    assert repo is not None and not repo.exists()
    assert commands[:3] == [
        ["addons:create", plan, "--app", app_name]
        for plan in ("heroku-postgresql:essential-0", "heroku-redis:mini", "papertrail")
    ]

    if failure == "add-ons":
        assert "still missing REDIS_URL" in result.output
        assert len(commands) == 3
    else:
        assert (
            subprocess.check_output(
                ["git", "-C", remote, "show", "main:Dockerfile"], text=True
            )
            == f"FROM {image}\n"
        )
        assert commands[3] == [
            "run",
            "--app",
            app_name,
            "--no-tty",
            "--exit-code",
            "--",
            "dallinger-housekeeper",
            "initdb",
            "--no-drop",
            "true",
        ]
        if failure == "initdb":
            assert "`heroku run` failed" in result.output
            assert len(commands) == 4
        else:
            assert commands[4] == [
                "ps:scale",
                "--app",
                app_name,
                "web=1:basic",
                "worker=2:basic",
                *(["clock=1:basic"] if mode == "live" else []),
            ]
            assert "Recruitment started" in result.output
    assert ("POST" in requests_seen) == (failure is None)
