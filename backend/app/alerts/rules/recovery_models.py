"""Read-only proof of exactly correlated, committed local evaluations."""

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, Preview

OUTCOME_PAGE = 20
OUTCOME_START_MAX = 111_000


class SavedOutcome(ClosedModel):
    preview: Preview
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def committed(self):
        if self.preview.state != "applied" or self.preview.result is None:
            raise ValueError("Only an exactly correlated committed outcome is returned.")
        return self


class SavedOutcomePage(ClosedModel):
    records: list[Preview] = Field(max_length=OUTCOME_PAGE)
    start: int = Field(ge=0, le=OUTCOME_START_MAX)
    next_start: int
    limited: bool
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def coherent(self):
        if self.start % OUTCOME_PAGE or self.next_start not in (-1, self.start + OUTCOME_PAGE):
            raise ValueError("Use a bounded saved-outcome page.")
        if self.next_start > OUTCOME_START_MAX:
            raise ValueError("The saved-outcome page exceeds retained duties.")
        ids = [entry.id for entry in self.records]
        if len(set(ids)) != len(ids) or any(
            entry.state != "applied" or entry.result is None for entry in self.records
        ):
            raise ValueError("Only distinct correlated committed outcomes are returned.")
        return self
