Configuration
=============

The Dallinger ``configuration`` module provides tools for reading and writing
configuration parameters that control the behavior of an experiment. To use the
configuration, first import the module and get the configuration object:

::

    import dallinger

    config = dallinger.config.get_config()

You can then get and set parameters:

::

    config.get("duration")
    config.set("duration", 0.50)

If a value is extracted from the environment or a config file it will be converted
to the correct type. You can also specify a value of ``file:/path/to/file`` to
use the contents of that file on your local computer.


Load order and precedence
-------------------------

Configuration values can come from several sources. When the same parameter is
set in more than one source, the value from the higher-priority source wins.
The sources are, from lowest to highest priority:

1. **Dallinger package defaults** — shipped in ``dallinger/default_configs/``.
2. **Experiment class defaults** — values returned by
   :meth:`~dallinger.experiment.Experiment.config_defaults` on your experiment
   class. These are suggestions that all of the sources below override.
3. **~/.dallingerconfig** — the global, per-user config file in your home
   directory.
4. **Experiment class settings** — values returned by
   :meth:`~dallinger.experiment.Experiment.config_settings` on your experiment
   class.
5. **config.txt** — the ``config.txt`` file in the experiment directory.
6. **Environment variables** — a variable named after the config parameter
   (e.g. ``dashboard_user``). An empty ``dashboard_user`` or
   ``dashboard_password`` variable counts as unset.
7. **Runtime writes** — values set from code via ``config.set()``,
   ``config.extend()``, or ``config.override()``.

Tagged sources resolve by this fixed priority rather than layer insertion
order. Untagged calls to ``config.extend()`` or ``config.load_from_file()`` are
treated as runtime writes and therefore take the highest priority.

Once an experiment package has been initialized, changing into a
non-experiment directory does not prevent its class defaults, class settings,
or ``config.txt`` from loading. A working directory containing another
``experiment.py`` still takes precedence, and environment variables or runtime
writes may differ between processes.


Database connection pool
------------------------

Each Dallinger process (every web worker, RQ worker and the clock) keeps its
own pool of database connections. By default a process keeps up to 20 idle
connections and opens as many more as its concurrent requests need, closing
the extra ones when they are returned, so requests never wait for the pool.
Each connection is checked before use and replaced if the server dropped it.
The pool is created before the configuration is loaded, so it is set with
environment variables rather than config parameters:

``DATABASE_POOL_SIZE``
    Idle connections kept per process, at least 1 (default 20).

``DATABASE_MAX_OVERFLOW``
    Extra connections a process may open under load, or -1 for no limit
    (default -1).

``DATABASE_POOL_TIMEOUT``
    Seconds to wait for a free connection once ``DATABASE_POOL_SIZE +
    DATABASE_MAX_OVERFLOW`` are in use, before raising an error (default 30).
    Fractions such as ``0.5`` are allowed.
    It only applies when ``DATABASE_MAX_OVERFLOW`` is not -1.

Invalid values stop the process with an error that names the variable. To
bound a single process, for example a bot runner, set the variables only in
that process's environment. On Heroku, set them on the app, for example
``heroku config:set DATABASE_POOL_SIZE=10 --app <app>``; the dynos restart
with the new values. For docker-ssh apps, the variables must be in
the experiment containers' environment, for example set with ``ENV`` in the
experiment image. Setting them in the shell that runs ``dallinger
docker-ssh`` does not reach the containers, because Compose only passes
registered config keys to them. They do still apply to engines the local
command creates, for example when it loads an archive into the remote
database. Because the engine is created when Dallinger is imported, an
invalid value there breaks every ``dallinger`` command.

When budgeting connections, idle connections add up to roughly
``DATABASE_POOL_SIZE`` × the number of processes, and busy processes open
more. Without PgBouncer, keep this below PostgreSQL's ``max_connections``
(100 by default). docker-ssh deployments put PgBouncer in front of
PostgreSQL: it accepts up to 10,000 client connections and passes them
through a smaller server pool (80 connections for Cloudflare-ingress apps, 20
for classic-ingress apps). Idle clients, such as idle pooled connections,
just hold a client slot. A query waiting for a server connection waits up to
PgBouncer's ``query_wait_timeout`` (120 seconds). New clients beyond 10,000
are refused.


Built-in configuration
----------------------

Built-in configuration parameters, grouped into categories:

General
~~~~~~~

``mode`` *unicode*
    Run the experiment in this mode. Options include ``debug`` (local testing),
    ``sandbox`` (MTurk sandbox), and ``live`` (MTurk).

``logfile`` *unicode*
    Where to write logs.

