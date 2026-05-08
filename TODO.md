# TODO

- [x] Inspect current notification endpoint and telegram deposit sending flow.

- [x] Fix `/api/deposit` telegram sending so admin always receives message/buttons (handle async correctly; remove broken BackgroundTasks usage).

- [ ] Fix Telegram inline callback handlers (`callback_approve`, `callback_reject`) to never hang: always `answer_callback_query` in finally and log exceptions.
- [x] Fix `/api/notifications` to return JSON-safe objects (not raw SQLAlchemy models) so frontend can render.

- [x] Update `templates/index.html` `checkUpdates()` to reload when new notifications exist.

- [ ] Run server / basic manual test steps.

