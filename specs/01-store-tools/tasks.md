# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R1): Write the order-ID tests | Files: tests/test_store.py | Done when: 4 tests run and fail (no copilot/store.py yet)
- [x] 2 (R1): Build `normalize_order_id()` | Files: copilot/store.py | Done when: task 1 tests pass
- [x] 3 (R5): Write the masking tests | Files: tests/test_safety.py | Done when: 5 tests run and fail (no copilot/safety.py yet)
- [x] 4 (R5): Build `mask_pii()` | Files: copilot/safety.py | Done when: task 3 tests pass, including "Order QB-1001 costs 3020" unchanged
- [x] 5 (R2, R3, R4, R6): Write the lookup tests (order fields, masked phone, notes, product search) | Files: tests/test_store.py | Done when: 10 tests run and fail
- [x] 6 (R2, R3, R4, R6): Build `Store.__init__`, `get_order()` and `find_products()` | Files: copilot/store.py | Done when: task 5 tests pass
- [x] 7 (R7, R8, R9, R10): Write the refund-eligibility tests | Files: tests/test_store.py | Done when: 11 tests run and fail
- [x] 8 (R7, R8, R9, R10): Build the eligibility part of `check_refund()` | Files: copilot/store.py | Done when: task 7 tests pass
- [ ] 9 (R11, R12): Write the time-limit and amount tests (day 0/1/2, day 7/8, fee never refunded) | Files: tests/test_store.py | Done when: 7 tests run and fail
- [ ] 10 (R11, R12): Add the day limit and amount to `check_refund()` | Files: copilot/store.py | Done when: task 9 tests pass
- [ ] 11 (R13, R14): Write the issue-refund tests (one refund per line, re-check, numbers, refused uses no number) | Files: tests/test_store.py | Done when: 5 tests run and fail
- [ ] 12 (R13, R14): Build `issue_refund()` and `list_refunds()` | Files: copilot/store.py | Done when: task 11 tests pass
- [ ] 13 (R15, R16, R17): Write the ticket tests (summary, category, priority, order ID, numbering) | Files: tests/test_store.py | Done when: 7 tests run and fail
- [ ] 14 (R15, R16, R17): Build `create_ticket()` and `list_tickets()` | Files: copilot/store.py | Done when: task 13 tests pass
- [ ] 15 (R18): Write and build the two-stores test | Files: tests/test_store.py, copilot/store.py | Done when: two stores share no tickets or refunds and both start empty
- [ ] 16: Try the 6 hand checks from the plan by hand | Files: (none) | Done when: every expected result matches
- [ ] Last: run `python -m pytest`, set the spec status to Done | Done when: all tests are green
