import codecs
import json
import os
import secrets
import subprocess
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path
from shlex import quote
from urllib.parse import urlsplit

import click
import requests
import tenacity
import urllib3.exceptions

from dallinger import heroku, registration
from dallinger.command_line.utils import (
    Output,
    get_experiment_files,
    header,
    log,
    require_exp_directory,
    run_pre_launch_checks,
    verify_id,
)
from dallinger.config import get_config
from dallinger.deployment import handle_launch_data
from dallinger.docker import postgres
from dallinger.heroku.tools import HerokuApp, request_headers
from dallinger.utils import (
    abspath_from_egg,
    check_call,
    check_output,
    fill_dashboard_login,
    setup_experiment,
)

HEROKU_YML = abspath_from_egg("dallinger", "dallinger/docker/heroku.yml").read_text()

# The Docker SDK default read timeout (60 s) is too short for large image
# layers on slow connections. This timeout applies to how long the SDK will
# wait for the next chunk of data from the daemon, not the total push duration.
DOCKER_PUSH_TIMEOUT = 180
DOCKER_PUSH_MAX_ATTEMPTS = 2

HEROKU_ADDON_TIMEOUT = 600


@click.group()
@click.pass_context
def docker(ctx):
    """Use docker for local debug and deployment."""
    if ctx.invoked_subcommand == "deploy-image":
        # Heroku builds the image remotely; there is no local Docker work.
        return

    import docker

    try:
        docker.client.from_env()
    except docker.errors.DockerException:
        print("Can't reach the docker damon. Is it running?")
        raise click.Abort


@docker.command()
@click.option("--verbose", is_flag=True, flag_value=True, help="Verbose mode")
@click.option(
    "--bot",
    is_flag=True,
    flag_value=True,
    help="Use bot to complete experiment",
)
@click.option(
    "--proxy",
    default=None,
    help="Alternate port when opening browser windows",
)
@click.option(
    "--no-browsers",
    is_flag=True,
    flag_value=True,
    default=False,
    help="Skip opening browsers",
)
@require_exp_directory
def debug(verbose, bot, proxy, no_browsers=False, exp_config=None):
    """Run the experiment locally using `docker compose`."""
    from dallinger.docker.deployment import DockerDebugDeployment

    debugger = DockerDebugDeployment(
        Output(),
        verbose,
        bot,
        proxy,
        exp_config,
        no_browsers,
        experiment_files=get_experiment_files(),
    )
    log(header, chevrons=False)
    debugger.run()


@docker.command()
def start_services():
    """Starts postgresql and redis services using docker"""
    os.system(
        "docker run --rm -d --name dallinger_redis -p 6379:6379 -v dallinger_redis:/data redis redis-server --appendonly yes --save ''"
    )
    replace_outdated_postgres_container()
    mount = postgres.data_mount_path(postgres.POSTGRES_MAJOR)
    os.system(
        f"docker run --rm -d --name {postgres.LOCAL_POSTGRES_CONTAINER} -p 5432:5432 -e POSTGRES_USER=dallinger -e POSTGRES_PASSWORD=dallinger -e POSTGRES_DB=dallinger -v {postgres.LOCAL_POSTGRES_VOLUME}:{mount} {postgres.POSTGRES_IMAGE} postgres -c jit=off"
    )


