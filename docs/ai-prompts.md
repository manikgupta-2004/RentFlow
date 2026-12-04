# AI prompts

The prompts you actually used, in the order you used them, grouped by what you were trying to achieve. For each significant one: what you asked, what you got back, and what you had to correct.

Include at least one prompt that produced something wrong, and what you did about it.

If you did not use AI at all, say so here, and describe your process instead.

## Session 1 — Project inspection, architecture, and schema setup

### Prompt
Provided the Master Prompt for BUSY Infotech Assignment 07 (RentFlow) and asked the assistant to inspect the workspace, locate the assignment ZIP/templates, confirm the stack, propose the directory structure and MySQL schema, and start Session 1 without jumping ahead.

### What you got
The assistant inspected `/Users/manikgupta/Desktop/RentFlow`, found it empty, checked `~/Desktop`, `~/Downloads`, and `~/Documents`, and paused before creating files so the supplied templates wouldn't be overwritten. It also proposed the directory structure, 7-table MySQL schema, and Flask/Bootstrap architecture.

### What you corrected
Pointed the assistant directly to `/Users/manikgupta/Downloads/takehome-07-property-rental` (and shared the assignment email screenshots) because the extracted starter folder was named `takehome-07-property-rental` rather than `RentFlow` or a `.zip`. Once pointed there, the assistant copied the starter files (`README.md`, `SUBMISSION.md`, `.gitignore`, and `docs/` templates) into `/Users/manikgupta/Desktop/RentFlow` and proceeded with Session 1 scaffolding.

## Session 2 — Authentication, RBAC, and unit management

### Prompt
Asked the assistant to start Session 2: implement registration/login, bcrypt hashing, JWT auth, manager/contractor RBAC middleware, login UI, unit CRUD + archive/restore, and role restriction tests.

### What you got
The assistant implemented `backend/app/auth/` (`decorators.py`, `routes.py`), `backend/app/units/routes.py`, the login and role-aware units UI (`frontend/index.html`, `frontend/dashboard.html`, `frontend/js/*`, `frontend/css/styles.css`), and `backend/tests/test_session2_auth_units.py`.

### What you corrected
The first test run failed with `AttributeError: 'FakeCursor' object has no attribute '_user_seq'` in the test stub (`self._user_seq` vs `self.store._user_seq`), and emitted `datetime.utcnow()` deprecation warnings on Python 3.13. Corrected both in `test_session2_auth_units.py` and expanded test coverage to 6 passing tests.
