# Makefile for GNOME Logs development

WORKSPACE := $(shell pwd)
INSTALL_PREFIX := $(WORKSPACE)/install
SRC_DIR := $(WORKSPACE)/src/gnome-logs
TEST_LOGS_DIR := $(WORKSPACE)/tests/fixtures/logs/testCase1

WAYLAND_DISPLAY ?= wayland-0

# Setup environment variables for building/running
ENV := export PKG_CONFIG_PATH=$(INSTALL_PREFIX)/lib64/pkgconfig:$(INSTALL_PREFIX)/share/pkgconfig:$$PKG_CONFIG_PATH; \
       export LD_LIBRARY_PATH=$(INSTALL_PREFIX)/lib64:$$LD_LIBRARY_PATH; \
       export XDG_DATA_DIRS=$(INSTALL_PREFIX)/share:$$XDG_DATA_DIRS; \
       export GSETTINGS_SCHEMA_DIR=$(INSTALL_PREFIX)/share/glib-2.0/schemas

.PHONY: all build clean run test ci-image ci-run

all: build

build:
	@echo "--- Building GNOME Logs ---"
	@cd $(SRC_DIR) && \
	if [ ! -d _build ]; then \
		meson setup _build --prefix=$(INSTALL_PREFIX); \
	fi && \
	ninja -C _build install

run: build
	@echo "--- Running GNOME Logs ---"
	@$(ENV) && $(INSTALL_PREFIX)/bin/gnome-logs

test: build
	@echo "--- Running GNOME Logs tests ---"
	@cd $(SRC_DIR) && meson test -C _build

generate-test-logs:
	@echo "--- Generating Test Logs ---"
	mkdir -p $(TEST_LOGS_DIR)
	python3 $(WORKSPACE)/tests/generate_logs.py | /usr/lib/systemd/systemd-journal-remote --split-mode=none -o $(TEST_LOGS_DIR)/system.journal -


clean:
	@echo "--- Cleaning build directories ---"
	rm -rf $(SRC_DIR)/_build
	rm -rf $(INSTALL_PREFIX)

DOCKER ?= podman

ci-image:
	@echo "--- Building CI container image ---"
	${DOCKER} build -t gnome-logs-ci -f Dockerfile-ci .

ci-run: ci-image
	@echo "--- Running CI build and tests in container ---"
	${DOCKER} run --rm \
		--net=host \
		--ipc=host \
		--device /dev/dri:/dev/dri \
		-v $(WORKSPACE):/build:Z \
		-v /tmp/.X11-unix:/tmp/.X11-unix \
		-v $(XDG_RUNTIME_DIR)/$(WAYLAND_DISPLAY):/run/user/1000/$(WAYLAND_DISPLAY):Z \
		-v $(XAUTHORITY):/root/.Xauthority:ro \
		-e DISPLAY=$(DISPLAY) \
		-e WAYLAND_DISPLAY=$(WAYLAND_DISPLAY) \
		-e XAUTHORITY=/root/.Xauthority \
		-e XDG_RUNTIME_DIR=/run/user/1000 \
		-e LANG=C.UTF-8 \
		-e G_MESSAGES_DEBUG=all \
		gnome-logs-ci /bin/bash -c " \
			mkdir -p /run/user/1000 && chmod 700 /run/user/1000 && \
			make build && \
			export INSTALL_PREFIX=/build/install && \
			export PKG_CONFIG_PATH=\$$INSTALL_PREFIX/lib64/pkgconfig:\$$INSTALL_PREFIX/share/pkgconfig:\$$PKG_CONFIG_PATH && \
			export LD_LIBRARY_PATH=\$$INSTALL_PREFIX/lib64:\$$LD_LIBRARY_PATH && \
			export GSETTINGS_SCHEMA_DIR=\$$INSTALL_PREFIX/share/glib-2.0/schemas && \
			make generate-test-logs && \
			cd /build/src/gnome-logs && \
			echo '--- Launching ---' && \
			dbus-run-session -- bash -c \" \
				\$$INSTALL_PREFIX/bin/gnome-logs /build/tests/fixtures/logs/testCase1/system.journal\""

ci-run-2:
		gnome-logs-ci \
		/bin/bash -c "make build && make test"

test-functional: ci-image
	@echo "--- Running Functional Tests in Container (Output writes to output.log) ---"
	set -o pipefail; ${DOCKER} run --rm \
		--privileged \
		--net=host \
		--ipc=host \
		--device /dev/dri:/dev/dri \
		-v $(WORKSPACE):/build:Z \
		-v /tmp/.X11-unix:/tmp/.X11-unix \
		-v $(XDG_RUNTIME_DIR)/$(WAYLAND_DISPLAY):/run/user/1000/$(WAYLAND_DISPLAY):Z \
		-v $(XAUTHORITY):/root/.Xauthority:ro \
		-e DISPLAY=$(DISPLAY) \
		-e WAYLAND_DISPLAY=$(WAYLAND_DISPLAY) \
		-e XAUTHORITY=/root/.Xauthority \
		-e XDG_RUNTIME_DIR=/run/user/1000 \
		-e PYTHONUNBUFFERED=1 \
		-e USE_HEADED=$(USE_HEADED) \
		gnome-logs-ci \
		/bin/bash -c "chmod +x /build/tests/run_functional_tests.sh && /build/tests/run_functional_tests.sh" 2>&1 | tee test_output.log

ci-test-functional: test-functional




ci-shell: ci-image
	@echo "--- Entering CI Shell (GUI enabled) ---"
	@${DOCKER} run --rm -it \
		--privileged \
		--net=host \
		--ipc=host \
		--device /dev/dri:/dev/dri \
		-v $(WORKSPACE):/build:Z \
		-v /tmp/.X11-unix:/tmp/.X11-unix \
		-v $(XDG_RUNTIME_DIR)/$(WAYLAND_DISPLAY):/run/user/1000/$(WAYLAND_DISPLAY):Z \
		-v $(XAUTHORITY):/root/.Xauthority:ro \
		-e DISPLAY=$(DISPLAY) \
		-e WAYLAND_DISPLAY=$(WAYLAND_DISPLAY) \
		-e XAUTHORITY=/root/.Xauthority \
		-e XDG_RUNTIME_DIR=/run/user/1000 \
		-e LANG=C.UTF-8 \
		gnome-logs-ci /bin/bash -c " \
			mkdir -p /run/user/1000 && chmod 700 /run/user/1000 && \
			export INSTALL_PREFIX=/build/install && \
			export PKG_CONFIG_PATH=\$$INSTALL_PREFIX/lib64/pkgconfig:\$$INSTALL_PREFIX/share/pkgconfig:\$$PKG_CONFIG_PATH && \
			export LD_LIBRARY_PATH=\$$INSTALL_PREFIX/lib64:\$$LD_LIBRARY_PATH && \
			export GSETTINGS_SCHEMA_DIR=\$$INSTALL_PREFIX/share/glib-2.0/schemas && \
			exec /bin/bash"




