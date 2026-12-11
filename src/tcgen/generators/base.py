"""The interface every generator implements, and the errors that trigger the fallback."""

from typing import Protocol

from tcgen.models import TestCaseDraft
from tcgen.parsing import Story


class ProviderError(Exception):
    """The model could not be reached or answered with an HTTP / protocol error."""


class InvalidModelOutput(Exception):
    """The model answered, but even after one repair attempt the JSON was not valid."""


class Generator(Protocol):
    name: str

    def generate(self, story: Story) -> list[TestCaseDraft]: ...
