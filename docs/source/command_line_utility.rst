Command-Line Utility
====================

Dallinger is executed from the command line within the experiment directory with the following commands:

.. _dallinger-verify:

verify
^^^^^^

Verify that a directory is a Dallinger-compatible app. A number of checks are run here:

    * Required files are verified to exist
    * The cumulative size of all experiment files is checked to make sure large files or
      directories are not accidentally included. When ``deploy.toml`` is present,
      that policy controls membership (see :doc:`deploy_toml`). Otherwise files
      excluded with a ``.gitignore`` file are **not** included in this size total.
    * The experiment.py file is checked to make sure it includes a single Experiment subclass
    * The configuration for ``base_payment`` from config.txt is validated
    * Included files are checked for name conflicts with core Dallinger files

.. _dallinger-bot:

bot
^^^

Spawn a bot and attach it to the specified application. The ``--debug`` parameter
connects the bot to the locally running instance of Dallinger. Alternatively,
the ``--app <app>`` parameter specifies a live experiment by its id.

debug
^^^^^

Run the experiment locally. An optional ``--verbose`` flag prints more detailed
logs to the command line. Use the optional ``--bot`` flag to use a bot to
complete the experiment and the optional ``--proxy`` parameter can be used to
specify an alternative port when opening browser windows.

sandbox
^^^^^^^

Runs the experiment in sandbox mode using Heroku as a server.
An optional ``--verbose`` flag prints more detailed logs to the command line.
An optional ``--app <app>`` parameter specifies the experiment id. If not specified, a new
unique experiment experiment id is automatically generated.
An optional ``--archive <relative file path>`` parameter specifies an experiment archive
(previously created with ``dallinger export``) from which to pre-populate the database
before starting recruitment.

deploy
^^^^^^

Runs the experiment in live mode using Heroku as a server. An optional
``--verbose`` flag prints more detailed logs to the command line. An optional
``--bot`` flag forces the bot recruiter to be used, rather than the configured
recruiter. An optional ``--app <app>`` parameter specifies the experiment id,
if not specified, a new unique experiment id is automatically generated.
An optional ``--archive <relative file path>`` parameter specifies an experiment archive
(previously created with ``dallinger export``) from which to pre-populate the database
before starting recruitment.

logs
^^^^

Open the app's logs in Papertrail. A required ``--app <app>`` parameter
specifies the experiment by its id.

summary
^^^^^^^

Return a summary of an experiment. A required ``--app <app>`` parameter
specifies the experiment by its id.

export
^^^^^^

Download the database and partial server logs to a zipped folder within
the data directory of the experimental folder. Databases are stored in
CSV format. A required ``--app <app>`` parameter specifies the experiment by its
id. Use the optional ``--local`` flag if exporting a local experiment data.
An optional ``--no-scrub`` flag will stop the scrubbing of personally
identifiable information in the export. The scrubbing of PII is enabled by
default. It rewrites only ``participant.csv``. The other tables are exported as
they are, including the messages participants sent in real-time game sessions,
in ``realtime_event.csv``.

email-test
~~~~~~~~~~

Validate email settings derived from Dallinger Configuration and send a test
email if the configuration appears valid.

The test email will use ``dallinger_email_address`` as the sender and
``contact_email_on_error`` as the recipient.


compensate
~~~~~~~~~~

Compensate a worker a specific amount through their recruiter. This is useful if
something goes wrong with the experiment and you need to pay workers for their
wasted time.

Usage:
    * ``--recruiter`` (required) - The recruiter nickname or class name
    * ``--worker_id`` (required) - The worker's identifier
    * ``--dollars`` (required) - The amount to pay, in US dollars
    * ``--sandbox`` (optional flag) - Use sandbox mode
    * ``--email`` (optional) - An email address, which if present, will be
      used to notify the worker that they've been compensated


hibernate
^^^^^^^^^

Temporarily scales down the specified app to save money. All dynos are
removed and so are many of the add-ons. Hibernating apps are
non-functional. It is likely that the app will not be entirely free
while hibernating. To restore the app use ``awaken``. A required
``--app <app>`` parameter specifies the experiment by its id.

awaken
^^^^^^

Restore a hibernating app. A required ``--app <app>`` parameter specifies the
experiment by its id.

destroy
^^^^^^^

Tear down an experiment server. A required ``--app <app>`` parameter
specifies the experiment by its id.

hits
^^^^

List all studies/HITs for your recruiter account (defaulting to ``prolific``),
or for a specific dallinger experiment by ID.

To limit the output to studies associated with a Dallinger experiment, specify
the full experiment ID with the ``--app <app>`` flag.

apps
^^^^

List all running heroku apps associated with the currently logged in
heroku account. Returns the Dallinger app UID, app launch timestamp,
and heroku app url for each running app.

monitor
^^^^^^^

Monitor a live Dallinger experiment. A required ``--app <app>`` parameter
specifies the experiment by its id.

load
^^^^

Import database state from an exported zip file and leave the server
running until stopping the process with <control>-c.
A required ``--app <app>`` parameter specifies the experiment by its id.
An optional ``--verbose`` flag prints more detailed logs to the command line.
Use the optional ``--replay`` flag to start the experiment locally in replay
mode after loading the data into the local database.

setup
^^^^^

Create the Dallinger config file if it does not already exist.

uuid
^^^^

Generate a new unique identifier.

deployment-files
^^^^^^^^^^^^^^^^

Inspect or initialize ``deploy.toml`` experiment-file selection. See
:doc:`deploy_toml`.

``dallinger deployment-files list`` prints the planned destinations for
the current directory (add ``--json`` for machine-readable output).
``dallinger deployment-files init`` writes a starter ``deploy.toml`` and
refuses to overwrite an existing file.

rq_worker
^^^^^^^^^

Start an rq worker in the context of Dallinger.
This command can potentially be useful during the development/debugging process.
