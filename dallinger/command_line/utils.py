import inspect
import os
import platform
import re
import sys
import tempfile
from contextlib import redirect_stdout
from functools import wraps
from io import StringIO
from pathlib import Path

import click
from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from dallinger.config import get_config, initialize_experiment_package
from dallinger.constraints import _get_requested_python_version
from dallinger.deployment_plan import DeploymentPlanError, DeploymentPolicyError
from dallinger.utils import ExperimentFileSource
from dallinger.version import __version__

header = r"""
    ____        ____
   / __ \____ _/ / (_)___  ____ ____  _____
  / / / / __ `/ / / / __ \/ __ `/ _ \/ ___/
 / /_/ / /_/ / / / / / / / /_/ /  __/ /
/_____/\__,_/_/_/_/_/ /_/\__, /\___/_/
                        /____/
                                 {:>8}

                Laboratory automation for
       the behavioral and social sciences.
""".format("v" + __version__)


def log(msg, chevrons=True, verbose=True, **kw):
    """Print a message to stdout, as one plain line.

    Parameters
    ----------
    msg : str
        The message.
    chevrons : bool
        Ignored; kept so that existing callers keep working. Messages used
        to start with a blank line and ``❯❯``.
    verbose : bool
        Print nothing if False.
    **kw
        Passed to :func:`click.echo`.
    """
    if verbose:
        click.echo(msg, **kw)


def error(msg, chevrons=True, verbose=True):
    """Print a message to stderr in red, as one plain line.

    ``chevrons`` is ignored, as for :func:`log`.
    """
    if verbose:
        click.secho(msg, err=True, fg="red")


class Output:
    """Utility Output class used by click CLI commands"""

    def __init__(self, log=log, error=error, blather=None):
        self.log = log
        self.error = error
        if blather is None:
            blather = sys.stdout.write
        self.blather = blather


def render_rich_table(rows, headers=None, box_style=box.SQUARE, show_header=True):
    """Render tabular data to a string using Rich.

    Parameters
    ----------
    rows : Sequence[Sequence[Any]]
        Row values to render. Values may be plain Python objects,
        :class:`rich.text.Text`, or any Rich renderable object.
    headers : Sequence[str] or None, optional
        Column headers. If omitted and ``rows`` is non-empty, the table is
        rendered without a header row.
    box_style : rich.box.Box, optional
        Rich box style used to draw table borders.
    show_header : bool, optional
        Whether to render the header row. This is automatically disabled when
        ``headers`` is not provided.

    Returns
    -------
    str
        Rendered table text. ANSI color is only included in interactive
        terminals (unless ``NO_COLOR`` is set).
    """
    if headers is None:
        headers = []
    if not headers and rows:
        headers = ["" for _ in rows[0]]
        show_header = False

    table = Table(box=box_style, show_header=show_header)
    for header in headers:
        table.add_column(str(header))
    for row in rows:
        normalized_cells = []
        for value in row:
            if value is None:
                normalized_cells.append(Text(""))
            elif isinstance(value, Text):
                normalized_cells.append(value)
            elif hasattr(value, "__rich_console__"):
                normalized_cells.append(value)
            else:
                normalized_cells.append(Text(str(value)))
        table.add_row(*normalized_cells)

    buffer = StringIO()
    is_interactive = sys.stdout.isatty() and os.environ.get("TERM", "") != "dumb"
    use_color = is_interactive and "NO_COLOR" not in os.environ
    Console(
        file=buffer,
        force_terminal=is_interactive,
        color_system="standard" if use_color else None,
        no_color=not use_color,
    ).print(table)
    return buffer.getvalue().rstrip("\n")


def get_server_pem_path() -> Path:
    """Return the expanded Path to the configured server PEM file
    (server_pem in config).

    Raises FileNotFoundError with a helpful message if the config key is missing
    or the file does not exist.
    """
    config = get_config(load=True)
    path_string: str = str(config.get("server_pem", "") or "")
    if not path_string:
        raise FileNotFoundError(
            "You have not configured the server_pem config variable!\n"
            "Set it in your experiment's config.txt or ~/.dallingerconfig, for example:\n"
            "server_pem = ~/.ssh/your-key.pem"
        )
    pem_path = Path(path_string).expanduser()
    if not pem_path.is_file():
        raise FileNotFoundError(
            f"SSH key file not found: {pem_path}\n"
            "Please check that the path in your config file is correct."
        )
    return pem_path


