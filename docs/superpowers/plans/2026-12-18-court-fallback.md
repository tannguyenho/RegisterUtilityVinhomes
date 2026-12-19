# Court Fallback & Prioritised Slots Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** At the opening instant, POST straight from a candidate list frozen at arm time (slots in priority order × courts in Vinhomes order), move to the next candidate on each explicit 4xx, and keep Vinhomes' rejection reason.

**Architecture:** `POST /api/jobs` reads Vinhomes once and freezes `candidates` on the job. The worker skips every read before the first POST, builds each payload locally, walks the candidates sequentially through the existing stop gate (now re-openable after a 4xx), then classifies leftovers with one `places` re-read per slot. Jobs without `candidates` (legacy rows) keep today's code path untouched.

**Tech Stack:** FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, `requests`; React 18 + TypeScript + Vite; `unittest` with in-memory SQLite.

**Spec:** `docs/superpowers/specs/2026-12-18-court-fallback-design.md`

## Global Constraints

- Never two POSTs in flight; never a POST after an ambiguous response (`UnknownSubmissionError`, non-success 2xx envelope) — those stay `manual_review`.
- A new POST is allowed only after `BookingRejectedError` (explicit 4xx other than 401).
- `MAX_SUBMISSIONS = 20` POSTs per job; `GRACE_SECONDS = 60` from `fire_at`; `ROUND_PAUSE_SECONDS = 1.0`; `MAX_SLOTS = 5`; `MAX_CANDIDATES = 20`.
- `BOOKING_FIRE_OFFSET_MS` env, default `0`, clamped to `[-2000, 2000]`.
- Upstream reason kept only as `message` ≤200 chars (control chars stripped) and `code`/`error` ≤40 chars. Never log payload, checksum, token, headers, full body.
- No new job state. User-facing strings for states live in `frontend/src/copy.ts`; second person "bạn".
- UI targets ≥44px; `:hover` only inside `@media (hover: hover)`; selection order shown as a number, not colour.
- Tests never hit the network: mock `VinhomesClient` methods or `_request`/`http.request`.
- Production schema only through a new Alembic revision `20261218_0004`.

## Review Focus

1. Stop pressed while a rejected POST is returning → next POST must not start; job `cancelled` with a message that says requests *were* sent. (Task 4 test `test_stop_between_posts_sends_no_more`.)
2. Vinhomes answers 4xx with an HTML or empty body → still a clean rejection with empty reason, not a crash or `manual_review`. (Task 1 test `test_rejection_without_json_body_has_empty_reason`.)
3. Worker restarts mid-run after some rejections → `submitting` row becomes `manual_review` (unchanged); a `running` row recovered to `retry_wait` must not resend candidates already marked `taken`. (Task 4 test `test_recovered_job_skips_taken_candidates`.)
4. Target date not readable at arm time (HTTP 400 before opening) → candidates built from today's catalog with `from_time` shifted to the target date. (Task 3 test `test_fallback_date_shifts_from_time`.)
5. Old config rows / old clients sending only `time_constraint_id` → treated as a one-slot list, `place_mode="exact"`. (Task 2 test `test_legacy_single_slot_config_round_trips`.)

---

### Task 1: Client — rejection reason and local payload builder

**Files:**
- Modify: `backend/vinhomes_client.py`
- Test: `tests/test_court_fallback.py` (new; class `ClientRejectionTests`)

**Interfaces:**
- Produces:
  - `class BookingRejectedError(BookingError)` with attributes `status_code: int`, `upstream_code: str | None`, `upstream_message: str | None`; `str(exc) == "Vinhomes Resident rejected the booking request (HTTP {status})" + (f': "{message}"' if message else "")`.
  - `VinhomesClient.build_prepared(*, booking_date: str, timezone_name: str, utility_id: int, resident_ticket: int, time_constraint_id: int, place_id: int, selection: dict[str, Any]) -> PreparedBooking` — `@staticmethod`, no I/O, same payload shape and `_checksum` as `prepare_booking`.

