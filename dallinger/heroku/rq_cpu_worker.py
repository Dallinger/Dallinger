"""The RQ worker that ``dallinger_heroku_worker --cpu`` runs.

A CPU worker runs jobs from the CPU queues one at a time, each in a process
it forks for that job. That is how RQ enforces a job's ``job_timeout`` even
while the job computes without waiting on the network or the database: the
job's process gets ``SIGALRM`` when the timeout expires. If it is still
running 60 seconds later, the worker kills it at its next check, which RQ
makes every ``job_monitoring_interval`` (30 seconds by default), so 60 to 90
seconds after the timeout. A gevent worker can't stop such a job, because
its timeouts fire only when the job yields. So, unlike
``rq_gevent_worker``, this module doesn't monkey-patch, and the worker and
its jobs don't use gevent.

RQ ends the job's process with ``os._exit``, which, unlike a normal exit,
doesn't wait for the process's other threads, so it would stop a thread
the job started, such as one that saves a file in the background, part way
through. So the job only finishes once the non-daemon threads it started
have finished, within its timeout: a thread still running at the timeout,
such as an idle thread pool the job didn't shut down, fails the job.

A job's process starts as a copy of the worker, and whatever it loads is
lost when it exits. So without help, every job configures SQLAlchemy's
mappers, imports modules, compiles its SQL statements and so on afresh,
which can add most of a second to each job. Before it forks the first job's
process, the worker therefore calls the experiment's
``cpu_worker_warm_up``, which can load modules and run queries once for all
jobs, and then configures the mappers. It waits for the first job because
the experiment's tables may not exist yet when the worker starts.

A CPU worker shares its dyno or container with the ordinary worker that
started it, and on shutdown it and its job's process can get ``SIGTERM``
more than once: Heroku sends it to every process, and the ordinary worker
passes it on. So the first ``SIGTERM`` or ``SIGINT`` makes the worker stop
after the running job, it ignores later ones, and the job's process ignores
both.
"""

import gc
import signal
import threading

from rq.worker import Worker, signal_name
from sqlalchemy.orm import configure_mappers

from dallinger import db
from dallinger.utils import get_exp_klass


class CPUWorker(Worker):
    warmed_up = False

    def __init__(self, *args, startup_watchdog=None, **kwargs):
        self.startup_watchdog = startup_watchdog
        super().__init__(*args, **kwargs)

    def register_birth(self):
        super().register_birth()
        if self.startup_watchdog is not None:
            self.startup_watchdog.kill(block=False)

    def subscribe(self):
        """Start no thread for RQ's worker commands: a fork while another
        thread holds a lock can deadlock the job's process."""

    def request_force_stop(self, signum, frame):
        self.log.debug(
            "Worker %s: ignoring %s, stopping after the running job",
            self.name,
            signal_name(signum),
        )

    def execute_job(self, job, queue):
        if not self.warmed_up:
            self.warm_up()
        return super().execute_job(job, queue)

    def warm_up(self):
        """Run the experiment's ``cpu_worker_warm_up`` and configure the
        SQLAlchemy mappers, then freeze what they loaded, so that each job's
        process starts with it already loaded."""
        self.warmed_up = True
        try:
            exp_klass = get_exp_klass()
            if exp_klass is not None:
                exp_klass.cpu_worker_warm_up()
        except Exception:
            self.log.exception(
                "The experiment's cpu_worker_warm_up failed; "
                "jobs will load what it would have loaded themselves"
            )
        try:
            # With many models, configuring the mappers can take most of a
            # second, which every job would otherwise spend again.
            configure_mappers()
        except Exception:
            self.log.exception("Configuring the SQLAlchemy mappers failed")
        finally:
            db.session.remove()
            db.engine.dispose()
        others = [
            t.name for t in threading.enumerate() if t is not threading.current_thread()
        ]
        if others:
            self.log.warning(
                "The CPU worker has threads after warming up (%s); forking "
                "while one holds a lock can deadlock a job's process",
                ", ".join(others),
            )
        # Freezing stops garbage collection in a job's process scanning the
        # inherited objects, so fewer of their memory pages get copied.
        gc.collect()
        gc.freeze()

    def setup_work_horse_signals(self):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)

    def main_work_horse(self, job, queue):
        # The job's process must not use the worker's database connections.
        db.engine.dispose(close=False)
        super().main_work_horse(job, queue)

    def perform_job(self, job, *args, **kwargs):
        """Run the job, then wait for the non-daemon threads it started,
        within the job's timeout."""
        perform = job.perform

        def perform_and_join_threads():
            try:
                return perform()
            finally:
                _join_job_threads()

        job.perform = perform_and_join_threads
        return super().perform_job(job, *args, **kwargs)


def _join_job_threads():
    for thread in threading.enumerate():
        if thread is not threading.current_thread() and not thread.daemon:
            thread.join()
