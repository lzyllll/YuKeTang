from __future__ import annotations

from textual.app import App

from .course_tree import WatchVideosCourseTreeMixin
from .exercise import WatchVideosExerciseMixin
from .login import WatchVideosLoginMixin
from .ui import WatchVideosUiMixin
from .watch import WatchVideosWatchMixin

class WatchVideosTextualApp(
    WatchVideosUiMixin,
    WatchVideosCourseTreeMixin,
    WatchVideosLoginMixin,
    WatchVideosExerciseMixin,
    WatchVideosWatchMixin,
    App[None],
):
    pass


def main() -> None:
    WatchVideosTextualApp().run()