- [ ] **Step 1: Write failing tests**

```python
class ClientRejectionTests(unittest.TestCase):
    def _post_with(self, status, body, content_type="application/json"):
        client = VinhomesClient(access_token="a")
        response = requests.Response()
        response.status_code = status
        response._content = body.encode()
        response.headers["content-type"] = content_type
        client.http.request = Mock(return_value=response)
        return client

    def test_rejection_keeps_trimmed_upstream_reason(self):
        long = "Sân đã được đặt " + "x" * 400
        client = self._post_with(400, json.dumps({"code": "BOOKED", "message": long + "\n"}))
        with self.assertRaises(BookingRejectedError) as ctx:
            client._request("POST", "/utility/v0/customer-utility/booking", retry_safe=False, json={})
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.upstream_code, "BOOKED")
        self.assertLessEqual(len(ctx.exception.upstream_message), 200)
        self.assertTrue(ctx.exception.upstream_message.startswith("Sân đã được đặt"))
        self.assertNotIn("\n", ctx.exception.upstream_message)

    def test_rejection_without_json_body_has_empty_reason(self):
        client = self._post_with(403, "<html>nope</html>", "text/html")
        with self.assertRaises(BookingRejectedError) as ctx:
            client._request("POST", "/x", retry_safe=False, json={})
        self.assertIsNone(ctx.exception.upstream_message)
        self.assertIsNone(ctx.exception.upstream_code)

    def test_unauthorized_post_is_still_unknown_submission(self):
        client = self._post_with(401, "{}")
        with self.assertRaises(UnknownSubmissionError):
            client._request("POST", "/x", retry_safe=False, json={})

    def test_build_prepared_matches_prepare_booking_payload(self):
        # same inputs as PreparedBookingTests._config → identical payload incl. "cs"
        ...
        self.assertEqual(built.payload, prepared.payload)
```

`code` falls back to `error` when `code` is absent; non-string values are `str()`-ed then trimmed.

- [ ] **Step 2: Run** `python3 -m unittest discover -s tests -k ClientRejectionTests` → FAIL (`BookingRejectedError` undefined).

- [ ] **Step 3: Implement.** In `_request`'s `requests.RequestException` branch, replace the bare `BookingError("Vinhomes Resident rejected the booking request")` with `BookingRejectedError` built from `response.json()` when it decodes to a dict (catch `ValueError` → reason `None`). Keep 401 → `UnknownSubmissionError` ahead of it. Refactor `prepare_booking` to call `build_prepared` for its payload so the two cannot drift.

- [ ] **Step 4: Run** the class, then the full suite `python3 -m unittest discover -s tests` → all PASS.

- [ ] **Step 5: Commit** `git commit -m "Keep Vinhomes rejection reason and build booking payloads locally"`

---

### Task 2: Selection model, storage, migration

**Files:**
- Modify: `backend/models.py`, `backend/db_models.py`, `backend/config_store.py`
- Create: `migrations/versions/20261218_0004_court_fallback.py`
- Test: `tests/test_court_fallback.py` (class `SelectionModelTests`)

**Interfaces:**
- Produces (in `backend/models.py`):
  - `BookingConfig.time_constraint_ids: list[int]` (default `[]`, each `>0`, max 5, de-duplicated preserving order) and `place_mode: Literal["exact", "auto"] = "exact"`.
  - A `model_validator(mode="after")`: if `time_constraint_ids` empty and `time_constraint_id` set → `[time_constraint_id]`; if non-empty → `time_constraint_id = time_constraint_ids[0]`; if `place_mode == "auto"` → `place_id = place_utility_id = None`.
  - `is_complete()`: `booking_date and utility_id and time_constraint_ids and (place_mode == "auto" or (place_id and place_utility_id))`.
  - `class BookingCandidate(BaseModel)`: `time_constraint_id: int`, `slot_label: str`, `from_time: int`, `place_id: int`, `place_utility_id: int | None`, `place_name: str`.
  - `JobSummary` gains `time_constraint_ids: list[int]`, `place_mode: str`, `candidates: list[BookingCandidate]`, `submission_count: int`; `place_id`, `place_utility_id` become `int | None`.
