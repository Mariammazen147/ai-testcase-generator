# Money transfer between own accounts with limits

As a bank customer, I want to transfer money between my own accounts
so that I can manage my balances without visiting a branch.

## Acceptance Criteria

1. Given the customer has two active accounts, when they transfer a valid amount from one to the other, then both balances are updated and a confirmation reference is shown.
2. The transfer amount is required and must be between 10 and 50,000 EGP per transaction.
3. The total of transfers in one day must not exceed 100,000 EGP.
4. Given the source balance is sufficient and the daily limit is not exceeded, when the customer confirms the transfer, then the transfer is completed.
5. Given the source balance is lower than the amount, when the customer confirms the transfer, then the transfer is rejected with the message "Insufficient balance".
6. The amount accepts at most 2 decimal places.
7. Source and destination accounts must be different.
