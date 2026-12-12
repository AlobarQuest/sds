"""The app's reply to a health read, judged by its status alone (D-154; rule 30).

A reply of 200 is passed, and any other status is failed: a 500, a 404, a redirect, and a 503 the
guard gives back after its tries alike. The reply's body is never read and never kept, so nothing
the app writes there can change the answer or reach a reason. A failed reason names the status.
"""

from http import HTTPStatus

from sds.checks.result import Answer
from sds.modules.health.answers import HealthAnswer


def answer_for(status: int) -> HealthAnswer:
    """What a reply with `status` comes to."""
    if status == HTTPStatus.OK:
        return HealthAnswer(Answer.PASSED)
    return HealthAnswer(Answer.FAILED, reason=f"the app answered {status}, not {HTTPStatus.OK}")
