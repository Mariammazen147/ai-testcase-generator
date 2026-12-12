Feature: Login with account lockout
  Generated test cases - review before adding to an automated suite.

  @TC-001 @AC-1 @high @functional @equivalence_partitioning
  Scenario: When they submit a valid email and password, they are redirected to their dashboard
    Given A registered user with an active account
    When they submit a valid email and password
    Then they are redirected to their dashboard

  @TC-002 @AC-2 @high @negative @equivalence_partitioning
  Scenario: Email: empty value is rejected
    Given all other fields contain valid values
    When I leave 'Email' empty
    And I submit the form
    Then submission is blocked and a validation message says that Email is required

  @TC-003 @AC-2 @high @negative @equivalence_partitioning
  Scenario: Email: invalid email format (missing '@') is rejected
    Given all other fields contain valid values
    When I enter 'user.example.com' in 'Email'
    And I submit the form
    Then the value is rejected with a message asking for a valid email

  @TC-004 @AC-2 @high @negative @equivalence_partitioning
  Scenario: Email: invalid email format (missing domain) is rejected
    Given all other fields contain valid values
    When I enter 'user@' in 'Email'
    And I submit the form
    Then the value is rejected with a message asking for a valid email

  @TC-005 @AC-2 @medium @negative @error_guessing
  Scenario: Email: spaces-only input is treated as empty
    Given all other fields contain valid values
    When I enter only spaces in 'Email'
    And I submit the form
    Then the value is rejected exactly like an empty Email

  @TC-006 @AC-3 @high @negative @equivalence_partitioning
  Scenario: Password: empty value is rejected
    Given all other fields contain valid values
    When I leave 'Password' empty
    And I submit the form
    Then submission is blocked and a validation message says that Password is required

  @TC-007 @AC-3 @high @boundary @boundary_value_analysis
  Scenario: Password: just below the minimum (7 characters) is rejected
    Given all other fields contain valid values
    When I enter a value of 7 characters in 'Password'
    And I submit
    Then the value is rejected with a validation message (allowed: 8 to 64 characters)

  @TC-008 @AC-3 @medium @boundary @boundary_value_analysis
  Scenario: Password: minimum (8 characters) is accepted
    Given all other fields contain valid values
    When I enter a value of 8 characters in 'Password'
    And I submit
    Then the value is accepted and the action completes

  @TC-009 @AC-3 @medium @boundary @boundary_value_analysis
  Scenario: Password: maximum (64 characters) is accepted
    Given all other fields contain valid values
    When I enter a value of 64 characters in 'Password'
    And I submit
    Then the value is accepted and the action completes

  @TC-010 @AC-3 @high @boundary @boundary_value_analysis
  Scenario: Password: just above the maximum (65 characters) is rejected
    Given all other fields contain valid values
    When I enter a value of 65 characters in 'Password'
    And I submit
    Then the value is rejected with a validation message (allowed: 8 to 64 characters)

  @TC-011 @AC-3 @medium @functional @equivalence_partitioning
  Scenario: Password: typical valid value (36 characters) is accepted
    Given all other fields contain valid values
    When I enter a value of 36 characters in 'Password'
    And I submit
    Then the value is accepted and the action completes

  @TC-012 @AC-3 @medium @negative @error_guessing
  Scenario: Password: spaces-only input is treated as empty
    Given all other fields contain valid values
    When I enter only spaces in 'Password'
    And I submit the form
    Then the value is rejected exactly like an empty Password

  @TC-013 @AC-4 @high @negative @equivalence_partitioning
  Scenario: When they submit the login form, the message "Invalid email or password" is shown without revealing...
    Given A user enters a wrong password
    When they submit the login form
    Then the message "Invalid email or password" is shown without revealing which field was wrong

  @TC-014 @AC-5 @high @functional @state_transition
  Scenario: 4 failed login attempts do not trigger the transition
    When I perform 4 consecutive failed login attempts
    And I check the resulting state
    Then no transition yet: the account is not locked

  @TC-015 @AC-5 @high @functional @state_transition
  Scenario: 5th failed login attempt triggers the transition
    When I perform 5 consecutive failed login attempts
    And I check the resulting state
    Then the account is locked for 15 minutes

  @TC-016 @AC-5 @high @boundary @boundary_value_analysis
  Scenario: Just before the 15 minutes limit (14 minutes 59 seconds)
    When I reach the situation in AC-5: After 5 consecutive failed login attempts, the account is locked for 15 minutes
    And I wait 14 minutes 59 seconds
    And I try the action again
    Then still in effect: the account is locked

  @TC-017 @AC-5 @high @boundary @boundary_value_analysis
  Scenario: Exactly at the 15 minutes limit
    When I reach the situation in AC-5: After 5 consecutive failed login attempts, the account is locked for 15 minutes
    And I wait 15 minutes
    And I try the action again
    Then the account is not locked any more; normal behaviour resumes

  @TC-018 @AC-6 @high @negative @state_transition
  Scenario: When the user submits the correct password, login is rejected and the message "Account locked. Try...
    Given the account is locked
    When the user submits the correct password
    Then login is rejected and the message "Account locked. Try again later" is shown

  @TC-019 @AC-7 @medium @functional @equivalence_partitioning
  Scenario: Verify: A successful login resets the failed-attempt counter to zero
    Given test data prepared for AC-7
    When I set up the situation described in AC-7
    And I exercise the behaviour: A successful login resets the failed-attempt counter to zero
    And I observe the system response
    Then A successful login resets the failed-attempt counter to zero

  @TC-020 @AC-3 @high @security @error_guessing
  Scenario: Password is masked and never exposed
    When I type a password in the password field
    And I inspect the field, the page URL and the network request
    Then characters are masked, and the password never appears in the URL, page source or logs

  @TC-021 @AC-2 @high @security @error_guessing
  Scenario: SQL injection text in an input field is handled safely
    When I enter ' OR '1'='1' -- in the email/username field
    And I enter any password
    And I submit
    Then login is refused with the normal error message; no database error or stack trace is shown

  @TC-022 @AC-1 @medium @negative @error_guessing
  Scenario: Double-clicking the submit button processes the request only once
    When I fill the form with valid data
    And I double-click the submit/confirm button quickly
    Then exactly one record/transaction is created; the button is disabled while the request is in progress

  @TC-023 @AC-4 @low @usability @error_guessing
  Scenario: Message "Invalid email or password" is clear and well placed
    When I trigger the situation in AC-4
    And I read the message shown
    Then the text matches the specification exactly, is easy to understand, is shown next to the related action and exposes no technical details

  @TC-024 @AC-6 @low @usability @error_guessing
  Scenario: Message "Account locked. Try again later" is clear and well placed
    When I trigger the situation in AC-6
    And I read the message shown
    Then the text matches the specification exactly, is easy to understand, is shown next to the related action and exposes no technical details
