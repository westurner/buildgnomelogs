# Gnome Logs Agent & Testing Documentation

## Overview
This document outlines the development, testing, and CI infrastructure for `gnome-logs`.

## Build & CI Infrastructure
Authentication-independent, containerized builds are handled via `podman`.

### Dockerfile-ci
- Base: Fedora 43
- Dependencies: Meson, Ninja, GTK4, LibAdwaita, Python3 (Jinja2, Dogtail), Weston, XWayland.
- Optimized with DNF caching.

### Makefile Targets
- `make build`: Native build (requires deps on host).
- `make ci-run`: Runs the full build and install inside the CI container.
- `make test-functional`: Runs the headless functional tests using Weston and Dogtail.
- `make generate-test-logs`: Creates synthetic systemd journal files for testing.

## Testing Strategy

### 1. data generation
We generate synthetic systemd journal files using `tests/generate_logs.py` and `systemd-journal-remote`. This ensures consistent test data with specific metadata fields (PRIORITY, _TRANSPORT, _UID, _KERNEL_DEVICE, _AUDIT_SESSION) to populate all `gnome-logs` categories (Important, All, Applications, System, Hardware, Security).

### 2. Headless Functional Testing
We use a headless Wayland environment to test the GUI application in CI.

**Components:**
- **Weston:** Headless Wayland compositor.
- **XWayland:** X11 support (if needed).
- **Dogtail:** Python AT-SPI2 automation framework for GUI testing.
- **Pytest:** Test runner and reporting framework.
- **AT-SPI2:** Accessibility bus for inspecting UI elements.

**Architecture:**
1. **Container Setup:** `run_functional_tests.sh` starts `weston` (headless backend) and `dbus`.
2. **Environment:** Sets `WAYLAND_DISPLAY`, `GSK_RENDERER=cairo` (software rendering).
3. **App Launch:** `gnome-logs` is launched (via fixture) with a generated journal file.
4. **Verification:** `tests/test_functional.py` connects via AT-SPI, navigates the sidebar categories, and verifies expectation log entries are present.

### 3. Usage
```bash
make ci-test-functional
```
This command:
1. Builds the CI image (if needed).
2. Runs the container with privileged access (for systemd-journal-remote) and Wayland socket sharing.
3. Generates comprehensive test logs.
4. Executes the `pytest` suite.

### 4. Test Coverage
The functional suite (`tests/test_functional.py`) currently covers:
- **Startup:** Launch verification.
- **Default View:** Checks that "Important" logs are shown by default.
- **Category Filtering:** Verifies that clicking sidebar categories (All, System, Hardware, etc.) filters the log list correctly.
  - *Note:* Currently, category tests may fail in CI due to accessibility tree refresh issues where list items lose their accessible names after navigation.

## Future Plans
- Fix accessibility compatibility for dynamic list updates in `dogtail`.
- Expand coverage to test search functionality.
- Integrate with GitLab CI.
