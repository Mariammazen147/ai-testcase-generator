Feature: Daily stock receipt form for a warehouse
  Generated test cases - review before adding to an automated suite.

  @TC-001 @AC-1 @high @functional @equivalence_partitioning
  Scenario: When they select a zone, enter the product category and quantity and save, the entry appears in...
    Given the clerk is logged in
    When they select a zone, enter the product category and quantity and save
    Then the entry appears in today's receipt log

  @TC-002 @AC-2 @high @negative @equivalence_partitioning
  Scenario: Zone: empty value is rejected
    Given all other fields contain valid values
    When I leave 'Zone' empty
    And I submit the form
    Then submission is blocked and a validation message says that Zone is required

  @TC-003 @AC-3 @high @negative @equivalence_partitioning
  Scenario: Product category: empty value is rejected
    Given all other fields contain valid values
    When I leave 'Product category' empty
    And I submit the form
    Then submission is blocked and a validation message says that Product category is required

  @TC-004 @AC-3 @medium @functional @equivalence_partitioning
  Scenario: Product category: allowed value 'Electronics' is accepted
    Given all other fields contain valid values
    When I select 'Electronics' for 'Product category'
    And I submit the form
    Then the entry is saved with Product category = 'Electronics'

  @TC-005 @AC-3 @medium @functional @equivalence_partitioning
  Scenario: Product category: allowed value 'Clothing' is accepted
    Given all other fields contain valid values
    When I select 'Clothing' for 'Product category'
    And I submit the form
    Then the entry is saved with Product category = 'Clothing'

  @TC-006 @AC-3 @medium @functional @equivalence_partitioning
  Scenario: Product category: allowed value 'Groceries' is accepted
    Given all other fields contain valid values
    When I select 'Groceries' for 'Product category'
    And I submit the form
    Then the entry is saved with Product category = 'Groceries'

  @TC-007 @AC-3 @high @negative @equivalence_partitioning
  Scenario: Product category: value outside the allowed list is rejected
    Given all other fields contain valid values
    When I send a value that is not in the list (Electronics, Clothing, Groceries), e.g. 'Other' (use the API or edit the request if the UI only offers a dropdown)
    And I submit
    Then the value is rejected; only Electronics, Clothing, Groceries are accepted

  @TC-008 @AC-4 @high @negative @equivalence_partitioning
  Scenario: Quantity: empty value is rejected
    Given all other fields contain valid values
    When I leave 'Quantity' empty
    And I submit the form
    Then submission is blocked and a validation message says that Quantity is required

  @TC-009 @AC-4 @high @boundary @boundary_value_analysis
  Scenario: Quantity: just below the minimum (0.9 kg) is rejected
    Given all other fields contain valid values
    When I enter 0.9 kg in 'Quantity'
    And I submit
    Then the value is rejected with a validation message (allowed: 1.0 to 5,000.0 kg)

  @TC-010 @AC-4 @medium @boundary @boundary_value_analysis
  Scenario: Quantity: minimum (1.0 kg) is accepted
    Given all other fields contain valid values
    When I enter 1.0 kg in 'Quantity'
    And I submit
    Then the value is accepted and the action completes

  @TC-011 @AC-4 @medium @boundary @boundary_value_analysis
  Scenario: Quantity: maximum (5,000.0 kg) is accepted
    Given all other fields contain valid values
    When I enter 5,000.0 kg in 'Quantity'
    And I submit
    Then the value is accepted and the action completes

  @TC-012 @AC-4 @high @boundary @boundary_value_analysis
  Scenario: Quantity: just above the maximum (5,000.1 kg) is rejected
    Given all other fields contain valid values
    When I enter 5,000.1 kg in 'Quantity'
    And I submit
    Then the value is rejected with a validation message (allowed: 1.0 to 5,000.0 kg)

  @TC-013 @AC-4 @medium @functional @equivalence_partitioning
  Scenario: Quantity: typical valid value (2,500.5 kg) is accepted
    Given all other fields contain valid values
    When I enter 2,500.5 kg in 'Quantity'
    And I submit
    Then the value is accepted and the action completes

  @TC-014 @AC-4 @medium @negative @error_guessing
  Scenario: Quantity: non-numeric input is rejected
    Given all other fields contain valid values
    When I enter 'abc' in 'Quantity'
    And I submit
    Then the value is rejected with a message that a number is required; nothing is saved

  @TC-015 @AC-5 @medium @boundary @boundary_value_analysis
  Scenario: Quantity: value with 1 decimal place (12.5) is accepted
    Given all other fields contain valid values
    When I enter 12.5 in 'Quantity'
    And I submit
    Then the value is accepted and stored without rounding

  @TC-016 @AC-5 @high @boundary @boundary_value_analysis
  Scenario: Quantity: value with 2 decimal places (12.55) is rejected
    Given all other fields contain valid values
    When I enter 12.55 in 'Quantity'
    And I submit
    Then the value is rejected (at most 1 decimal place); it is not silently rounded

  @TC-017 @AC-6 @medium @boundary @boundary_value_analysis
  Scenario: Receipt date: today's date is accepted
    Given all other fields contain valid values
    When I set 'Receipt date' to today's date
    And I submit
    Then the entry is accepted

  @TC-018 @AC-6 @high @boundary @boundary_value_analysis
  Scenario: Receipt date: tomorrow's date is rejected
    Given all other fields contain valid values
    When I set 'Receipt date' to tomorrow's date
    And I submit
    Then the entry is rejected with a message that Receipt date cannot be in the future

  @TC-019 @AC-6 @medium @negative @error_guessing
  Scenario: Receipt date: impossible calendar date is rejected
    Given all other fields contain valid values
    When I enter 31/02 of the current year in 'Receipt date'
    And I submit
    Then the date is rejected as invalid; nothing is saved

  @TC-020 @AC-7 @high @negative @equivalence_partitioning
  Scenario: Duplicate record is rejected
    When I create a valid record as described in AC-7
    And I create a second record with the same key values
    And I submit
    Then the duplicate is rejected and no second record is created; the message "Entry already exists for today" is shown

  @TC-021 @AC-8 @high @negative @state_transition
  Scenario: When the clerk edits it after 24 hours, the change is rejected because the record is locked
    Given an entry was saved
    When the clerk edits it after 24 hours
    Then the change is rejected because the record is locked

  @TC-022 @AC-8 @high @boundary @boundary_value_analysis
  Scenario: Just before the 24 hours limit (23 hours 59 minutes)
    When I reach the situation in AC-8: an entry was saved
    And I wait 23 hours 59 minutes
    And I try the action again
    Then the time rule is not triggered yet, so this does not happen: the change is rejected because the record is locked

  @TC-023 @AC-8 @high @boundary @boundary_value_analysis
  Scenario: Exactly at the 24 hours limit
    When I reach the situation in AC-8: an entry was saved
    And I wait 24 hours
    And I try the action again
    Then the change is rejected because the record is locked

  @TC-024 @AC-1 @medium @negative @error_guessing
  Scenario: Double-clicking the submit button processes the request only once
    When I fill the form with valid data
    And I double-click the submit/confirm button quickly
    Then exactly one record/transaction is created; the button is disabled while the request is in progress

  @TC-025 @AC-1 @medium @negative @error_guessing
  Scenario: Expired session while the form is open
    When I open the form and fill it with valid data
    And I let the session expire (or delete the session cookie)
    And I submit
    Then the user is sent to the login page and no partial data is saved

  @TC-026 @AC-7 @low @usability @error_guessing
  Scenario: Message "Entry already exists for today" is clear and well placed
    When I trigger the situation in AC-7
    And I read the message shown
    Then the text matches the specification exactly, is easy to understand, is shown next to the related action and exposes no technical details
