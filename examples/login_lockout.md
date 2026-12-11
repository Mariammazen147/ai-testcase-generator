# Login with account lockout

As a registered customer, I want to log in with my email and password
so that I can access my account securely.

## Acceptance Criteria

1. Given a registered user with an active account, when they submit a valid email and password, then they are redirected to their dashboard.
2. Email is required and must be a valid email address.
3. Password is required and must be 8-64 characters long.
4. Given a user enters a wrong password, when they submit the login form, then the message "Invalid email or password" is shown without revealing which field was wrong.
5. After 5 consecutive failed login attempts, the account is locked for 15 minutes.
6. Given the account is locked, when the user submits the correct password, then login is rejected and the message "Account locked. Try again later" is shown.
7. A successful login resets the failed-attempt counter to zero.