- Produces (DB): `booking_configs.time_constraint_ids` (Text, JSON, nullable), `booking_configs.place_mode` (String(8), default `"exact"`); `booking_jobs.time_constraint_ids` (Text), `place_mode` (String(8), default `"exact"`), `candidates` (Text, nullable), `candidate_outcomes` (Text, nullable), `submission_count` (Integer, default 0); `booking_jobs.place_id`/`place_utility_id` nullable.

- [ ] **Step 1: Write failing tests**

```python
class SelectionModelTests(unittest.TestCase):
    def test_legacy_single_slot_config_round_trips(self):
        c = BookingConfig(booking_date="18/01/2026 00:00:00", utility_id=3,
                          time_constraint_id=8, place_id=1155, place_utility_id=837)
        self.assertEqual(c.time_constraint_ids, [8])
        self.assertEqual(c.place_mode, "exact")
        self.assertTrue(c.is_complete())

    def test_auto_mode_needs_no_place_and_drops_stale_one(self):
        c = BookingConfig(booking_date="18/01/2026 00:00:00", utility_id=3,
                          time_constraint_ids=[8, 7], place_mode="auto", place_id=1155)
        self.assertTrue(c.is_complete())
        self.assertIsNone(c.place_id)
        self.assertEqual(c.time_constraint_id, 8)

    def test_slot_list_is_deduplicated_and_capped(self):
        c = BookingConfig(time_constraint_ids=[8, 7, 8])
        self.assertEqual(c.time_constraint_ids, [8, 7])
        with self.assertRaises(ValidationError):
            BookingConfig(time_constraint_ids=[1, 2, 3, 4, 5, 6])

    def test_exact_mode_without_place_is_incomplete(self):
        c = BookingConfig(booking_date="18/01/2026 00:00:00", utility_id=3, time_constraint_ids=[8])
        self.assertFalse(c.is_complete())
```

Plus a config-store test: `save_config` then `load_config` returns `time_constraint_ids=[8, 7]`, `place_mode="auto"` (in-memory SQLite, `Base.metadata.create_all`). Extend the existing `SchemaUpgradeTests` pattern only if `upgrade_legacy_schema` needs to add the columns for dev DBs (dev `create_all` handles fresh DBs; add the new columns to `upgrade_legacy_schema` with `ALTER TABLE … ADD COLUMN` when missing, mirroring its existing style).

- [ ] **Step 2: Run** `python3 -m unittest discover -s tests -k SelectionModelTests` → FAIL.
- [ ] **Step 3: Implement** the model, columns, `config_store` JSON (de)serialisation (`json.dumps` list / `json.loads` or `[]`), and migration `20261218_0004` (`down_revision = "20260823_0003"`; `batch_alter_table` for both tables; data step: `UPDATE booking_configs SET time_constraint_ids = '[' || time_constraint_id || ']' WHERE time_constraint_id IS NOT NULL` and same for `booking_jobs`; downgrade drops columns and restores NOT NULL on job place columns).
- [ ] **Step 4: Verify migration** on a scratch SQLite: `DATABASE_URL=sqlite:////tmp/claude-0/s/515142139022/scratchpad/m.db alembic upgrade head && alembic downgrade -1 && alembic upgrade head` → no error. Then full suite PASS. Update the existing `BookingConfigTests.test_requires_exact_selection_to_be_complete` only if its assertions conflict with the new rule.
- [ ] **Step 5: Commit** `git commit -m "Store prioritised slots, court mode and frozen candidates"`

---

### Task 3: Freeze candidates when the job is armed

