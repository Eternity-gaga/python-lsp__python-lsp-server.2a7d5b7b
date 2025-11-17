from __future__ import annotations

import logging
from typing import Callable, ContextManager, List, Optional, Sequence

from rope.base.taskhandle import BaseJobSet, BaseTaskHandle

from pylsp.workspace import Workspace

log = logging.getLogger(__name__)
Report = Callable[[str, int], None]


class PylspJobSet(BaseJobSet):
    count: int = 0
    done: int = 0
    _reporter: Report
    _report_iter: ContextManager
    job_name: str = ""

    def __init__(self, count: Optional[int], report_iter: ContextManager):
        if count is not None:
            self.count = count
        self._reporter = report_iter.__enter__()
        self._report_iter = report_iter

    def started_job(self, name: Optional[str]) -> None:
        if name:
            self.job_name = name

    def finished_job(self) -> None:
        self.done += 1
        if self.get_percent_done() is not None and int(self.get_percent_done()) >= 100:
            if self._report_iter is None:
                return
            self._report_iter.__exit__(None, None, None)
            self._report_iter = None
        else:
            self._report()

    def check_status(self) -> None:
        pass

    def get_percent_done(self) -> Optional[float]:
        if self.count == 0:
            return 0
        return (self.done / self.count) * 100

    def increment(self) -> None:
        """
        Increment the number of tasks to complete.

        This is used if the number is not known ahead of time.
        """
        self.count += 1
        self._report()

    def _report(self):
        percent = int(self.get_percent_done())
        message = f"{self.job_name} {self.done}/{self.count}"
        log.debug(f"Reporting {message} {percent}%")
        self._reporter(message, percent)


class PylspTaskHandle(BaseTaskHandle):
    name: str
    observers: List
    job_sets: List[PylspJobSet]
    stopped: bool
    workspace: Workspace
    _report: Callable[[str, str], None]

    def __init__(self, workspace: Workspace):
        """Initialize the task handle with workspace and empty state"""
        self.workspace = workspace
        self.name = "PylspTask"
        self.observers = []
        self.job_sets = []
        self.stopped = False
        self._report = lambda msg, percent: None

    def create_jobset(self, name='JobSet', count: Optional[int]=None):
        """Create a new job set with the given name and optional count"""
        report_iter = self.workspace._report_progress(name)
        job_set = PylspJobSet(count, report_iter)
        job_set.job_name = name
        self.job_sets.append(job_set)
        return job_set

    def stop(self) -> None:
        """Stop all jobs and notify observers"""
        self.stopped = True
        self._inform_observers()

    def current_jobset(self) -> Optional[BaseJobSet]:
        """Return the most recently created job set"""
        if not self.job_sets:
            return None
        return self.job_sets[-1]

    def add_observer(self) -> None:
        """Add an observer to be notified of changes"""
        # In the context of pylsp, observers are typically added through other means
        pass

    def is_stopped(self) -> bool:
        """Return whether the task has been stopped"""
        return self.stopped

    def get_jobsets(self) -> Sequence[BaseJobSet]:
        """Return all job sets"""
        return self.job_sets

    def _inform_observers(self) -> None:
        """Notify all observers of changes"""
        for observer in self.observers:
            try:
                observer()
            except Exception:
                log.exception("Error informing observer")
