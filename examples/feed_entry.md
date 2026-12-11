# Daily feed entry form for a poultry house

As a farm supervisor, I want to record the feed delivered to each poultry house every day
so that feed consumption per bird can be tracked.

## Acceptance Criteria

1. Given the supervisor is logged in, when they select a house, enter the feed type and quantity and save, then the entry appears in today's feed log.
2. House is required.
3. Feed type is required and must be one of Starter, Grower or Finisher.
4. Quantity (kg) is required and must be between 1 and 5,000.
5. Quantity accepts at most 1 decimal place.
6. Entry date cannot be in the future.
7. Only one entry per house and feed type per day is allowed; a duplicate shows "Entry already exists for today".
8. Given an entry was saved, when the supervisor edits it after 24 hours, then the change is rejected because the record is locked.
