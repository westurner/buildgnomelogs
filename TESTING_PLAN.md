# Plan for GNOME Logs Integration Testing

This plan outlines the steps to create an automated integration test suite that launches `gnome-logs`, loads test data, and verifies the UI content using accessibility tools.

## 1. Environment Setup (Dockerfile-ci)
We need to update the CI container to include the necessary testing tools and a display server for headless operation.

**Dependencies to add:**
- `python3-dogtail`: GUI testing tool using AT-SPI (Accessibility).
- `at-spi2-core`: The accessibility bus.
- `weston`: A Wayland compositor to provide a display in the headless CI environment.
- `xorg-x11-server-Xvfb`: (Optional backup) for X11 compatibility if needed.

## 2. Test Data Generation
(Already Implemented)
- We utilize the existing `generate-test-logs` make task to create `system.journal` populated with known log entries.

## 3. Test Script (`tests/functional_test.py`)
Create a Python script that acts as the test runner.
- **Library**: `dogtail`
- **Logic**:
    1. Launch `gnome-logs` pointing to the generated journal file.
    2. Connect to the application via Accessibility bus.
    3. Locate the "All" category or verify the event list.
    4. Assert that rows containing "Starting GNOME Logs Test..." and "A warning message example" exist in the UI.
    5. Clean shutdown.

## 4. Orchestration Script (`tests/run-functional-tests.sh`)
Since we rely on D-Bus and a Display, we need a wrapper script to set the stage inside the container.
- Start `dbus-run-session`.
- Start `weston --backend=headless-backend.so &`.
- Export `WAYLAND_DISPLAY`.
- Run `python3 tests/functional_test.py`.

## 5. Makefile Integration
Add a new task `test-functional` to `Makefile`.
- Depends on: `ci-image`, `generate-test-logs`.
- Command: Runs the orchestration script inside the `gnome-logs-ci` container.

---

## Action Items
1. [ ] Update `Dockerfile-ci`.
2. [ ] Create `tests/functional_test.py`.
3. [ ] Create `tests/run_functional_tests.sh`.
4. [ ] Update `Makefile`.
