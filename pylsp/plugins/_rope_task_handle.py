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
    job_name: str = ''

    def __init__(self, count: Optional[int], report_iter: ContextManager):
        """Initialize the job set with count and report iterator."""
        self.count = count or 0
        self._report_iter = report_iter
        self._reporter = report_iter.__enter__()

    def started_job(self, name: Optional[str]) -> None:
        """Called when a job starts, sets the job name."""
        if name is not None:
            self.job_name = name

    def finished_job(self) -> None:
        """Called when a job finishes, increments done count and reports progress."""
        self.done += 1
        self._report()

    def check_status(self) -> None:
        """Check if the job set has been stopped."""
        # Stopping is handled by the parent task handle
        pass

    def get_percent_done(self) -> Optional[float]:
        """Calculate percentage completion if count is known."""
        if self.count == 0:
            return None
        return (self.done / self.count) * 100

    def increment(self) -> None:
        """
        Increment the number of tasks to complete.

        This is used if the number is not known ahead of time.
        """
        self.count += 1

    def _report(self):
        """Internal method to report progress through the context manager."""
        if self._reporter is not None:
            self._reporter(self.job_name, self.get_percent_done() or 0)


class PylspTaskHandle(BaseTaskHandle):
    name: str
    observers: List
    job_sets: List[PylspJobSet]
    stopped: bool
    workspace: Workspace
    _report: Callable[[str, str], None]

    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self.job_sets = []
        self.observers = []

    def create_jobset(self, name="JobSet", count: Optional[int] = None):
        report_iter = self.workspace.report_progress(
            name, None, None, skip_token_initialization=True
        )
        result = PylspJobSet(count, report_iter)
        self.job_sets.append(result)
        self._inform_observers()
        return result

    def stop(self) -> None:
        pass

    def current_jobset(self) -> Optional[BaseJobSet]:
        pass

    def add_observer(self) -> None:
        pass

    def is_stopped(self) -> bool:
        pass

    def get_jobsets(self) -> Sequence[BaseJobSet]:
        pass

    def _inform_observers(self) -> None:
        for observer in self.observers:
            observer()