def replace_outdated_postgres_container():
    """Stop and remove a local Postgres container that runs a different image.

    Its data stays in its own volume, which the new container doesn't mount.
    Returns the image of the removed container, or None.
    """
    container = postgres.LOCAL_POSTGRES_CONTAINER
    result = subprocess.run(
        [
            "docker",
            "inspect",
            "--format",
            "{{.Config.Image}} {{range .Mounts}}{{.Name}} {{end}}",
            container,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return None
    image, *volumes = result.stdout.split()
    if image == postgres.POSTGRES_IMAGE:
        return None
    kept = ", ".join(volumes) or "its volume"
    print(
        f"Replacing the {container} container, which runs {image}, with "
        f"{postgres.POSTGRES_IMAGE} on the new volume {postgres.LOCAL_POSTGRES_VOLUME}. "
        f"The old data stays in {kept}; remove it with `docker volume rm` once "
        "you no longer need it."
    )
    subprocess.run(["docker", "stop", container], capture_output=True)
    subprocess.run(["docker", "rm", "--force", container], capture_output=True)
    return image


@docker.command()
def stop_services():
    """Stops docker based postgresql and redis services"""
    os.system("docker stop dallinger_redis")
    os.system(f"docker stop {postgres.LOCAL_POSTGRES_CONTAINER}")


@docker.command()
def remove_services_data():
    """Remove redis and postgresql data - restores a pristine environment"""
    # dallinger_postgres is the volume of the PostgreSQL 12 service.
    os.system(
        f"docker volume rm dallinger_redis dallinger_postgres {postgres.LOCAL_POSTGRES_VOLUME}"
    )


@docker.command()
@click.option("--verbose", is_flag=True, flag_value=True, help="Verbose mode")
@click.option("--app", default=None, help="Experiment id")
@require_exp_directory
def sandbox(**kwargs):
    """Deploy app using Heroku to the MTurk Sandbox."""
    return _deploy_in_mode(mode="sandbox", **kwargs)


@docker.command()
@click.option("--verbose", is_flag=True, flag_value=True, help="Verbose mode")
@click.option("--app", default=None, help="Experiment id")
@require_exp_directory
def deploy(**kwargs):
    """Deploy app using Heroku to MTurk."""
    return _deploy_in_mode(mode="live", **kwargs)


@docker.command()
@require_exp_directory
def build():
    """Build a docker image for this experiment."""
    from dallinger.docker.tools import build_image, image_base_name

    config = get_config(load=True)
    base_name = image_base_name(config, Path(os.getcwd()).name)
    _, tmp = setup_experiment(
        log=log,
        debug=True,
        local_checks=False,
        experiment_files=get_experiment_files(),
    )
    build_image(tmp, base_name, Output(), force_build=True)


@docker.command()
@click.option("--use-existing", is_flag=True, default=False)
def push(use_existing: bool, **kwargs) -> str:
    """Build and push the docker image for this experiment."""
    from dallinger.docker.tools import build_image, image_base_name

    config = get_config(load=True)
    base_name = image_base_name(config, None, pushed_by="dallinger docker push")
    app_name = kwargs.get("app_name", None)
    _, tmp = setup_experiment(
        log=log,
        debug=True,
        local_checks=False,
        app=app_name,
        experiment_files=get_experiment_files(),
    )
    image_name_with_tag = build_image(
        tmp,
        base_name,
        Output(),
        force_build=not use_existing,
    )
    return push_image(image_name_with_tag)


def push_image(image_name_with_tag: str) -> str:
    """Push a local image to its registry and return the digest name."""
    from docker import client

    # Over SSH, use the ssh command rather than Paramiko, like build_image().
    docker_client = client.from_env(timeout=DOCKER_PUSH_TIMEOUT, use_ssh_client=True)
    for attempt in tenacity.Retrying(
        retry=tenacity.retry_if_exception_type(
            (
                requests.exceptions.ReadTimeout,
                requests.exceptions.ConnectionError,
                urllib3.exceptions.ReadTimeoutError,
            )
        ),
        stop=tenacity.stop_after_attempt(DOCKER_PUSH_MAX_ATTEMPTS),
        wait=tenacity.wait_fixed(5),
        before_sleep=lambda s: print(
            f"Push attempt {s.attempt_number} failed ({s.outcome.exception()}); "
            f"retrying in {s.next_action.sleep:.0f}s..."
        ),
        reraise=True,
    ):
        with attempt:
            for line in docker_client.images.push(
                image_name_with_tag, stream=True, decode=True
            ):
                if "status" in line:
                    print(line["status"], end="")
                    print(line.get("progress", ""))
                if "error" in line:
                    print(line.get("error", "") + "\n")
                    if "unauthenticated" in line["error"]:
                        registry_name = image_name_with_tag.split("/")[0]
                        for help_line in REGISTRY_UNAUTHORIZED_HELP_TEXTS.get(
                            registry_name, REGISTRY_UNAUTHORIZED_HELP_TEXT
                        ):
                            print(help_line.format(**locals()))
                    if "denied" in line["error"]:
                        print(
                            f"Your current account does not have permission to push to {image_name_with_tag}"
                        )
                    raise click.Abort
                if "aux" in line:
                    print(f"Pushed image: {line['aux']['Digest']}\n")
    pushed_image = docker_client.images.get(image_name_with_tag).attrs["RepoDigests"][0]
    print(f"Image {pushed_image} built and pushed.\n")
    return pushed_image


REGISTRY_UNAUTHORIZED_HELP_TEXTS = {
    "ghcr.io": [
        "You need to login to the github docker registry {registry_name}.",
        "You need to create a PAT (Personal Access Token) here:",
        "https://github.com/settings/tokens/new?scopes=write:packages",
        "and use it to log in with the command",
        "docker login {registry_name}",
    ]
}
REGISTRY_UNAUTHORIZED_HELP_TEXT = [
    "You need to login to the {registry_name} registry with the command:",
    "docker login {registry_name}",
]


@docker.command()
@click.option(
    "--sandbox",
    "mode",
    flag_value="sandbox",
    help="Deploy to MTurk sandbox",
    default=True,
)
@click.option("--live", "mode", flag_value="live", help="Deploy to the real MTurk")
@click.option(
    "--image", "image_name", required=True, help="Name of the Docker image to deploy"
)
@click.option("--config", "-c", "config_options", nargs=2, multiple=True)
def deploy_image(image_name, mode, config_options):
    """Deploy a prebuilt public Docker image to Heroku."""
    if not image_name or any(char.isspace() for char in image_name):
        raise click.BadParameter(
            "Pass a single Docker image reference.", param_hint="--image"
        )

    config = get_config(load=True)
    dallinger_uid = str(uuid.uuid4())
    app_name = "dlgr-" + dallinger_uid.split("-")[0]
    config_dict = {
        "AWS_ACCESS_KEY_ID": config.get("aws_access_key_id"),
        "AWS_SECRET_ACCESS_KEY": config.get("aws_secret_access_key"),
        "AWS_DEFAULT_REGION": config.get("aws_region"),
        "prolific_api_token": config["prolific_api_token"],
        "auto_recruit": config.get("auto_recruit"),
        "smtp_username": config.get("smtp_username"),
        "smtp_password": config.get("smtp_password"),
        "whimsical": config.get("whimsical"),
        "FLASK_SECRET_KEY": secrets.token_urlsafe(16),
        "dashboard_user": config.get("dashboard_user", None),
        "dashboard_password": config.get("dashboard_password", None),
        "mode": mode,
        "DALLINGER_UID": dallinger_uid,
    }
    config_dict.update(config_options)
    config_dict.pop("REDIS_URL", None)  # This is supplied by the Heroku add-on.
    fill_dashboard_login(config_dict)
    auth = (config_dict["dashboard_user"], config_dict["dashboard_password"])

    try:
        token = heroku.auth_token()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise click.ClickException(
            "Install the Heroku CLI and sign in with `heroku login` before deploying."
        ) from exc

    with tempfile.TemporaryDirectory() as repo:
        (Path(repo) / "Dockerfile").write_text(f"FROM {image_name}\n")
        (Path(repo) / "heroku.yml").write_text(HEROKU_YML)
        check_call(["git", "init", "--quiet"], cwd=repo)
        check_call(["git", "add", "Dockerfile", "heroku.yml"], cwd=repo)
        # This generated commit should not require a Git identity or signing key.
        check_call(
            [
                "git",
                "-c",
                "user.name=Dallinger",
                "-c",
                "user.email=dallinger@localhost",
                "commit",
                "--quiet",
                "--no-gpg-sign",
                "-m",
                "Deploy experiment image",
            ],
            cwd=repo,
        )

        print(f"Creating Heroku app in {mode} mode")
        # In a Git repo, apps:create also sets up the remote and Heroku credential helper.
        app = json.loads(
            _heroku_image_cli(
                "apps:create",
                app_name,
                "--stack",
                "container",
                "--json",
                cwd=repo,
                capture=True,
            )
        )
        hostname = urlsplit(app.get("web_url") or "").hostname
        if not hostname:
            raise click.ClickException(
                f"Heroku did not report a web URL for {app_name}."
            )
        app_url = f"https://{hostname}"
        config_dict["HOST"] = hostname
        config_dict.setdefault("CREATOR", app["owner"]["email"])

        print(f"Heroku app {app_name} created. Installing add-ons")
        for plan in (
            f"heroku-postgresql:{config.get('database_size', 'standard-0')}",
            f"heroku-redis:{config.get('redis_size', 'mini')}",
            "papertrail",
        ):
            _heroku_image_cli("addons:create", plan, "--app", app_name)

        print("Waiting for Postgres and Redis to be ready...")
        _wait_for_heroku_addons(app_name, token)

        # Set the experiment config before the first release, when Heroku may
        # automatically start web.
        _heroku_config_vars(
            app_name,
            token,
            values={
                key: str(value)
                for key, value in config_dict.items()
                if value is not None
            },
        )

        print("Pushing code to Heroku...")
        check_call(["git", "push", "heroku", "HEAD:main"], cwd=repo)

    print("Initializing database")
    _heroku_image_cli(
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
    )

    print("Scaling dynos")
    services = ["web", "worker"]
    if config.get("clock_on"):
        services.append("clock")
    dyno_type = config.get("dyno_type", "basic")
    _heroku_image_cli(
        "ps:scale",
        "--app",
        app_name,
        *(
            f"{service}={config.get(f'num_dynos_{service}', 1)}:{dyno_type}"
            for service in services
        ),
    )

    print("Launching the experiment...")
    launch_data = handle_launch_data(
        f"{app_url}/launch",
        print,
        context="heroku",
        auth=auth,
    )
    print(launch_data.get("recruitment_msg"))

    dashboard_user, dashboard_password = auth
    print(
        f"You can login to {app_url}/dashboard using this password {dashboard_password} and the username '{dashboard_user}'"
    )


def _heroku_image_cli(*args, cwd=None, capture=False):
    """Run an official Heroku CLI command for prebuilt-image deployment."""
    runner = check_output if capture else check_call
    try:
        return runner(["heroku", *args], cwd=cwd)
    except subprocess.CalledProcessError as exc:
        raise click.ClickException(
            f"`heroku {args[0]}` failed with exit code {exc.returncode}."
        ) from exc


def _heroku_config_vars(app_name, token, *, values=None):
    """Read or update config without putting credentials in CLI arguments."""
    method = "GET" if values is None else "PATCH"

    def authorize(request):
        # Explicit auth prevents requests from substituting a legacy .netrc login.
        request.headers.update(request_headers(token))
        return request

    try:
        response = requests.request(
            method,
            f"https://api.heroku.com/apps/{app_name}/config-vars",
            auth=authorize,
            json=values,
            timeout=30,
            allow_redirects=False,
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise click.ClickException(
            f"Heroku config vars {method} failed for {app_name}: {exc}"
        ) from exc


def _wait_for_heroku_addons(app_name, token):
    """Wait for usable database and Redis URLs before releasing the image."""
    deadline = time.monotonic() + HEROKU_ADDON_TIMEOUT
    while True:
        config_vars = _heroku_config_vars(app_name, token)
        missing = [
            key for key in ("DATABASE_URL", "REDIS_URL") if not config_vars.get(key)
        ]
        if not missing:
            return
        if time.monotonic() >= deadline:
            raise click.ClickException(
                f"Heroku app {app_name} is still missing {', '.join(missing)} after "
                f"{HEROKU_ADDON_TIMEOUT} seconds. Check its add-on provisioning status."
            )
        time.sleep(5)


def _deploy_in_mode(mode, verbose, app=None):
    if app:
        verify_id(None, None, app)

    log(header, chevrons=False)

    config = get_config(load=True)
    config.extend({"mode": mode, "logfile": "-"})
    _heroku_image_base_name(config)

    run_pre_launch_checks(**locals())

    return deploy_heroku_docker(log=log, verbose=verbose, app=app)


def _heroku_image_base_name(config):
    """Return ``docker_image_base_name``, which Heroku Docker deploys require."""
    from dallinger.docker.tools import image_base_name

    return image_base_name(config, None, pushed_by="dallinger docker deploy/sandbox")


def deploy_heroku_docker(log, verbose=True, app=None, exp_config=None):
    """Deploy the experiment to Heroku as a Docker image pushed to a registry.

    The image is named by the required ``docker_image_base_name``, from
    ``exp_config`` or the config.
    """
    from dallinger.docker.tools import build_image, docker_tag_from_experiment_id

    config = get_config(load=True)
    base_name = _heroku_image_base_name(
        exp_config if (exp_config or {}).get("docker_image_base_name") else config
    )
    heroku_app_id, tmp = setup_experiment(
        log,
        debug=False,
        app=app,
        exp_config=exp_config,
        local_checks=False,
        experiment_files=get_experiment_files(),
    )
    # Register the experiment using all configured registration services.
    if config.get("mode") == "live":
        log("Registering the experiment on configured services...")
        registration.register(heroku_app_id, snapshot=None)

    # Build experiment image. Tag with the launch UID so concurrent deploys
    # cannot share or overwrite one image (the experiment is COPYd in, not mounted).
    image_name = build_image(
        tmp,
        base_name,
        Output(),
        force_build=True,
        image_tag=docker_tag_from_experiment_id(config.get("id")),
    )
    image_name = push_image(image_name)

    # Log in to Heroku if we aren't already.
    log("Making sure that you are logged in to Heroku.")
    heroku.log_in()
    log("Making sure that you are logged in to Heroku container registry.")
    heroku.container_log_in()
    config.set("heroku_auth_token", heroku.auth_token())
    log("", chevrons=False)
    services = ["web", "worker"]
    if config.get("clock_on"):
        services.append("clock")
    for service in services:
        text = f"""FROM {image_name}
        CMD dallinger_heroku_{service}
        """
        (Path(tmp) / f"Dockerfile.{service}").write_text(text)

    # Change to temporary directory.
    cwd = os.getcwd()
    os.chdir(tmp)

    out = None if verbose else open(os.devnull, "w")
    team = config.get("heroku_team", None)
    region = config.get("heroku_region", None)
    heroku_app = HerokuApp(
        dallinger_uid=heroku_app_id, output=out, team=team, region=region
    )
    heroku_app.bootstrap(buildpack=None)

    # Set up add-ons and AWS environment variables.
    database_size = config.get("database_size")
    redis_size = config.get("redis_size")
    addons = [
        "heroku-postgresql:{}".format(quote(database_size)),
        "heroku-redis:{}".format(quote(redis_size)),
        "papertrail",
    ]
    if config.get("sentry"):
        addons.append("sentry")

    for name in addons:
        heroku_app.addon(name)
    addons_t0 = datetime.now().astimezone().replace(microsecond=0)

    heroku_config = {
        "AWS_ACCESS_KEY_ID": config["aws_access_key_id"],
        "AWS_SECRET_ACCESS_KEY": config["aws_secret_access_key"],
        "AWS_DEFAULT_REGION": config["aws_region"],
        "prolific_api_token": config["prolific_api_token"],
        "auto_recruit": config["auto_recruit"],
        "smtp_username": config["smtp_username"],
        "smtp_password": config["smtp_password"],
        "whimsical": config["whimsical"],
        "dashboard_user": config["dashboard_user"],
        "dashboard_password": config["dashboard_password"],
        "FLASK_SECRET_KEY": codecs.encode(os.urandom(16), "hex").decode("ascii"),
        "docker_image_name": image_name,
    }

    # Set up the preferred class as an environment variable, if one is set
    # This is needed before the config is parsed, but we also store it in the
    # config to make things easier for recording into bundles.
    preferred_class = config.get("EXPERIMENT_CLASS_NAME", None)
    if preferred_class:
        heroku_config["EXPERIMENT_CLASS_NAME"] = preferred_class

    heroku_app.set_multiple(**heroku_config)

    # While the addons start up we push the containers
    heroku_app.push_containers()
    heroku_app.release_containers()

    log("Scaling up the dynos...")
    default_size = config.get("dyno_type")
    for service in services:
        size = config.get("dyno_type_" + service, default_size)
        qty = config.get("num_dynos_" + service, 1)
        heroku_app.scale_up_dyno(service, qty, size)

    log("Waiting for addons to be ready...")
    ready = False
    addons_text = previous_addons_text = ""
    while not ready:
        addons_text = heroku_app._result(heroku_addons_cmd(heroku_app.name)).strip()
        # Move up over the previous addons list and total time, plus the line
        # that this log() call's newline adds.
        shown = len(previous_addons_text.split("\n")) + 1 if previous_addons_text else 0
        log("\033[F" * (shown + 1), chevrons=False)
        log(addons_text, chevrons=False)
        log(
            f"Total time waiting for addons to be ready: {datetime.now().astimezone().replace(microsecond=0) - addons_t0}",
            chevrons=False,
        )
        previous_addons_text = addons_text
        if "creating" not in addons_text:
            ready = True
        else:
            time.sleep(2)

    # Launch the experiment.
    log("Launching the experiment on the remote server and starting recruitment...")
    launch_url = "{}/launch".format(heroku_app.url)
    log("Calling {}".format(launch_url), chevrons=False)
    launch_data = handle_launch_data(
        launch_url, error=log, context="heroku", app_id=heroku_app_id
    )
    result = {
        "app_name": heroku_app.name,
        "app_home": heroku_app.url,
        "dashboard_url": "{}/dashboard/".format(heroku_app.url),
        "recruitment_msg": launch_data.get("recruitment_msg", None),
    }

    log("Experiment details:")
    log("App home: {}".format(result["app_home"]), chevrons=False)
    log("Dashboard URL: {}".format(result["dashboard_url"]), chevrons=False)
    log("Dashboard user: {}".format(config.get("dashboard_user")), chevrons=False)
    log(
        "Dashboard password: {}".format(config.get("dashboard_password")),
        chevrons=False,
    )

    log("Recruiter info:")
    log(result["recruitment_msg"], chevrons=False)

    # Return to the branch whence we came.
    os.chdir(cwd)

    log(
        "Completed Heroku deployment of experiment ID {} using app ID {}.".format(
            config.get("id"), heroku_app_id
        )
    )

    result = {
        "app_name": heroku_app.name,
        "app_home": heroku_app.url,
        "dashboard_user": config["dashboard_user"],
        "dashboard_password": config["dashboard_password"],
        "dashboard_url": "{}/dashboard/".format(heroku_app.url),
        # "recruitment_msg": launch_data.get("recruitment_msg", None),
    }
    return result


def heroku_addons_cmd(app_name):
    """Return a list suitable for invoking `heroku addons` that (if possible)
    has colorful output.

    If the `script` binary is available, use it to run the heroku CLI, so that
    it detects a terminal and emits colorful output.
    """
    return script_command(["heroku", "addons", "-a", app_name])


def script_command(cmd):
    return cmd


def script_command_linux(cmd):
    return ["script", "-O", "/dev/null", "-q", "--command", " ".join(cmd)]


def script_command_mac(cmd):
    return ["script", "-q", "/dev/null"] + cmd


try:
    output = subprocess.check_output(
        ["script", "--help"],
        stderr=subprocess.PIPE,
        stdin=None,
        timeout=0.1,
    ).strip()
    if output.startswith(b"Usage:\n"):
        script_command = script_command_linux  # noqa
    if output.startswith(b"script: illegal option"):
        script_command = script_command_mac  # noqa
except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
    pass