**Files:**
- Create: `backend/candidates.py`
- Modify: `backend/main.py` (`create_job`, `_job_summary`)
- Test: `tests/test_court_fallback.py` (classes `CandidateBuilderTests`, plus API tests reusing `ApiTests`' login helper pattern)

**Interfaces:**
- Consumes: `BookingConfig`, `BookingCandidate` (Task 2); `VinhomesClient.booking_times`, `.places`, `.ticket_info`.
- Produces:
  - `class CandidateError(BookingError)` — selection-level problem the user must fix.
  - `build_candidates(client: VinhomesClient, config: BookingConfig, *, today: date | None = None) -> tuple[list[BookingCandidate], list[str]]` — second item: human notes for the job log (English).

Algorithm (fixed by the spec):
1. `slots = client.booking_times(utility, config.booking_date, tz)`. On `BookingError` (not `AuthenticationError`): read `booking_times` for `today` (in `config.timezone`, formatted `DD/MM/YYYY 00:00:00`), note `"Target date not readable yet; courts listed from {today} catalog"`, and set `shift_ms = (target_date - today).days * 86_400_000`; else `shift_ms = 0`.
2. For each `tcid` in `config.time_constraint_ids` order: slot by id, missing → `CandidateError(f"Time slot {tcid} is not offered for this utility")`. `from_time = slot.from_time + shift_ms`. `places = client.places(utility, None, slot.from_time, tcid)` (unshifted — the read uses the date that was readable).
3. `auto`: every place in returned order (including `is_full`); `exact`: the configured `place_id`, missing → `CandidateError`. Candidate `place_utility_id = place.place_utility_id` (exact mode: configured value).
4. Truncate to `MAX_CANDIDATES` (20) with note `"Candidate list capped at 20"`. Empty → `CandidateError("No courts returned for the chosen slots")`.
5. `ticket_info(config.booking_date, first.place_utility_id, first.time_constraint_id, tz)` when `place_utility_id` is set: `BookingError` → note only; `minTicket`/`maxTicket` violated → `CandidateError` with today's wording from `prepare_booking`.

`create_job`: after the completeness check, `candidates, notes = account_read(db, context, lambda c: build_candidates(c, config))`; `CandidateError` → `AppError(422, errors.SELECTION_INCOMPLETE, str(exc))`; other `BookingError` → `_upstream_error(exc)`. Store `time_constraint_ids`, `place_mode`, `candidates` (JSON of `model_dump()`), `place_id`/`place_utility_id` (exact only). Log each note as `info` after the "armed" log, then `"Will try {n} courts in order: {slot_label} {place_name}, …"`. `_job_summary` parses `candidates`/`time_constraint_ids` JSON (missing → `[]` / `[job.time_constraint_id]`).

- [ ] **Step 1: Write failing tests**

```python
class CandidateBuilderTests(unittest.TestCase):
    def test_auto_orders_slots_then_courts_in_vinhomes_order(self): ...
        # slots [8 → places 1153,1155(is_full),1152], [7 → 1160]; ids [8, 7]
        # → [(8,1153),(8,1155),(8,1152),(7,1160)]  (full court kept)
    def test_exact_uses_only_configured_court_per_slot(self): ...
    def test_exact_court_missing_from_a_slot_is_a_selection_error(self): ...
    def test_fallback_date_shifts_from_time(self):
        # booking_times(target) raises UpstreamStatusError(400); today = date(2026,12,18), target 19/12
        # slot.from_time=1_000 → candidate.from_time == 1_000 + 86_400_000; notes mention fallback
    def test_ticket_minimum_violation_blocks_arming(self): ...
    def test_candidates_are_capped_at_twenty(self): ...
```

API test `test_create_job_freezes_candidates`: login, save config with `time_constraint_ids=[8,7]`, `place_mode="auto"`, patch `backend.main.build_candidates` to return two candidates; POST `/api/jobs` → 201, `job["candidates"]` has 2 entries, `job["place_mode"] == "auto"`. `test_create_job_reports_selection_error`: patched builder raises `CandidateError` → 422 `selection_incomplete`. Patch `build_candidates` in the existing `test_immediate_job_bypasses_saved_schedule_without_changing_config` so it stays offline.

- [ ] **Step 2: Run** `-k CandidateBuilderTests` and the two API tests → FAIL.
- [ ] **Step 3: Implement** `backend/candidates.py` and the `create_job` / `_job_summary` changes.
- [ ] **Step 4: Run** full suite → PASS.
- [ ] **Step 5: Commit** `git commit -m "Freeze the ordered court candidates when a job is armed"`

---

### Task 4: Worker — fire, fall through, classify

**Files:**
- Modify: `backend/job_runner.py`
- Test: `tests/test_court_fallback.py` (class `CandidateRunTests`, harness copied from `JobRunnerTimingTests.setUp/_job/_run/_logs`, with `candidates` JSON on the job)

**Interfaces:**
- Consumes: `BookingRejectedError`, `VinhomesClient.build_prepared` (Task 1); `BookingCandidate`, job columns (Task 2).
- Produces (module constants): `MAX_SUBMISSIONS = 20`, `GRACE_SECONDS = 60`, `ROUND_PAUSE_SECONDS = 1.0`, `FIRE_OFFSET = timedelta(milliseconds=clamp(int(env BOOKING_FIRE_OFFSET_MS or 0), -2000, 2000))`.
- Produces (methods):
  - `JobRunner._run_candidates(self, db, job: BookingJob, client, fire_at: datetime) -> dict[str, Any]` — returns the successful `submit_booking` result; raises `UnknownSubmissionError` / `BookingCancelledError` (existing handlers) or `CandidatesExhausted(message: str)` (new `Exception` subclass → terminal `failed`).
  - `JobRunner._reopen_after_rejection(job_id: int, outcomes: list[str]) -> None` (`@staticmethod`) — row-locked: cancel requested → set `cancelled`, `result_message="Stopped after a rejected attempt; no further request sent."`, commit, raise `BookingCancelledError`; else `state="running"`, `lease_until = now + LEASE_SECONDS`, persist `candidate_outcomes`.
  - `_submission_gate` additionally increments `submission_count` and refuses (raises `CandidatesExhausted("Reached the 20-request limit for this job")`) when it is already `MAX_SUBMISSIONS`.

`candidate_outcomes`: JSON list parallel to `candidates`, values `"pending" | "rejected" | "taken" | "unclear"`.

Flow in `_execute`: if `job.candidates` is set → `fire_at = _utc(job.next_attempt_at) + FIRE_OFFSET`; skip `_prepare_then_fire`; `db.commit()`; `_wait_until(job.id, fire_at)` (existing, handles stop/halt); `result = self._run_candidates(...)`; then the existing success / non-success-envelope handling. Legacy rows (no `candidates`) run exactly today's path. Add `except CandidatesExhausted as exc: self._finish_error(db, job, str(exc), terminal=True)` before `except BookingError`. The existing `BookingCancelledError` handler keeps its message unless `submission_count > 0`, then uses the reopen message.

`_run_candidates` algorithm (spec "Vòng gửi" + "Phân loại cuối lượt"):

```
outcomes = loaded or ["pending"] * n
loop:
    for i where outcomes[i] in ("pending", "unclear"):
        prepared = VinhomesClient.build_prepared(... candidate i ...,
                     selection={utilityId, timeConstraintId, placeId, placeUtilityId})
        try: return client.submit_booking(prepared, before_submit=gate)
        except BookingRejectedError as exc:
            outcomes[i] = "rejected"; log warning
              f"Rejected {slot_label} · {place_name} ({exc}) → trying {next_name}"  (or "→ no courts left this round")
            _reopen_after_rejection(job.id, outcomes)
    # classify: one places() read per distinct slot among "rejected"
    for slot: try places(utility, None, from_time, tcid)
              rejected place missing or is_full → "taken", else → "unclear"
              except BookingError (incl. AuthenticationError) → all "rejected" of slot → "unclear"
    persist outcomes; log f"Round finished: {taken} taken, {unclear} unclear."
    if no "unclear": raise CandidatesExhausted("Tried every court in every chosen slot; none could be booked.")
    if now - fire_at >= GRACE_SECONDS:
        raise CandidatesExhausted(f'Vinhomes kept rejecting courts that still look free. Last reason: "{last_reason}"')
    sleep ROUND_PAUSE_SECONDS, checking cancel (BookingCancelledError) and halt (WorkerStopping)
```

A recovered `running` job (worker restart → `retry_wait`) re-enters `_run_candidates` with stored outcomes, so `"taken"` candidates are never resent; with `fire_at` in the past `_wait_until` returns at once.

- [ ] **Step 1: Write failing tests** (client is a `Mock`; `submit_booking` side effects call `before_submit()` first, like the existing timing tests)

```python
class CandidateRunTests(unittest.TestCase):
    def test_no_read_happens_before_the_first_post(self):
        # assert client.booking_times/places/ticket_info/prepare_booking not called before submit #1
    def test_rejection_moves_straight_to_next_court(self):
        # submit side effects: [BookingRejectedError(400,"BOOKED","Sân đã được đặt"), success]
        # → state "succeeded", 2 submits, result_json.selection.placeId == second candidate,
        #   places() not called, a log contains 'Sân đã được đặt'
    def test_all_taken_fails_without_new_round(self):
        # 2 candidates, both rejected; places() shows both is_full → state "failed", 2 submits
    def test_still_free_inside_grace_starts_new_round_then_succeeds(self):
        # first round both rejected, places() shows them free → second round, candidate 1 succeeds
    def test_still_free_after_grace_fails_with_reason(self):
        # fire_at 61 s in the past → after round 1: "failed", message contains last upstream reason
    def test_unreadable_classification_counts_as_unclear(self):
        # places() raises UpstreamStatusError(400) inside grace → second round happens
    def test_ambiguous_second_post_goes_to_manual_review(self):
        # [BookingRejectedError, UnknownSubmissionError] → "manual_review", exactly 2 submits
    def test_stop_between_posts_sends_no_more(self):
        # rejection side effect sets cancel_requested_at before raising → "cancelled", 1 submit,
        #   result_message == "Stopped after a rejected attempt; no further request sent."
    def test_submission_cap_is_enforced(self):
        # 25 candidates all rejected & unclear, grace not expired → exactly 20 submits, "failed"
    def test_recovered_job_skips_taken_candidates(self):
        # outcomes stored ["taken","pending"] → only candidate 2 submitted
    def test_legacy_job_without_candidates_uses_old_path(self):
        # candidates NULL → prepare_booking/submit_booking path as in JobRunnerTimingTests
```

- [ ] **Step 2: Run** `-k CandidateRunTests` → FAIL.
- [ ] **Step 3: Implement** per Interfaces and algorithm above.
- [ ] **Step 4: Run** full suite → PASS (existing `JobRunnerTimingTests` must stay green untouched).
- [ ] **Step 5: Commit** `git commit -m "Fire from frozen candidates and fall through on explicit rejections"`

---

### Task 5: Frontend — prioritised slots and automatic court

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/pages/BookingPage.tsx`, `frontend/src/pages/TodayPage.tsx`, `frontend/src/copy.ts`, `frontend/src/styles.css`
- Verify: `npm --prefix frontend run build`, `npm --prefix frontend audit --omit=dev`

**Interfaces:**
- Consumes: API fields from Tasks 2–3.
- Produces (`types.ts`): `BookingConfig.time_constraint_ids: number[]`, `BookingConfig.place_mode: "exact" | "auto"`; `BookingCandidate` type mirroring the backend; `Job` gains `time_constraint_ids`, `place_mode`, `candidates`, `submission_count`, nullable `place_id`/`place_utility_id`.

Behaviour (spec "Giao diện"):
- `EMPTY_CONFIG` gets `time_constraint_ids: []`, `place_mode: "exact"`.
- Slot step: tapping a free chip toggles it in `time_constraint_ids` (max 5; a 6th tap shows an inline hint, no change). Chip shows its priority number `①②③④⑤` in place of "✓". Below the chips, a "Thứ tự ưu tiên" list: each row = number + slot label + "Lên" / "Xuống" / "Bỏ" buttons (each ≥44px, `aria-label` naming the slot). `time_constraint_id` always mirrors `time_constraint_ids[0] ?? null`. Changing slot ① clears `place_id`/`place_utility_id` (keep `place_mode`); places are fetched for slot ① as today.
- Court step: first card "Tự động — sân nào còn trống", meta "Gửi lần lượt theo thứ tự Vinhomes; bị từ chối thì chuyển ngay sân khác". Selecting it sets `place_mode: "auto"`, clears place ids; selecting a court sets `place_mode: "exact"`. Never preselected.
- `complete` / `ready` / `doneCount` follow `is_complete` from Task 2 (`auto` needs no `selectedPlace`; ticket-info check only when a place is chosen).
- Review aside / summary: list slots in order; court line = "Tự động (mọi sân, theo thứ tự Vinhomes)" or the court name.
- After a job is created, show `job.candidates` as a numbered list "Sẽ thử lần lượt" (slot label · court name) in the toast area / summary.
- TodayPage: under the slot, "+N khung dự phòng" when `time_constraint_ids.length > 1`; for `auto`, "Tự động chọn sân · {candidates.length} sân"; when `succeeded`, keep showing the booked court from existing result display.
- New strings go in `copy.ts` (`COURT_AUTO_TITLE`, `COURT_AUTO_DETAIL`, `SLOT_PRIORITY_TITLE`, `CANDIDATES_TITLE`).

- [ ] **Step 1:** Update types; run `npm --prefix frontend run build` → expect TS errors pointing at every place to adapt.
- [ ] **Step 2:** Implement slot multi-select + priority list.
- [ ] **Step 3:** Implement automatic court card and readiness rules.
- [ ] **Step 4:** Summary, candidate list, TodayPage lines, styles (tokens only, no raw hex).
- [ ] **Step 5:** `npm --prefix frontend run build` → success; `npm --prefix frontend audit --omit=dev` → 0 vulnerabilities. Screenshot the booking page at 390px and 1280px with mocked API (Playwright, `page.route('/api/**')`) and check: chips show numbers, auto card first, list buttons ≥44px.
- [ ] **Step 6: Commit** `git commit -m "Pick prioritised slots and an automatic court in the booking form"`

---

### Task 6: Project rules

**Files:**
- Modify: `AGENTS.md`, `CLAUDE.md`

- [ ] **Step 1:** `AGENTS.md` — Data And Selection Rules: replace "Revalidate every exact ID immediately before booking" with "IDs are read fresh from Vinhomes when a job is armed and frozen as an ordered candidate list; the worker does not re-read before POSTing". Add: `place_mode="auto"` is an explicit user choice and the only exception to "never silently select". Job Semantics: "A job may send up to 20 sequential POSTs, each only after an explicit 4xx rejection (`BookingRejectedError`), each through the stop gate; ambiguous outcomes still end in `manual_review`. A 4xx never schedules `retry_wait`."
- [ ] **Step 2:** `CLAUDE.md` — Design invariants: amend "Nothing is ever auto-selected" with the automatic-court exception (still requires a tap).
- [ ] **Step 3:** Full verification: `python3 -m unittest discover -s tests` PASS; frontend build PASS.
- [ ] **Step 4: Commit** `git commit -m "Document frozen candidates and court fall-through rules"`
