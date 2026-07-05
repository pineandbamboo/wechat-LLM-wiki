"""Python version compatibility helpers.

Keeps the codebase runnable on Python 3.10 (Ubuntu 22.04 LTS default)
while using native stdlib features on newer interpreters.
"""

try:  # Python >= 3.11
    from enum import StrEnum
except ImportError:  # pragma: no cover - exercised only on Python 3.10
    from enum import Enum

    class StrEnum(str, Enum):  # type: ignore[no-redef]
        """Minimal backport of :class:`enum.StrEnum` for Python 3.10.

        Matches the 3.11 behaviour used by this project: members are
        strings and ``str(member)`` returns the raw value.
        """

        def __str__(self) -> str:
            return str(self.value)


__all__ = ["StrEnum"]