_EXPERIMENT_FILES_META = "dallinger.experiment_files"

_REQUIRED_EXPERIMENT_FILES = ("config.txt", "experiment.py")


def get_experiment_files(root="."):
    """Return the command-scoped experiment files, building them if needed.

    Policy errors become Click usage errors. Repeated calls in the same Click
    command reuse one ``ExperimentFileSource`` when they resolve to the same
    experiment root.
    """
    resolved = os.path.abspath(root)
    ctx = click.get_current_context(silent=True)
    cache = None
    if ctx is not None:
        cache = ctx.meta.setdefault(_EXPERIMENT_FILES_META, {})
        existing = cache.get(resolved)
        if existing is not None:
            return existing
    try:
        source = ExperimentFileSource(resolved)
    except (DeploymentPolicyError, DeploymentPlanError) as error:
        raise click.UsageError(str(error)) from error
    if cache is not None:
        cache[resolved] = source
    return source


def require_exp_directory(f):
    """Decorator to verify that a command is run inside a valid Dallinger
    experiment directory.
    """
    error_one = "The current directory is not a valid Dallinger experiment."
    error_two = "There are problems with the current experiment. Please check with dallinger verify."

    @wraps(f)
    def wrapper(*args, **kwargs):
        try:
            if not verify_package(
                kwargs.get("verbose"), experiment_files=get_experiment_files()
            ):
                raise click.UsageError(error_one)
        except ValueError:
            raise click.UsageError(error_two)
        return f(*args, **kwargs)

    return wrapper


def verify_package(
    verbose=True,
    verify_experiment=True,
    experiment_files=None,
    summary=False,
):
    """Perform a series of checks on the current directory to verify that
    it's a valid Dallinger experiment.

    A command can pass one ``ExperimentFileSource`` here and to
    ``setup_experiment`` so verification and assembly share one frozen plan.

    Parameters
    ----------
    verbose : bool
        Print the result of each check.
    verify_experiment : bool
        Import ``experiment.py`` from a temporary copy and check its classes.
    experiment_files : dallinger.utils.ExperimentFileSource, optional
        The experiment's files; built from the current directory if omitted.
    summary : bool
        With ``verbose``, print one line if every check passes without a
        warning, and every check's output otherwise.

    Returns
    -------
    bool
        True if the experiment passed every check.
    """
    file_source = experiment_files or ExperimentFileSource(os.getcwd())
    if summary and verbose:
        output = StringIO()
        try:
            with redirect_stdout(output):
                ok = verify_package(
                    verbose=True,
                    verify_experiment=verify_experiment,
                    experiment_files=file_source,
                    summary=False,
                )
        except BaseException:
            click.echo(output.getvalue(), nl=False)
            raise
        details = output.getvalue()
        if ok and "✗" not in details:
            size_in_mb = round(file_source.size / (1000 * 1000))
            names = ", ".join(_REQUIRED_EXPERIMENT_FILES)
            click.echo(f"Experiment files OK ({names}; {size_in_mb} MB).")
        else:
            click.echo(details, nl=False)
        return ok
    return all(
        (
            verify_directory(verbose, file_source),
            verify_python_version(verbose),
            (
                verify_experiment_module(verbose, file_source)
                if verify_experiment
                else True
            ),
            verify_config(verbose),
            verify_no_conflicts(verbose),
        )
    )


def verify_directory(verbose=True, experiment_files=None):
    """Ensure that the current directory looks like a Dallinger experiment, and
    does not appear to have unintended contents that will be copied on
    deployment.
    """
    # Check required files
    ok = True
    mb_to_bytes = 1000 * 1000
    for f in _REQUIRED_EXPERIMENT_FILES:
        if os.path.exists(f):
            log("✓ {} is PRESENT".format(f), chevrons=False, verbose=verbose)
        else:
            log("✗ {} is MISSING".format(f), chevrons=False, verbose=verbose)
            ok = False

    # Get experiment max size in MB from environment variable, default to 256MB
    exp_max_size_mb = int(os.environ.get("EXP_MAX_SIZE_MB", "256"))

    # Check size
    max_size = exp_max_size_mb * mb_to_bytes
    file_source = experiment_files or ExperimentFileSource(os.getcwd())
    size = file_source.size
    size_in_mb = round(size / mb_to_bytes)
    if size <= max_size:
        log(
            "✓ Size OK at {}MB (max is {}MB)".format(size_in_mb, exp_max_size_mb),
            chevrons=False,
            verbose=verbose,
        )
    else:
        log(
            (
                "✗ {}MB is TOO BIG (greater than {}MB). "
                "You can override this limit by setting the EXP_MAX_SIZE_MB environment variable.\n"
                "\tIncluded files:\n\t{}"
            ).format(size_in_mb, exp_max_size_mb, "\n\t".join(file_source.files)),
            chevrons=False,
            verbose=verbose,
        )
        ok = False

    return ok


