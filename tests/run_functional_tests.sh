#!/bin/bash
set -e

# Setup environment variables for the installed gnome-logs
export INSTALL_PREFIX=/build/install
export PATH=$INSTALL_PREFIX/bin:$PATH
export LD_LIBRARY_PATH=$INSTALL_PREFIX/lib64:$LD_LIBRARY_PATH
export GSETTINGS_SCHEMA_DIR=$INSTALL_PREFIX/share/glib-2.0/schemas
export PKG_CONFIG_PATH=$INSTALL_PREFIX/lib64/pkgconfig:$INSTALL_PREFIX/share/pkgconfig:$PKG_CONFIG_PATH

# Enable AT-SPI
export NO_AT_BRIDGE=0
export GTK_MODULES=atk-bridge

# Force software rendering for GTK4 to avoid Vulkan/GL issues in headless
export GSK_RENDERER=cairo

# Setup XDG_RUNTIME_DIR
mkdir -p $XDG_RUNTIME_DIR
chmod 0700 $XDG_RUNTIME_DIR

# Setup minimal weston.ini to disable panel and terminal
mkdir -p $HOME/.config
cat << EOF > $HOME/.config/weston.ini
[core]
idle-time=0

[shell]
locking=false
panel-position=none
startup-animation=none
EOF

echo "--- Starting Weston ---"
if [ "$USE_HEADED" = "1" ]; then
    WESTON_BACKEND="x11-backend.so"
else
    WESTON_BACKEND="headless-backend.so"
fi
weston --backend=$WESTON_BACKEND --width=1280 --height=960 --socket=wayland-1 --idle-time=0 &
WESTON_PID=$!
export WAYLAND_DISPLAY=wayland-1

# Wait for Wayland socket
echo "Waiting for Wayland socket..."
RETRIES=20
while [ ! -e "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; do
    sleep 0.5
    RETRIES=$((RETRIES-1))
    if [ $RETRIES -le 0 ]; then
        echo "Timed out waiting for Weston"
        exit 1
    fi
done
echo "Weston is ready."

echo "--- Starting DBus Session ---"
# We wrap the main test command in dbus-run-session so it has a bus
dbus-run-session -- bash -c "
    # Re-export key variables inside the dbus session shell
    export INSTALL_PREFIX=\"$INSTALL_PREFIX\"
    export PATH=\"$PATH\"
    export LD_LIBRARY_PATH=\"$LD_LIBRARY_PATH\"
    export GSETTINGS_SCHEMA_DIR=\"$GSETTINGS_SCHEMA_DIR\"
    export WAYLAND_DISPLAY=\"$WAYLAND_DISPLAY\"
    export DISPLAY=\"$DISPLAY\"
    # Store reference to mounted Xauthority
    MOUNTED_XAUTH=\"$XAUTHORITY\"
    # Set XAUTHORITY to a new temporary writable file
    export XAUTHORITY=/tmp/.test_xauth
    export NO_AT_BRIDGE=\"$NO_AT_BRIDGE\"
    export GTK_MODULES=\"$GTK_MODULES\"
    
    # Import Authorization for X11 (fix for 'Authorization required' errors with pyautogui/Xlib)
    if [ -f \"\$MOUNTED_XAUTH\" ]; then
         echo \"--- Setup XAuthority ---\"
         
         # Define target expressly to avoid environment variable ambiguity
         # We use a new file in /tmp to ensure writability
         TARGET_XAUTH=\"/tmp/.test_xauth\"
         export XAUTHORITY=\"\$TARGET_XAUTH\"
         
         echo \"Setting up fresh XAuthority at \$TARGET_XAUTH\"
         if [ -e \"\$TARGET_XAUTH\" ]; then rm -f \"\$TARGET_XAUTH\"; fi
         touch \"\$TARGET_XAUTH\"
         
         # 1. Blind copy/merge from source to ensure we have base keys
         # Use explicit -f for both source and target. Suppress stderr from read-only mount check.
         xauth -f \"\$MOUNTED_XAUTH\" extract - \"\$DISPLAY\" 2>/dev/null | xauth -f \"\$TARGET_XAUTH\" merge - 2>/dev/null || true
         
         # 2. Heuristic extraction of Protocol and Key
         DISP_NUM=\$(echo \"\$DISPLAY\" | cut -d: -f2 | cut -d. -f1)
         
         # Dump for debug
         echo \"Available keys in mounted file:\"
         xauth -f \"\$MOUNTED_XAUTH\" list 2>/dev/null
         
         # Find a line that looks like it has a key for this display
         # We look for lines containing ":0" or "unix:0"
         MATCH_LINE=\$(xauth -f \"\$MOUNTED_XAUTH\" list 2>/dev/null | grep \":\${DISP_NUM}\" | head -n 1)
         
         if [ -z \"\$MATCH_LINE\" ]; then
             echo \"WARNING: Could not grep a key for display :\${DISP_NUM}. Using fallback (last entry).\"
             MATCH_LINE=\$(xauth -f \"\$MOUNTED_XAUTH\" list 2>/dev/null | tail -n 1)
         fi
         
         if [ -n \"\$MATCH_LINE\" ]; then
             # Awk to get last two fields: Protocol and Cookie/Key
             PROTO=\$(echo \"\$MATCH_LINE\" | awk '{print \$(NF-1)}')
             COOKIE=\$(echo \"\$MATCH_LINE\" | awk '{print \$NF}')
             
             echo \"Extracted Auth for :\$DISP_NUM (Proto=\$PROTO)\"
             
             # Add for every possible local interpretation using explicit target file
             # This ensures python-xlib (pyautogui) finds the key regardless of how it resolves the hostname
             xauth -f \"\$TARGET_XAUTH\" add \"\$(uname -n):\${DISP_NUM}\" \"\$PROTO\" \"\$COOKIE\"
             xauth -f \"\$TARGET_XAUTH\" add \"\${HOSTNAME}:\${DISP_NUM}\" \"\$PROTO\" \"\$COOKIE\"
             xauth -f \"\$TARGET_XAUTH\" add \"unix:\${DISP_NUM}\" \"\$PROTO\" \"\$COOKIE\"
             xauth -f \"\$TARGET_XAUTH\" add \"localhost:\${DISP_NUM}\" \"\$PROTO\" \"\$COOKIE\"
             xauth -f \"\$TARGET_XAUTH\" add \":\${DISP_NUM}\" \"\$PROTO\" \"\$COOKIE\"
         else
             echo \"ERROR: Could not find ANY auth entries!\"
         fi
         
         echo \"--- Final XAuthority content (\$TARGET_XAUTH) ---\"
         xauth -f \"\$TARGET_XAUTH\" list
         ls -l \"\$TARGET_XAUTH\"
         echo \"--------------------------------\"
    fi
    
    # Run the registry daemon for AT-SPI if not autostarted
    # typically /usr/libexec/at-spi-bus-launcher --launch-immediately &
    
    # Enable accessibility
    gsettings set org.gnome.desktop.interface toolkit-accessibility true

    echo '--- Generating Logs ---'
    cd /build && make generate-test-logs

    echo '--- Installing GNOME Logs (Build) ---'
    # Ensure it's built/installed
    make build

    echo '--- Running Functional Test ---'
    pytest -v -s -o log_cli=true -o log_cli_level=INFO /build/tests/test_functional.py
"

TEST_EXIT_CODE=$?

echo "--- Cleaning up ---"
kill $WESTON_PID || true

exit $TEST_EXIT_CODE
