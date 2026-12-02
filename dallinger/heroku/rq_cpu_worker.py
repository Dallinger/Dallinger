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
through. The job's process therefore waits for the non-daemon threads the
job started before it exits. Their time counts towards the job's timeout:
the worker kills the job's process, threads and all, 60 to 90 seconds after
it.

A CPU worker shares its dyno or container with the ordinary worker that
started it, and on shutdown it and its job's process can get ``SIGTERM``
more than once: Heroku sends it to every process, and the ordinary worker
passes it on. So the first ``SIGTERM`` or ``SIGINT`` makes the worker stop
after the running job, it ignores later ones, and the job's process ignores
both.
"""

import signal
import threading

from rq.worker import Worker, signal_name

from dallinger import db


class CPUWorker(Worker):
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

    def setup_work_horse_signals(self):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)

    def main_work_horse(self, job, queue):
        # The job's process must not use the worker's database connections.
        db.engine.dispose(close=False)
        super().main_work_horse(job, queue)

    def perform_job(self, *args, **kwargs):
        """Run the job, then wait for the non-daemon threads it started."""
        try:
            return super().perform_job(*args, **kwargs)
        finally:
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and not thread.daemon:
                    thread.join()