``loglevel`` *unicode*
    A number between 0 and 4 that controls the verbosity of logs, from ``debug``
    to ``critical``.

``loglevel_worker`` *unicode*
    A number between 0 and 4 that controls the verbosity of worker logs, from 0 (debug)
    to 4 (critical). Default is 2 (warn).

``whimsical`` *boolean*
    What's life without whimsy? Controls whether email notifications sent
    regarding various experiment errors are whimsical in tone, or more
    matter-of-fact.

``dallinger_develop_directory`` *unicode*
    The directory on your computer to be used to hold files and symlinks
    when running ``dallinger develop``. Defaults to ``/tmp/dallinger_develop``.

``dashboard_password`` *unicode*
    An optional password for accessing the Dallinger Dashboard interface. If not
    specified, or empty, Dallinger's deploy commands generate a random one. A
    server running with an empty password refuses dashboard logins and
    launches (except Codespaces' automatic dashboard login). Dallinger's deploy
    commands also use the dashboard login to call the ``/launch`` route.

``dashboard_user`` *unicode*
    An optional login name for accessing the Dallinger Dashboard interface. If not
    specified, or empty, ``admin`` will be used.

``protected_routes`` *unicode - JSON formatted*
    An optional JSON array of Flask route rule names which should be made inaccessible.
    Example::

        protected_routes = ["/participant/<participant_id>", "/network/<network_id>", "/node/<int:node_id>/neighbors"]

    Accessing routes included in this list will raise a PermissionError
    and no data will be returned.

``enable_global_experiment_registry`` *boolean*
    Enable a global experiment id registration. When enabled, the ``collect`` API
    check this registry to see if an experiment has already been run and reject
    re-running an experiment if it has been.

``language`` *unicode*
    A ``gettext`` language code to be used for the experiment.


Recruitment (General)
~~~~~~~~~~~~~~~~~~~~~

``auto_recruit`` *boolean*
    A boolean on whether recruitment should be automatic.

``allow_repeat_worker_ids`` *boolean*
    Allows a worker to create multiple participants with the same ``worker_id``.
    This is useful for recruiters like Prolific when a study is configured to
    allow multiple submissions from the same participant. Defaults to ``False``.

``browser_exclude_rule`` *unicode - comma separated*
    A set of rules you can apply to prevent participants with unsupported web
    browsers from participating in your experiment. Valid exclustion values are:

        * mobile
        * tablet
        * touchcapable
        * pc
        * bot

``publish_experiment`` *bool*
    Whether the experiment should be published when deploying. By default this
    variable is unset, in which case sensible defaults will be used: in
    particular, MTurk studies are always published (because there is no way to
    create an MTurk study without publishing it), whereas Prolific studies are
    created as draft studies which later can be published via the Prolific web
    UI. If ``publish_experiment`` is set to ``True``, then Prolific studies will
    instead be automatically published upon deployment.

``recruiter`` *unicode*
    The recruiter class to use during the experiment run. While this can be a
    full class name, it is more common to use the class's ``nickname`` property
    for this value; for example ``mturk``, ``prolific``, ``cli``, ``bots``,
    or ``multi``.

    NOTE: when running in debug mode, the HotAir (``hotair``) recruiter will
    always be used. The exception is if the ``--bots`` option is passed to
    ``dallinger debug``, in which case the BotRecruiter will be used instead.

``recruiters`` *unicode - custom format*
    When using multiple recruiters in a single experiment run via the ``multi``
    setting for the ``recruiter`` config key, ``recruiters`` allows you to
    specify which recruiters you'd like to use, and how many participants to
    recruit from each. The special syntax for this value is:

    ``recruiters = [nickname 1]: [recruits], [nickname 2]: [recruits], etc.``

    For example, to recruit 5 human participants via MTurk, and 5 bot participants,
    the configuration would be:

    ``recruiters = mturk: 5, bots: 5``


Amazon Mechanical Turk Recruitment
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``aws_access_key_id`` *unicode*
    AWS access key ID.

``aws_secret_access_key`` *unicode*
    AWS access key secret.

``aws_region`` *unicode*
    AWS region to use. Defaults to ``us-east-1``.

``ad_group`` *unicode*
    Obsolete. See ``group_name``.

``assign_qualifications`` *boolean*
    A boolean which controls whether an experiment-specific qualification
    (based on the experiment ID), and a group qualification (based on the value
    of ``group_name``) will be assigned to participants by the recruiter.
    This feature assumes a recruiter which supports qualifications,
    like the ``MTurkRecruiter``.

``group_name`` *unicode*
    Assign a named qualification to workers who complete a HIT.

``mturk_qualification_blocklist`` *unicode - comma seperated*
    Comma-separated list of qualification names. Workers with qualifications in
    this list will be prevented from viewing and accepting the HIT.

``mturk_qualification_requirements`` *unicode - JSON formatted*
    A JSON list of qualification documents to pass to Amazon Mechanical Turk.

``title`` *unicode*
    The title of the HIT on Amazon Mechanical Turk.

``description`` *unicode*
    The description of the HIT on Amazon Mechanical Turk.

``keywords`` *unicode*
    A comma-separated list of keywords to use on Amazon Mechanical Turk.

``lifetime`` *integer*
    How long in hours that your HIT remains visible to workers.

``duration`` *float*
    How long in hours participants have until the HIT will time out.

``disable_when_duration_exceeded`` *boolean*
    Whether to disable recruiting and expire the HIT when the duration has been
    exceeded. This only has an effect when ``clock_on`` is enabled.

``us_only`` *boolean*
    Controls whether this HIT is available only to MTurk workers in the U.S.

``base_payment`` *float*
    Base payment in U.S. dollars. All workers who accept the HIT are guaranteed
    this much compensation.

``approve_requirement`` *integer*
    The percentage of past MTurk HITs that must have been approved for a worker
    to qualify to participate in your experiment. 1-100.

``organization_name`` *unicode*
    Obsolete.

Preventing Repeat Participants on MTurk
"""""""""""""""""""""""""""""""""""""""

If you set a ``group_name`` and ``assign_qualifications`` is also set to
``true``, workers who complete your HIT will be given an MTurk qualification for
your ``group_name``. In the future, you can prevent these workers from
participating in a HIT with the same ``group_name`` by including that name in
the ``qualification_blacklist`` configuration. These four configuration keys
work together to create a system to prevent recuiting workers who have already
completed a prior run of the same experiment.


.. _prolific-recruitment:

Prolific Recruitment
~~~~~~~~~~~~~~~~~~~~

``title`` *unicode*
    The title of the Study on Prolific

``description`` *unicode*
    The description of the Study on Prolific

``prolific_api_token`` *unicode*
    Your Prolific API token

    These are requested from Prolific via email or some other non-programmatic
    channel, and should be stored in your ``~/.dallingerconfig`` file.

``prolific_api_version`` *unicode*
    The version of the Prolific API you'd like to use

    The default ("v1") is defined in global_config_defaults.txt

``prolific_estimated_completion_minutes`` *int*
    Estimated duration in minutes of the experiment or survey

``prolific_is_custom_screening`` *bool*
    Whether or not this study includes a custom screening. Default is `False`.
    See https://docs.prolific.com/api-reference/studies/create-study for more information.

.. _prolific-completion-config:
``prolific_recruitment_config`` *unicode - JSON formatted*
    JSON data to add additional recruitment parameters

    Since some recruitment parameters are complex and are defined with relatively complex
    syntax, Dallinger allows you to define this configuration in raw JSON. The parameters
    you would typically specify this way :ref:`include <json-config-disclaimer>`:

        - ``device_compatibility``
        - ``peripheral_requirements``
        - ``filters``

    See the `Prolific API Documentation <https://docs.prolific.com/api-reference/studies/create-study>`__
    for details.

    Configuration can also be stored in a separate JSON file, and included by using the
    filename, prefixed with ``file:``, as the configuration value. For example, to use a
    JSON file called ``prolific_config.json``, you would first create this file, with
    valid JSON as contents::

        {
            "filters": [
                {
                    "attributes": [
                        {
                            "name": "white_list",
                            "value": [
                                # worker ID one,
                                # worker ID two,
                                # etc.
                            ]
                        }
                    ],
                    "_cls": "web.eligibility.models.CustomWhitelistEligibilityRequirement"
                }
            ]
        }


    You can also specify the devices you expect the participants to have, e.g.::

        {
            "filters": […],
            "device_compatibility": ["desktop"],
            "peripheral_requirements": ["audio", "microphone"]
        }

    Supported devices are ``desktop``, ``tablet``, and ``mobile``. Supported peripherals are ``audio``, ``camera``, ``download`` (download additional software to run the experiment), and ``microphone``.

    You would then include this file in your overall configuration by adding the following
    to your config.txt file::

        prolific_recruitment_config = file:prolific_config.json

    .. _json-config-disclaimer:

    A word of caution: while it is technically possible to specify other recruitment values this way
    (for example, ``{"title": "My Experiment Title"}``), we recommend that you stick to the standard
    key = value format of ``config.txt`` whenever possible, and leave ``prolific_recruitment_config``
    for complex requirements which can't be configured in this simpler way.


``prolific_completion_config`` *unicode - JSON formatted*
    Defines custom completion "code types" and associated actions for Prolific studies.

    This should be a JSON object mapping code types to their definitions. Each
    entry can specify actions (such as automatic approval, manual review, or
    screening out), the actor, and other parameters supported by Prolific's API.

    Note that the default value for ``actor`` is "participant", and so this key
    only needs to be included when the value is "researcher".

    Example::

        prolific_completion_config = {
            "FAILED_ATTENTION_CHECK": {
                "actions": [
                    {
                        "action": "REMOVE_FROM_PARTICIPANT_GROUP",
                        "participant_group": "some group ID"
                    },
                    {"action": "MANUALLY_REVIEW"}
                ],
                "actor": "participant"
            },
            "FIXED_SCREENOUT": {
                "actions": [
                    {
                        "action": "FIXED_SCREEN_OUT_PAYMENT",
                        "fixed_screen_out_reward": 20,
                        "slots": 1,
                    }
                ],
            },
        }

    See :ref:`prolific_recruitment_config <prolific-completion-config>` for
    details on storing completion code configuration in a separate file.

    See the `Prolific API Documentation
    <https://docs.prolific.com/api-reference/studies/create-study>`__
    for details on supported actions.

``prolific_completion_codes`` *unicode - JSON formatted*
    Stores the generated completion codes for each code type as a JSON object.

    This is automatically populated when recruitment is opened, and can be used
    for reference or validation. Each key is a ``code_type``, and the value is
    the unique completion ``code`` assigned for that type, which will be
    included as the ``cc`` query string parameter when returning participants to
    Prolific for study submission.

    **NOTE**: This value will be set by the recruiter during experiment
    deployment and should not be included in config.txt.


    Example::

        prolific_completion_codes = {
            "DEFAULT": "J31WN9VJ",
            "FAILED_ATTENTION_CHECK": "6Q1UMKRE",
            "COMPLETED": "QG8FB1SA"
        }

.. deprecated:: 10.0.0

    ``prolific_maximum_allowed_minutes`` *int*
        Max time in minutes for a participant to finish the submission

        Has no effect as it is currently ignored by the Prolific API.

.. note::

    Prolific will use the currency of your researcher account, and convert automatically
    to the participant's currency.


Email Notifications
~~~~~~~~~~~~~~~~~~~

See :doc:`Email Notification Setup <email_setup>` for a much more detailed
explanation of these values and their use.

``contact_email_on_error`` *unicode*
    The email address used as the recipient for error report emails, and the email displayed to workers when there is an error.

``dallinger_email_address`` *unicode*
    An email address for use by Dallinger to send status emails.

``smtp_host`` *unicode*
    Hostname and port of a mail server for outgoing mail. Defaults to ``smtp.gmail.com:587``

``smtp_username`` *unicode*
    Username for outgoing mail host.

``smtp_password`` *unicode*
    Password for the outgoing mail host.


Deployment Configuration
~~~~~~~~~~~~~~~~~~~~~~~~

``database_url`` *unicode*
    URI of the Postgres database.

``database_size`` *unicode*
    Size of the database on Heroku. See `Heroku Postgres plans <https://devcenter.heroku.com/articles/heroku-postgres-plans>`__.

``dyno_type`` *unicode*
    Heroku dyno type to use. See `Heroku dynos types <https://devcenter.heroku.com/articles/dyno-types>`__.

``redis_size`` *unicode*
    Size of the redis server on Heroku. See `Heroku Redis <https://elements.heroku.com/addons/heroku-redis>`__.

``num_dynos_web`` *integer*
    Number of Heroku dynos to use for processing incoming HTTP requests. It is
    recommended that you use at least two.

``num_dynos_worker`` *integer*
    Number of Heroku dynos to use for background tasks. Heroku only; Docker
    deployments use ``worker_processes``. Default ``1``.

``worker_startup_timeout`` *integer*
    Seconds a worker process may take to start up and register with the
    job queue. A worker that hasn't registered by then prints what each
    greenlet was doing and exits, so Heroku or Docker restarts it. Set to 0
    to disable, for example while stepping through worker start-up in a
    debugger. A negative value prints a warning and the default is used.
    Default is 120.

    The time is counted from process start. If the value is set in the
    worker's environment, as docker-ssh does for every config key, it
    applies from the start. If it is only set in a config file, the
    built-in 120 s applies until the config has loaded, and a value of 0
    can't disable that.

    The timeout can't fire if start-up blocks without yielding to gevent
    (a blocking C call, an unpatched system call or a CPU-bound loop).
    Locally, the exit ends a ``dallinger debug`` session, and
    ``dallinger develop`` doesn't restart the worker.

``worker_startup_timeout`` *integer*
    Seconds a worker process may take to start up and register with the
    job queue. A worker that hasn't registered by then prints what each
    greenlet was doing and exits, so Heroku or Docker restarts it. Set to 0
    to disable, for example while stepping through worker start-up in a
    debugger. A negative value prints a warning and the default is used.
    Default is 120.

    The time is counted from process start. If the value is set in the
    worker's environment, as docker-ssh does for every config key, it
    applies from the start. If it is only set in a config file, the
    built-in 120 s applies until the config has loaded, and a value of 0
    can't disable that.

    The timeout can't fire if start-up blocks without yielding to gevent
    (a blocking C call, an unpatched system call or a CPU-bound loop).
    Locally, the exit ends a ``dallinger debug`` session, and
    ``dallinger develop`` doesn't restart the worker.

``host`` *unicode*
    IP address of the host.

``port`` *unicode*
    Port of the host.

``clock_on`` *boolean*
    If the clock process is on, it will enable a task scheduler to run automated
    background tasks. By default, a single task is registered which performs a
    series of checks that ensure the integrity of the database. The configuration
    option ``disable_when_duration_exceeded`` configures the behavior of that task.

``heroku_python_version`` *unicode*
    The python version to be used on Heroku deployments. The version specification will
    be deployed to Heroku in a `runtime.txt` file in accordance with Heroku's deployment
    API. Note that only the version number should be provided (eg: "2.7.14") and not the
    "python-" prefix included in the final `runtime.txt` format.
    See Dallinger's `global_config_defaults.txt` for the current default version.
    See `Heroku supported runtimes <https://devcenter.heroku.com/articles/python-support#supported-runtimes>`__.

``heroku_team`` *unicode*
    The name of the Heroku team to which all applications will be assigned.
    This is useful for centralized billing. Note, however, that it will prevent
    you from using free-tier dynos.


Parallelism Configuration
~~~~~~~~~~~~~~~~~~~~~~~~~

These settings control how many processes serve web requests and run
background tasks. Some apply only on Heroku, some only with Docker
(``dallinger docker`` and Docker SSH deployments):

================================  ============================================
Setting                           What it sets
================================  ============================================
``num_dynos_web``                 Heroku web dynos.
``num_dynos_worker``              Heroku worker dynos.
``web_processes``                 Gunicorn processes per web dyno, or in the
                                  web container.
``worker_processes``              Docker worker containers. Falls back to
                                  ``num_dynos_worker``, with a warning, if
                                  only that is set.
``worker_greenlets_per_process``  Tasks per worker, on both platforms.
``cpu_processes_per_worker``      Processes each worker starts for CPU-heavy
                                  tasks, on both platforms.
================================  ============================================

``web_processes`` *unicode* or *integer*
    Number of web server (gunicorn) processes, or ``auto``. Each process uses gevent, so it
    can serve many requests at once while they wait on the network or the
    database. Default ``auto``, which starts ``round(1.5 * CPU count) + 1``
    processes. Set a number instead if you need to limit memory use. On Heroku
    this is the number of processes in each web dyno. Replaces ``threads``,
    which still works but is deprecated.

``worker_processes`` *integer*
    Number of background worker containers in Docker deployments. Default
    ``1``. Docker deployments used to read ``num_dynos_worker``; if
    ``worker_processes`` is not set but ``num_dynos_worker`` is, Docker uses
    ``num_dynos_worker`` and warns. Heroku uses ``num_dynos_worker``.

``worker_greenlets_per_process`` *integer*
    Number of tasks that each worker process (a worker dyno or container)
    runs at the same time, as gevent greenlets. Default ``20``.

``cpu_processes_per_worker`` *integer*
    Number of CPU worker processes that each worker process starts and keeps
    running beside it, in the same dyno or container. A CPU worker runs tasks
    from the CPU queues one at a time, each in a process of its own, so a
    task that computes for long, such as an audio analysis, can't hold up the
    worker's other tasks, and it stops at its ``job_timeout`` (RQ's default
    is 3 minutes). Each task's process starts as a copy of its CPU worker,
    so an experiment can make tasks start sooner by loading what they use
    once, in ``Experiment.cpu_worker_warm_up``, which each CPU worker calls
    before it takes tasks. The CPU queues mirror the priority queues: ``cpu_high``,
    ``cpu`` and ``cpu_low`` (for example
    ``dallinger.db.get_queue("cpu_high")``), taken in that order. Default
    ``0``: then the ordinary workers run CPU tasks too, after their other
    queues. They can't stop a task at its ``job_timeout`` while it computes
    without waiting on the network or the database, so there a CPU task
    should limit its own running time.

Worker containers in Docker deployments get a low CPU weight, so the web
server gets priority when the CPU is busy. Together, the workers get about a
tenth of the web container's CPU share.


Choosing configuration values
-----------------------------

When running real experiments it is important to pick configuration variables that
result in a deployment that performs appropriately.

The number of Heroku dynos that are required and their specifications can make a
very large difference to how the application behaves.

``num_dynos_web``
    This configuration variable determines how many dynos are run to deal with
    web traffic. They will be transparently load-balanced, so the more web dynos are
    started the more simultaneous HTTP requests the stack can handle.
    If an experiment defines the ``channel`` variable to subscribe to websocket events
    then all of these callbacks happen on the dyno that handles the initial ``/launch``
    POST, so experiments that use this functionality heavily receive significantly
    less benefit from increasing ``num_dynos_web``.
    The optimum value differs between experiments, but a good rule of thumb is 1 web
    dyno for every 10-20 simultaneous human users.

``num_dynos_worker``, ``worker_processes`` and ``worker_greenlets_per_process``
    Worker processes pull tasks from a queue and execute them in the background.
    On Heroku, ``num_dynos_worker`` sets how many run; with Docker,
    ``worker_processes`` does.
    They are optimized for many short tasks, but they are also used to run bots which
    are very long-lived. Each worker process runs up to
    ``worker_greenlets_per_process`` tasks at once (default 20). These tasks share
    the process cooperatively, so a task that computes for a long time without
    waiting on the network or the database blocks all the others in its process.
    For CPU-heavy tasks, enqueue them on a CPU queue (``cpu_high``, ``cpu``
    or ``cpu_low``) and set
    ``cpu_processes_per_worker``, so they run in processes of their own while
    other tasks keep sharing the workers. If most tasks are CPU-heavy, you
    can instead set ``worker_greenlets_per_process = 1`` and add worker
    processes.
    When running with bots, the total number of tasks (worker processes times
    ``worker_greenlets_per_process``) must be at least the
    number of bots, otherwise the experiment is guaranteed to fail. In practice,
    there may well be experiment-specific tasks that also need to execute, and bots are
    more performant on underloaded workers, so a better heuristic is to allow
    about four times as many tasks as bots.

``dyno_type``
    This determines how powerful the heroku dynos started by Dallinger are. It is applied
    as the default for both web and worker dyno types. The minimum recommended is
    ``standard-1x``, which should be sufficient for experiments that do not rely on
    real-time coordination, such as :doc:`demos/bartlett1932/index`. Experiments that
    require significant power to process websocket events should consider the higher
    levels, ``standard-2x``, ``performance-m`` and ``performance-l``. In all but the
    most intensive experiments, either ``dyno_type`` or ``num_dynos_web`` should be
    increased, not both. See ``dyno_type_web`` and ``dyno_type_worker`` below
    for information about more specific settings.

``dyno_type_web``
    This determines how powerful the heroku web dynos are. It applies only to web dynos
    and will override the default set in ``dyno_type``. See ``dyno_type`` above for details
    on specific values.

``dyno_type_worker``
    This determines how powerful the heroku worker dynos are. It applies only to worker
    dynos and will override the default set in ``dyno_type``.. See ``dyno_type`` above for
    details on specific values.

``redis_size``
    A larger value for this increases the number of connections available on the redis dyno.
    This should be increased for experiments that make substantial use of websockets. Values
    are ``premium-0`` to ``premium-14``. It is very unlikely that values higher than ``premium-5``
    are useful.

``duration``
    The duration parameter determines the number of hours that an MTurk worker has to complete
    the experiment. Choosing numbers that are too short can cause people to refuse to work on
    a HIT. A deadline that is too long may give people pause for thought as it may make
    the task seem underpaid. Set this to be significantly above the total time from start
    to finish that you'd expect a user to take in the worst case.

``base_payment``
    The amount of US dollars to pay for completion of the experiment. The higher this is,
    the easier it will be to attract workers.



Docker Deployment Configuration
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``docker_image_base_name``
    A string that will be used to name the docker image generated by this experiment.

    Optional for a ``dallinger docker-ssh deploy`` or ``sandbox`` that builds
    the image on the server without ``--push-build`` or ``--local_build``: the
    image is then named after the app, lowercased, with runs of characters
    that Docker rejects (such as ``..`` or ``._``) replaced by ``-`` (e.g.
    ``my-study``). Also optional for ``dallinger docker build``, which names
    the image after the experiment directory, made valid the same way (spaces
    also become ``-``).

    To enable repeatability a generated docker image can be pushed to a registry.

    To this end the registry needs to be specified in the ``docker_image_base_name``.
    ``dallinger docker push`` and Heroku Docker deploys
    (``dallinger docker deploy/sandbox``) require it, and so does docker-ssh when it
    pushes an image it builds (``--push-build`` or ``--local_build``). A docker-ssh
    deploy that reuses a configured ``docker_image_name`` doesn't need it. A pushed
    name needs a registry or namespace before the image name, for example:

        * ``ghcr.io/<GITHUB_USERNAME>/<GITHUB_REPOSITORY>/<EXPERIMENT_NAME>``
        * ``docker.io/<DOCKERHUB_USERNAME>/<EXPERIMENT_NAME>``

``docker_image_name``
    The docker image name to use for this experiment.

    If present, the code in the current directory will not be used when deploying.
    The specified image will be used instead.

    Example: ``ghcr.io/dallinger/dallinger/bartlett1932@sha256:ad3c7b376e23798438c18aae6e0136eb97f5627ddde6baafe1958d40274fa478``

``docker_volumes``
    Additional list of volumes to mount when deploying using docker.

    Example: ``/host/path:/container_path,/another-path:/another-container-path``

``cloudflare_api_token`` *unicode*
    API token used by ``dallinger docker-ssh`` Cloudflare tunnel deploys.
    Prefer ``CLOUDFLARE_API_TOKEN`` in the environment, or the macOS Keychain
    item named by ``cloudflare_keychain_service``, over writing this value to
    disk.
    It is never stored in docker-ssh host records or ``deployment.json``.

``cloudflare_keychain_service`` *unicode*
    Name of the macOS Keychain item that holds the Cloudflare API token.
    Defaults to ``dallinger-cloudflare-api-token``. Set it when your team
    already stores the token under another name. The default item must be
    saved under your macOS user name as its account; an item named here is
    matched by name alone, whatever account it was saved under.

``cloudflare_account_id`` *unicode*
    Cloudflare account id for named ``dallinger-{app}`` tunnels.

``cloudflare_zone_id`` *unicode*
    Cloudflare DNS zone id that will hold first-level experiment CNAMEs.

``cloudflare_dns_zone`` *unicode*
    DNS zone for experiment hostnames, for example ``science-of-music.org``.
    Distinct from classic Caddy ``--dns-host``.

``docker_ssh_idle_hibernate`` *boolean*
    Automatically hibernate the app after a period of inactivity and wake it
    when a participant arrives. Default ``False``.

    Do not enable for experiments that recruit continuously — for example,
    experiments that replace failed participants or recruit reactively
    throughout their lifetime. See
    :ref:`idle-hibernation-rolling-recruitment`. As a backstop, the app
    stays awake while ``auto_recruit`` is on or any participant is still
    working.

    After ``docker_ssh_idle_hibernate_minutes`` with no participant/dashboard
    traffic, expensive containers stop. ``/health`` probes are ignored and
    do not reset the idle timer. While this flag is on, every page built on
    Dallinger's base layout (including PsyNet pages) POSTs ``/presence``
    at a third of the idle window while it is in use: someone interacted
    with it within the idle window, audible non-looping audio or video is
    playing, or the page called ``dallingerPresence.setWaiting(true)``. A
    page in use counts as traffic even when it is quiet or talks only over
    a WebSocket, and an abandoned tab stops pinging one idle window after
    its last interaction. A page that polls the server itself (for example
    PsyNet's waiting pages) keeps the app awake for as long as it stays
    open. Manual
    ``dallinger docker-ssh hibernate`` and ``awaken`` work even when this
    flag is false.

    Sleep stops web, workers, the clock, Redis, and (for Cloudflare apps)
    Postgres. A later visit starts a spinner until those services are
    healthy again. Expensive services use Compose ``restart: unless-stopped``.
    A host reboot brings back an app that was running. An explicit hibernate
    is a Docker stop, so those containers stay stopped across reboot and
    ``/health`` keeps reporting hibernating until a visitor or
    ``dallinger docker-ssh awaken``. The idle quiet period restarts when
    the app wakes and when its controller starts (for example after an
    update or reboot). ``--update`` wakes a hibernating app.
    The front door and controller stay up. Docker may restart a crashed
    container; ``/health`` returns HTTP 503 while the backend is actually down.

``docker_ssh_idle_hibernate_minutes`` *int*
    Quiet period before automatic hibernation. Default ``60``.

``docker_ssh_monitoring_kind`` *unicode*
    Generic monitoring kind written into the docker-ssh deployment manifest.
    Default ``experiment``. PsyNet sets this to ``psynet``.

``docker_ssh_monitoring_path`` *unicode*
    Availability path recorded in the deployment manifest. Default ``/health``.

``server_pem`` *unicode*
    **Required for SSH-based deployments** (``dallinger docker-ssh`` and ``dallinger ec2``).

    Full path to the private SSH key (PEM file) used for authenticating to remote servers.
    The path supports tilde expansion (``~`` will be replaced with your home directory).

    **Best practice:** Store your PEM files in the ``~/.ssh/`` directory. This is the standard
    location for SSH authentication files on Unix-like systems and provides a secure, centralized
    location for managing your keys. Never store PEM files in project directories where they might
    accidentally be committed to version control.

    Example::

        server_pem = ~/.ssh/my-server-key.pem
        server_pem = /home/username/.ssh/deployment-key.pem

    This configuration is validated before deployment, and an error will be raised if:

    * The configuration value is not set
    * The file does not exist at the specified path

    The PEM file must have restrictive permissions. After creating or downloading your PEM file,
    set the correct permissions::

        chmod 400 ~/.ssh/keyfile.pem

    The ``~/.ssh/`` directory itself should have permissions set to 700::

        chmod 700 ~/.ssh


EC2 Configuration
~~~~~~~~~~~~~~~~~

``ec2_default_pem`` *unicode*
    The name of the EC2 key pair to use when provisioning instances (without the ``.pem`` extension).

    This key pair name must exist in your AWS account in the region where you're provisioning.
    Defaults to ``dallinger`` if not specified.

    **Creating an EC2 key pair:**

    Before using Dallinger with EC2, you need to create a key pair in the AWS console:

    1. Go to the EC2 dashboard in your AWS region
    2. Navigate to "Key Pairs" under "Network & Security"
    3. Click "Create key pair"
    4. Give it a name (e.g., ``my-ec2-keypair``)
    5. Choose the PEM file format (for use with OpenSSH)
    6. Click "Create key pair" - AWS will immediately download the ``.pem`` file to your computer
    7. Move this file to the ``~/.ssh/`` directory (the standard location for SSH keys)::

        mv ~/Downloads/my-ec2-keypair.pem ~/.ssh/

    8. Set the correct permissions on the file and directory::

        chmod 700 ~/.ssh
        chmod 400 ~/.ssh/my-ec2-keypair.pem

    **Note:** Avoid using spaces in your key pair filename. Use hyphens or underscores instead
    (e.g., ``my-ec2-key.pem`` or ``my_ec2_key.pem``).

    **Important:** AWS only allows you to download the private key file once when you create the key pair.
    If you lose the file, you'll need to create a new key pair.

    For more information, see the `AWS EC2 documentation on creating key pairs 
    <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/create-key-pairs.html>`__.

    Example configuration::

        ec2_default_pem = my-ec2-keypair

    .. note::
        
        By default, Dallinger will look for this file in the ``~/.ssh/`` directory first (recommended best practice),
        and will fall back to the home directory (``~/``) for backwards compatibility. For example, if you specify::

            ec2_default_pem = my_key

        then it will look for:
        
        1. ``~/.ssh/my_key.pem`` (recommended)
        2. ``~/my_key.pem`` (legacy fallback)

        We strongly recommend storing your PEM files in ``~/.ssh/`` following standard SSH key management practices.

        Alternatively, you can specify an absolute path (e.g., ``/path/to/my/key``), which will resolve
        to ``/path/to/my/key.pem``.

    When you provision an EC2 instance, this key pair will be associated with the instance.
    The corresponding local private key file must be specified via the ``server_pem``
    configuration variable for SSH authentication to work.

    **Note:** Both ``ec2_default_pem`` (the AWS key pair name) and ``server_pem``
    (the local private key file path) are required for EC2 deployments.

    For more information on connecting to EC2 instances, see the `AWS EC2 documentation on 
    connecting using SSH <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/connect-to-linux-instance.html>`__.

    For example::

        ec2_default_pem = my-ec2-keypair
        server_pem = ~/.ssh/my-ec2-keypair.pem

``ec2_default_security_group`` *unicode*
    The name of the security group to use when provisioning EC2 instances.

    Defaults to ``dallinger``. If the specified security group does not exist,
    one will be created with ingress rules (firewall rules allowing incoming traffic)
    for ports 22 (SSH), 80 (HTTP), 443 (HTTPS), and 5000 (direct application access).

    Example::

        ec2_default_security_group = my-security-group
