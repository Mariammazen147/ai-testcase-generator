Feature: Money transfer between own accounts with limits
  Generated test cases - review before adding to an automated suite.

  @TC-001 @AC-1 @high @functional @equivalence_partitioning
  Scenario: When they transfer a valid amount from one to the other, both balances are updated and a...
    Given the customer has two active accounts
    When they transfer a valid amount from one to the other
    Then both balances are updated and a confirmation reference is shown

  @TC-002 @AC-2 @high @negative @equivalence_partitioning
  Scenario: Transfer amount: empty value is rejected
    Given all other fields contain valid values
    When I leave 'Transfer amount' empty
    And I submit the form
    Then submission is blocked and a validation message says that Transfer amount is required

  @TC-003 @AC-2 @high @boundary @boundary_value_analysis
  Scenario: Transfer amount: just below the minimum (9.99 EGP) is rejected
    Given all other fields contain valid values
    When I enter 9.99 EGP in 'Transfer amount'
    And I submit
    Then the value is rejected with a validation message (allowed: 10.00 to 50,000.00 EGP)

  @TC-004 @AC-2 @medium @boundary @boundary_value_analysis
  Scenario: Transfer amount: minimum (10.00 EGP) is accepted
    Given all other fields contain valid values
    When I enter 10.00 EGP in 'Transfer amount'
    And I submit
    Then the value is accepted and the action completes

  @TC-005 @AC-2 @medium @boundary @boundary_value_analysis
  Scenario: Transfer amount: maximum (50,000.00 EGP) is accepted
    Given all other fields contain valid values
    When I enter 50,000.00 EGP in 'Transfer amount'
    And I submit
    Then the value is accepted and the action completes

  @TC-006 @AC-2 @high @boundary @boundary_value_analysis
  Scenario: Transfer amount: just above the maximum (50,000.01 EGP) is rejected
    Given all other fields contain valid values
    When I enter 50,000.01 EGP in 'Transfer amount'
    And I submit
    Then the value is rejected with a validation message (allowed: 10.00 to 50,000.00 EGP)

  @TC-007 @AC-2 @medium @functional @equivalence_partitioning
  Scenario: Transfer amount: typical valid value (25,005.00 EGP) is accepted
    Given all other fields contain valid values
    When I enter 25,005.00 EGP in 'Transfer amount'
    And I submit
    Then the value is accepted and the action completes

  @TC-008 @AC-2 @medium @negative @error_guessing
  Scenario: Transfer amount: non-numeric input is rejected
    Given all other fields contain valid values
    When I enter 'abc' in 'Transfer amount'
    And I submit
    Then the value is rejected with a message that a number is required; nothing is saved

  @TC-009 @AC-3 @medium @boundary @boundary_value_analysis
  Scenario: Total of transfers in one day: maximum (100,000.00 EGP) is accepted
    Given all other fields contain valid values
    When I arrange that the total of transfers in one day reaches 100,000.00 EGP with this action
    And I submit
    Then the value is accepted and the action completes

  @TC-010 @AC-3 @high @boundary @boundary_value_analysis
  Scenario: Total of transfers in one day: just above the maximum (100,000.01 EGP) is rejected
    Given all other fields contain valid values
    When I arrange that the total of transfers in one day reaches 100,000.01 EGP with this action
    And I submit
    Then the value is rejected with a validation message (allowed: at most 100,000.00 EGP)

  @TC-011 @AC-3 @medium @functional @equivalence_partitioning
  Scenario: Total of transfers in one day: typical valid value (50,000.00 EGP) is accepted
    Given all other fields contain valid values
    When I arrange that the total of transfers in one day reaches 50,000.00 EGP with this action
    And I submit
    Then the value is accepted and the action completes

  @TC-012 @AC-4 @high @functional @decision_table
  Scenario: Decision table rule 1: all conditions true -> the transfer is completed
    Given the source balance is sufficient
    And the daily limit is not exceeded
    When the customer confirms the transfer
    Then the transfer is completed

  @TC-013 @AC-4 @high @negative @decision_table
  Scenario: Decision table rule 2: the source balance is not sufficient
    Given the source balance is not sufficient
    And the daily limit is not exceeded
    When the customer confirms the transfer
    Then the action is not completed ('the transfer is completed' does not happen) and the user is told why

  @TC-014 @AC-4 @high @negative @decision_table
  Scenario: Decision table rule 3: the daily limit is exceeded
    Given the source balance is sufficient
    And the daily limit is exceeded
    When the customer confirms the transfer
    Then the action is not completed ('the transfer is completed' does not happen) and the user is told why

  @TC-015 @AC-5 @high @negative @equivalence_partitioning
  Scenario: When the customer confirms the transfer, the transfer is rejected with the message "Insufficient...
    Given the source balance is lower than the amount
    When the customer confirms the transfer
    Then the transfer is rejected with the message "Insufficient balance"

  @TC-016 @AC-6 @medium @boundary @boundary_value_analysis
  Scenario: Amount: value with 2 decimal places (12.55) is accepted
    Given all other fields contain valid values
    When I enter 12.55 in 'Amount'
    And I submit
    Then the value is accepted and stored without rounding

  @TC-017 @AC-6 @high @boundary @boundary_value_analysis
  Scenario: Amount: value with 3 decimal places (12.555) is rejected
    Given all other fields contain valid values
    When I enter 12.555 in 'Amount'
    And I submit
    Then the value is rejected (at most 2 decimal places); it is not silently rounded

  @TC-018 @AC-7 @high @negative @equivalence_partitioning
  Scenario: Source and destination accounts: same value for both is rejected
    When I choose the same value for both: source and destination accounts
    And I submit
    Then the request is rejected with a message that the values must be different

  @TC-019 @AC-2 @medium @negative @error_guessing
  Scenario: Double-clicking the submit button processes the request only once
    When I fill the form with valid data
    And I double-click the submit/confirm button quickly
    Then exactly one record/transaction is created; the button is disabled while the request is in progress

  @TC-020 @AC-5 @low @usability @error_guessing
  Scenario: Message "Insufficient balance" is clear and well placed
    When I trigger the situation in AC-5
    And I read the message shown
    Then the text matches the specification exactly, is easy to understand, is shown next to the related action and exposes no technical details