def verify_python_version(verbose):
    """Verify that the current Python version is consistent with the .python-version file (if provided).
    Note that this test is skipped if SKIP_PYTHON_VERSION_CHECK is set (which is the case in our CI tests).
    """
    # We don't force users to provide a .python-version file, but if they do, it must be respected.
    if not os.path.exists(".python-version"):
        return True
    if os.environ.get("SKIP_PYTHON_VERSION_CHECK"):
        return True
    requested_python_version = _get_requested_python_version()
    actual_python_version = platform.python_version()
    if not _python_versions_consistent(requested_python_version, actual_python_version):
        log(
            (
                f"✗ Running Python version {actual_python_version} which is not consistent "
                f"with the version stated in .python-version ({requested_python_version}). "
                f"Please either update the contents of your .python-version file to {actual_python_version} "
                f"or install Python version {requested_python_version} into your local environment."
            ),
            chevrons=False,
            verbose=verbose,
        )
        return False
    return True


def _python_versions_consistent(v1, v2):
    for a, b in zip(v1.split("."), v2.split(".")):
        if int(a) != int(b):
            return False
    return True


def verify_experiment_module(verbose, experiment_files=None):
    """Perform basic sanity checks on experiment.py."""
    ok = True
    if not os.path.exists("experiment.py"):
        return False

    # Bootstrap a package in a temp directory and make it importable.
    temp_package_name = "TEMP_VERIFICATION_PACKAGE"
    tmp = tempfile.mkdtemp()
    clone_dir = os.path.join(tmp, temp_package_name)
    file_source = experiment_files or ExperimentFileSource(os.getcwd())
    file_source.apply_to(clone_dir)

    initialize_experiment_package(clone_dir)
    from dallinger_experiment import experiment

    expected_directory = Path(os.path.abspath(clone_dir))
    actual_directory = Path(os.path.abspath(experiment.__file__)).parent
    if actual_directory != expected_directory:
        raise ImportError("Checking the wrong experiment.py... aborting.")
    classes = inspect.getmembers(experiment, inspect.isclass)
    exps = [c for c in classes if (c[1].__bases__[0].__name__ in "Experiment")]

    for entry in [k for k in sys.modules if temp_package_name in k]:
        del sys.modules[entry]

    # Run checks:
    if len(exps) == 0:
        log(
            "✗ experiment.py does not define an experiment class.",
            chevrons=False,
            verbose=verbose,
        )
        ok = False
    elif len(exps) == 1:
        log(
            "✓ experiment.py defines 1 experiment",
            chevrons=False,
            verbose=verbose,
        )
    else:
        log(
            "✗ experiment.py defines more than one experiment class.",
            chevrons=False,
            verbose=verbose,
        )
        ok = False

    # Check for overrides of methods with name changes:
    api_breakages = {
        # "old name": "new name"
        "on_assignment_submitted_to_recruiter": "on_recruiter_submission_complete",
    }
    try:
        exp_class = exps[0][1]
    except IndexError:
        pass
    else:
        for old, new in api_breakages.items():
            if hasattr(exp_class, old):
                log(
                    "✗ experiment.py overrides a method that has been renamed!\n"
                    "\tOld name: {}\n\tNew name: {}\n"
                    "Please rename your method accordingly.".format(old, new),
                    chevrons=False,
                    verbose=verbose,
                )
                ok = False
        if not verify_realtime_games(exp_class, verbose):
            ok = False

    return ok


