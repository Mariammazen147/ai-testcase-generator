# Daily stock receipt form for a warehouse

As a warehouse clerk, I want to record the goods received in each storage zone every day
so that stock levels stay accurate.

## Acceptance Criteria

1. Given the clerk is logged in, when they select a zone, enter the product category and quantity and save, then the entry appears in today's receipt log.
2. Zone is required.
3. Product category is required and must be one of Electronics, Clothing or Groceries.
4. Quantity (kg) is required and must be between 1 and 5,000.
5. Quantity accepts at most 1 decimal place.
6. Receipt date cannot be in the future.
7. Only one entry per zone and product category per day is allowed; a duplicate shows "Entry already exists for today".
8. Given an entry was saved, when the clerk edits it after 24 hours, then the change is rejected because the record is locked.
