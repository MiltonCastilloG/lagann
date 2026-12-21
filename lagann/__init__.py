"""Lagann: minimalistic multi-project worktree and skills hub."""


class LagannError(Exception):
    """Expected/known error surfaced as lean JSON with exit code 1."""


class LagannPause(Exception):
    """Pause for user action (conflict/uncommitted) surfaced with exit code 2."""

    def __init__(self, status: str, payload: dict) -> None:
        super().__init__(payload.get("message", status))
        self.status = status
        self.payload = payload