def verify_realtime_games(exp_class, verbose=True):
    """Check the game types in the experiment's ``realtime_games`` property, as
    the web and worker processes do when they start.
    """
    from dallinger.realtime import validate_game_types

    if not exp_class.realtime_games:
        return True
    # A game type's __init__ may read the config.
    config = get_config()
    if not config.ready:
        try:
            config.load()
        except Exception:
            # verify_config reports it.
            return True
    try:
        validate_game_types(exp_class.realtime_games, exp_class.channel)
    except Exception as error:
        log(
            "✗ experiment.py has invalid realtime_games: {}".format(error),
            chevrons=False,
            verbose=verbose,
        )
        return False
    log("✓ realtime_games are valid", chevrons=False, verbose=verbose)
    return True


def verify_config(verbose=True):
    """Check for common or costly errors in experiment configuration."""
    ok = True
    config = get_config()
    if not config.ready:
        try:
            config.load()
        except ValueError as e:
            config_key = getattr(e, "dallinger_config_key", None)
            if config_key is not None:
                message = "Configuration for {} is invalid: ".format(config_key)
            else:
                message = "Configuration is invalid: "
            log("✗ " + message + str(e), chevrons=False, verbose=verbose)

            config_value = getattr(e, "dallinger_config_value", None)
            if verbose and config_value:
                log("  Value supplied was " + config_value, chevrons=False)
            return False
    # Check base_payment is correct
    try:
        base_pay = config.get("base_payment")
    except KeyError:
        log("✗ No value for base_pay.", chevrons=False, verbose=verbose)
    else:
        dollarFormat = "{:.2f}".format(base_pay)

        if base_pay < 0:
            log(
                "✗ base_payment must be greater than or equal to zero in config.txt.",
                chevrons=False,
                verbose=verbose,
            )
            ok = False

        if float(dollarFormat) != float(base_pay):
            log(
                "✗ base_payment must be in [dollars].[cents] format in config.txt. Try changing "
                "{0} to {1}.".format(base_pay, dollarFormat),
                chevrons=False,
                verbose=verbose,
            )
            ok = False

    return ok


def verify_no_conflicts(verbose=True):
    """Warn if there are filenames which conflict with those deployed by
    Dallinger, but always returns True (meaning "OK").
    """
    conflicts = False

    reserved_files = [
        os.path.join("templates", "error.html"),
        os.path.join("templates", "error-complete.html"),
        os.path.join("templates", "launch.html"),
        os.path.join("static", "css", "dallinger.css"),
        os.path.join("static", "scripts", "dallinger2.js"),
        os.path.join("static", "scripts", "dallinger-realtime.js"),
        os.path.join("static", "scripts", "reqwest.min.js"),
        os.path.join("static", "scripts", "store+json2.min.js"),
        os.path.join("static", "scripts", "tracker.js"),
        os.path.join("static", "robots.txt"),
    ]

    for f in reserved_files:
        if os.path.exists(f):
            log(
                "✗ {} OVERWRITES shared frontend files inserted at run-time".format(f),
                chevrons=False,
                verbose=verbose,
            )
            conflicts = True

    if not conflicts:
        log("✓ no file conflicts", chevrons=False, verbose=verbose)

    return True


def check_valid_subdomain(param_name, param_value):
    """Check if the subdomain is valid."""
    if not re.match(r"^[a-z0-9-]+$", param_value):
        raise click.BadParameter(
            f"The --{param_name} parameter contains invalid characters. The only characters allowed are: a-z, 0-9, and '-'."
        )


def verify_id(ctx, param, app):
    """Verify the experiment id."""
    if app is None:
        raise click.BadParameter("Select an experiment using the --app parameter.")
    elif app[0:5] == "dlgr-":
        raise click.BadParameter(
            "The --app parameter requires the full UUID beginning with {}-...".format(
                app[5:23]
            )
        )
    check_valid_subdomain("app", app)
    return app


def report_removed_recruiter_errors(func):
    """Show a retired recruiter as a CLI usage error."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        from dallinger.recruiters import RemovedRecruiterError

        try:
            return func(*args, **kwargs)
        except RemovedRecruiterError as exc:
            raise click.UsageError(str(exc)) from exc

    return wrapper


def run_pre_launch_checks(**kwargs):
    from dallinger.recruiters import from_config

    recruiter = from_config(kwargs["config"])
    if recruiter is not None:
        recruiter.validate_config(**kwargs)


# Ported from PsyNet
def user_confirms(question, default=False):
    """
    Like click.confirm but safe for using within our wrapped Docker commands.
    """
    print(question + " Enter 'y' for yes, 'n' for no.")
    return click.confirm("", default=default)
