#!/usr/bin/env python3
import pytest
import subprocess
import time
import sys
import os
import ctypes
try:
    import pyautogui
    # Disable FailSafe to prevent exceptions when mouse hits corners (common in VMs/Containers)
    pyautogui.FAILSAFE = False
except ImportError:
    pyautogui = None
    print("Warning: pyautogui not found. Input simulation may fail.")

from dogtail.tree import root
from dogtail import utils
from dogtail import config
from dogtail import rawinput


# Validated X11/XTest loading with caching
x11 = None
xtest = None
has_xtest = False

# Define Display globally to avoid NameError
class Display(ctypes.Structure): pass

try:
    x11 = ctypes.cdll.LoadLibrary("libX11.so.6")
except OSError:
    try:
        x11 = ctypes.cdll.LoadLibrary("libX11.so")
    except OSError:
        pass

try:
    xtest = ctypes.cdll.LoadLibrary("libXtst.so.6")
    has_xtest = True
except OSError:
    pass

# Initialize Types
if x11:
    class Display(ctypes.Structure): pass
    
    class XWindowAttributes(ctypes.Structure):
        _fields_ = [
            ("x", ctypes.c_int),
            ("y", ctypes.c_int),
            ("width", ctypes.c_int),
            ("height", ctypes.c_int),
            ("border_width", ctypes.c_int),
            ("depth", ctypes.c_int),
            ("visual", ctypes.c_void_p),
            ("root", ctypes.c_ulong),
            ("class", ctypes.c_int),
            ("bit_gravity", ctypes.c_int),
            ("win_gravity", ctypes.c_int),
            ("backing_store", ctypes.c_int),
            ("backing_planes", ctypes.c_ulong),
            ("backing_pixel", ctypes.c_ulong),
            ("save_under", ctypes.c_int),
            ("colormap", ctypes.c_ulong),
            ("map_installed", ctypes.c_int),
            ("map_state", ctypes.c_int),
            ("all_event_masks", ctypes.c_long),
            ("your_event_mask", ctypes.c_long),
            ("do_not_propagate_mask", ctypes.c_long),
            ("override_redirect", ctypes.c_int),
            ("screen", ctypes.c_void_p)
        ]

    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = ctypes.POINTER(Display)
    x11.XCloseDisplay.argtypes = [ctypes.POINTER(Display)]
    x11.XFlush.argtypes = [ctypes.POINTER(Display)]
    
    x11.XDefaultRootWindow.argtypes = [ctypes.POINTER(Display)]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    
    x11.XGetWindowAttributes.argtypes = [
        ctypes.POINTER(Display), ctypes.c_ulong, ctypes.POINTER(XWindowAttributes)
    ]

    x11.XWarpPointer.argtypes = [
        ctypes.POINTER(Display), ctypes.c_ulong, ctypes.c_ulong,
        ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
        ctypes.c_int, ctypes.c_int
    ]
    
    x11.XRaiseWindow.argtypes = [ctypes.POINTER(Display), ctypes.c_ulong]
    x11.XSetInputFocus.argtypes = [ctypes.POINTER(Display), ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    x11.XMoveWindow.argtypes = [ctypes.POINTER(Display), ctypes.c_ulong, ctypes.c_int, ctypes.c_int]
    
    x11.XQueryTree.argtypes = [
        ctypes.POINTER(Display), ctypes.c_ulong, 
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), 
        ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)
    ]
    x11.XFetchName.argtypes = [ctypes.POINTER(Display), ctypes.c_ulong, ctypes.POINTER(ctypes.c_char_p)]
    x11.XFree.argtypes = [ctypes.c_void_p]
    
    x11.XTranslateCoordinates.argtypes = [
        ctypes.POINTER(Display), ctypes.c_ulong, ctypes.c_ulong, 
        ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), 
        ctypes.POINTER(ctypes.c_ulong)
    ]

if has_xtest and xtest:
    xtest.XTestFakeMotionEvent.argtypes = [
        ctypes.POINTER(Display), ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong
    ]
    xtest.XTestFakeButtonEvent.argtypes = [
        ctypes.POINTER(Display), ctypes.c_uint, ctypes.c_int, ctypes.c_ulong
    ]

def find_weston_window(display, root):
    root_r = ctypes.c_ulong()
    parent_r = ctypes.c_ulong()
    children_r = ctypes.POINTER(ctypes.c_ulong)()
    n_children = ctypes.c_uint()
    
    if x11.XQueryTree(display, root, ctypes.byref(root_r), ctypes.byref(parent_r), 
                      ctypes.byref(children_r), ctypes.byref(n_children)) == 0:
        return None
        
    found = None
    wa = XWindowAttributes()
    
    try:
        if n_children.value > 0:
            # Check most recent windows (top of stack) first
            for i in range(n_children.value - 1, -1, -1):
                child = children_r[i]
                
                # Check visibility first (IsViewable = 2)
                if x11.XGetWindowAttributes(display, child, ctypes.byref(wa)) != 0:
                     if wa.map_state != 2: # 2 = IsViewable
                         continue

                name_ptr = ctypes.c_char_p()
                if x11.XFetchName(display, child, ctypes.byref(name_ptr)) > 0 and name_ptr.value:
                    try:
                        name = name_ptr.value.decode('utf-8', 'ignore')
                        if "Weston Compositor" in name:
                            # Verify geometry to ensure it's the main window
                            if x11.XGetWindowAttributes(display, child, ctypes.byref(wa)) != 0:
                                print(f"  Candidate: {child} '{name}' - Size: {wa.width}x{wa.height} MapState: {wa.map_state}")
                                if wa.width > 200 and wa.height > 200:
                                    found = child
                                    print(f"Found Weston Window: {found}")
                                    break
                            else:
                                # Fallback if attributes fail (unlikely)
                                found = child
                                break
                    except: pass
    finally:
        if children_r: x11.XFree(children_r)
        
    return found

def click_mouse_x11(gx, gy):
    """Performs a click at global coordinates using PyAutoGUI or XTest."""
    if not gx or not gy: return
    
    if pyautogui:
        try:
            pyautogui.click(x=gx, y=gy)
            print(f"PyAutoGUI: Clicked at ({gx}, {gy})")
            return
        except Exception as e:
            print(f"PyAutoGUI Click Failed: {e}")

    if not x11: return
    
    display = x11.XOpenDisplay(None)
    if not display: return
    
    try:
        if has_xtest and xtest:
            xtest.XTestFakeMotionEvent(display, -1, int(gx), int(gy), 0)
            xtest.XTestFakeButtonEvent(display, 1, True, 0)
            time.sleep(0.05)
            xtest.XTestFakeButtonEvent(display, 1, False, 0)
            print(f"X11(XTest): Clicked at ({gx}, {gy})")
            x11.XFlush(display)
        else:
            rawinput.click(gx, gy)
    except Exception as e:
        print(f"X11 Click Error: {e}")
    finally:
        x11.XCloseDisplay(display)

def move_mouse_x11(x, y):
    """
    Moves the Host X11 mouse pointer using PyAutoGUI/XTest.
    """
    if not x11:
        print("X11 library not found.")
        return None, None
        
    display = x11.XOpenDisplay(None)
    if not display:
        print("Failed to open X display")
        return None, None
        
    try:
        root = x11.XDefaultRootWindow(display)
        target = find_weston_window(display, root)
        
        if not target:
            print("Weston Window not found")
            return None, None
            
        x11.XRaiseWindow(display, target)
        
        # Robustness: Force Window to (0,0) to sync visual/logical coordinates
        # This fixes "Way right and down" issues caused by WM placement or stale coordinates
        print(f"X11: Moving Weston Window {target} to (0,0)...")
        x11.XMoveWindow(display, target, 0, 0)
        x11.XFlush(display)
        time.sleep(1.0)
        
        # Determine Window Origin in Root coordinates
        win_x = ctypes.c_int()
        win_y = ctypes.c_int()
        child = ctypes.c_ulong()
        
        # Translate (0,0) of the window to Root coordinates
        x11.XTranslateCoordinates(display, target, root, 0, 0, 
                                  ctypes.byref(win_x), ctypes.byref(win_y), 
                                  ctypes.byref(child))
        
        origin_x, origin_y = win_x.value, win_y.value
        print(f"X11 Debug: Window Origin (0,0) is at Global ({origin_x}, {origin_y})")
        
        # Use simpler offset calculation - assume content matches frame reasonably closely
        # In a test environment, minor border offsets (10-50px) are handled by hitting huge targets (rows)
        # But if we were hitting "Way Right", we were likely offset by Window Position
        gx = origin_x + int(x)
        gy = origin_y + int(y)
        
        # Heuristic: If we detect massive frame decorations (e.g. 1380 width vs 1280 request)
        # We might need to inset? 
        # For now, relying on Move(0,0) is the biggest fix.
        
        print(f"X11 Debug: Target Local ({x}, {y}) -> Global ({gx}, {gy})")
        
        moved = False
        if pyautogui:
             try:
                 pyautogui.moveTo(gx, gy)
                 print(f"PyAutoGUI: Moved to ({gx}, {gy})")
                 moved = True
             except Exception as e:
                 print(f"PyAutoGUI Move Failed: {e}")

        if not moved and has_xtest and xtest:
            xtest.XTestFakeMotionEvent(display, -1, gx, gy, 0)
            moved = True
            print(f"X11(XTest): Moved to ({gx}, {gy})")
            
        if not moved:
            x11.XWarpPointer(display, 0, root, 0, 0, 0, 0, gx, gy)
            print(f"X11(Warp): Warped to ({gx}, {gy})")
            
        x11.XFlush(display)
        time.sleep(0.5)
        return gx, gy
        
    except Exception as e:
        print(f"X11 Error: {e}")
        return None, None
    finally:
        x11.XCloseDisplay(display)


def get_focused_node(node):
    try:
        # Check by state name string to avoid importing pyatspi
        if 'focused' in node.state.getNames():
            return node
    except Exception:
        pass
    try:
        for child in node.children:
            res = get_focused_node(child)
            if res:
                return res
    except Exception:
        pass
    return None


# Reduce default timeout to speed up failures
# config.config.searchCutoffCount = 5 

# Path to the generated journal file in the CI environment
JOURNAL_FILE = "/build/tests/fixtures/logs/testCase1/system.journal"

@pytest.fixture(scope="session")
def app():
    print(f"Launching gnome-logs with {JOURNAL_FILE}...")
    # Start the app in the background
    proc = subprocess.Popen(["gnome-logs", JOURNAL_FILE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    # Wait for the application to start and register with AT-SPI
    time.sleep(5)
    
    app_obj = None
    try:
        # Connect to the application via Dogtail
        # Retry connecting for a few seconds
        for _ in range(10):
            try:
                app_obj = root.application('gnome-logs')
                if app_obj:
                    break
            except Exception:
                pass
            time.sleep(1)
        
        if not app_obj:
            raise Exception("Could not connect to gnome-logs application")
            
        yield app_obj

    except Exception as e:
        print(f"Failed to connect to application: {e}")
        raise e
    finally:
        print("Terminating gnome-logs...")
        proc.terminate()
        proc.wait()

def dump_tree(node, depth=0):
    """Recursively dump the UI tree."""
    try:
        if depth > 5: return # Reduce depth to avoid spam
        # Clean text for printing
        text_val = node.text
        if text_val: text_val = text_val.strip()
        print("  " * depth + f"{node.roleName}: '{node.name}' (text: '{text_val}')")
        for child in node.children:
            dump_tree(child, depth + 1)
    except Exception as e:
        print(f"Error dumping node: {e}")

def deep_search_node(node, target):
    """Recursively search a node's subtree for a name/text match."""
    # Check current node
    if (node.name and target in node.name) or (node.text and target in node.text):
        return node
    # Check children
    for child in node.children:
        res = deep_search_node(child, target)
        if res: return res
    return None

def find_list_and_verify_entry(app, message, timeout=10):
    """
    Finds the main list and searches specifically within its items for the message.
    """
    start_time = time.time()
    last_exception = None
    log_list = None
    
    print(f"Searching for message '{message}'...")
    
    while time.time() - start_time < timeout:
        try:
            # 1. Find the list container. 
            lists = app.findChildren(lambda x: x.roleName == 'list')
            
            found_item = None
            log_list = None
            
            for cand_list in lists:
                if not cand_list.children:
                    continue
                
                # Assume the list with children is the one we want
                log_list = cand_list 
                
                # Check items in this list using deep search on each item
                # This ensures we find labels nested in panels in rows
                for item in cand_list.children:
                    found_item = deep_search_node(item, message)
                    if found_item:
                        return found_item
                
                # If we found a populated list but no match, keep searching (maybe it refreshes)
                if log_list:
                    break 

        except Exception as e:
            last_exception = e
        
        time.sleep(0.5)
        
    # Failure
    if log_list:
        print("--- DEBUG: List found but entry not found. Dumping List content ---")
        dump_tree(log_list)
    else:
        print("--- DEBUG: No list found. Dumping App content ---")
        dump_tree(app)
    
    raise Exception(f"Timeout waiting for message '{message}'. Last error: {last_exception}")

def test_important_category_default(app):
    """
    Verify that the 'Important' category (default or explicit) contains the high priority message.
    """
    target = "Test Important Message"
    print("--- Test Important Category ---")
    
    # Try to click Important explicitly
    try:
        # Use a faster search for the sidebar button
        cat = app.findChild(lambda x: "Important" in x.name, retry=False)
        
        if cat:
            cat.click()
            time.sleep(1)
    except Exception:
        pass # Assume default view

    try:
        entry = find_list_and_verify_entry(app, target)
        print(f"Found entry: {entry.name}")
    except Exception as e:
        pytest.fail(f"Could not find '{target}' in Important view: {e}")

@pytest.mark.parametrize("category, message", [
    ("All", "Test System Message"),
    ("Applications", "Test Application Message"),
    ("System", "Test System Message"),
    ("Hardware", "Test Hardware Message"),
    ("Security", "Test Security Message")
])
def test_category_filters(app, category, message):
    """
    Switch to each category and verify the specific generated log message appears.
    """
    print(f"Testing Category: {category}")
    
    # Check window state
    try:
        win = app.children[0]
        # Force larger size for sidebar visibility
        # Position window to top-left to ensure visibility
        print(f"Initial Window: {win.name} | Size: {win.size} | Position: {win.position}")
        
        win.position = (0, 0)
        # Match Weston output size (1280x960) to ensure full coverage/alignment
        target_w, target_h = 1280, 960
        if win.size != (target_w, target_h):
            print(f"Resizing window to {target_w}x{target_h}...")
            win.size = (target_w, target_h)

        time.sleep(1)
        print(f"Updated Window: {win.name} | Size: {win.size} | Position: {win.position}")
    except Exception as e:
        print(f"Window management error: {e}")

    # 1. Click the category in the sidebar

    try:
        # Find the Sidebar List (Narrow list)
        sidebar_list = None
        lists = app.findChildren(lambda x: x.roleName == 'list')
        for l in lists:
            # Sidebar is narrow (observed ~114px). Event list is wide (~1085px).
            if l.size[0] > 0 and l.size[0] < 400:
                sidebar_list = l
                break
        
        if not sidebar_list:
            print("WARNING: Could not identify sidebar list by size. Trying by child count/content.")
            # Fallback: Find list containing "Important"
            for l in lists:
                 if l.childCount > 0:
                     # Check first labeled child
                     c = l.children[0]
                     # Deep search for "Important" label in first child
                     if deep_search_node(c, "Important"):
                         sidebar_list = l
                         break

        if sidebar_list:
            print(f"Sidebar List Found: {sidebar_list.name} | Size: {sidebar_list.size}")
            
            # DEBUG: Print all children of sidebar list to check geometry
            print("--- Sidebar Children Debug ---")
            for child in sidebar_list.children:
                print(f"Child: {child.roleName} | Name: '{child.name}' | Text: '{child.text}' | Pos: {child.position} | Size: {child.size}")
                for grandchild in child.children:
                     print(f"  Grandchild: {grandchild.roleName} | Name: '{grandchild.name}' | Text: '{grandchild.text}' | Pos: {grandchild.position} | Size: {grandchild.size}")
            print("------------------------------")

            # Search for the label corresponding to the category
            category_label = deep_search_node(sidebar_list, category)
            
            if category_label:
                # Issue: AT-SPI reports all list items at (0,0) in Wayland.
                # Strategy: Use AT-SPI Actions (preferred) -> Focus+Keys (fallback).
                # Mouse clicks are unreliable due to coordinate mapping issues.
                
                # Find the actual List Item node (parent of the label usually, or the label itself might trigger)
                # We need the clickable element.
                # 'sidebar_list' children are the rows.
                
                target_row = None
                for child in sidebar_list.children:
                    if deep_search_node(child, category):
                        target_row = child
                        break
                
                if target_row:
                    print(f"Target Row found: {target_row.name} ({target_row.roleName})")
                    
                    # Visual Feedback: Attempt to move mouse to the row
                    try:
                        # Note: In Wayland/Weston, coordinates might be window-relative or global.
                        # Since we now have DISPLAY access (Host X11), absoluteMotion moves the host cursor.
                        # If target_row.position is relative to Weston window (0,0), 
                        # this might move cursor to top-left of Host screen unless we add offset.
                        # But let's try moving to the reported position.
                        # WARN: AT-SPI often reports (0,0) for list items in Wayland/GTK4.
                        # We must manually calculate position if we detect (0,0).
                        rx, ry = target_row.position
                        rw, rh = target_row.size
                        
                        if rx == 0 and ry == 0:
                            # AT-SPI coordinate bug detected. Use manual layout.
                            # Find index of this row in parent
                            idx = sidebar_list.children.index(target_row)
                            # Assume standard row height if reported size is reliable, else guess
                            row_h = rh if rh > 0 else 18
                            
                            # Get parent position (sidebar list) - usually correct-ish or relative to window
                            prx, pry = sidebar_list.position
                            if prx == 0 and pry == 0: 
                                # If parent is also 0,0, assume window position (0,0) + standard sidebar offset
                                # Sidebar usually starts below headerbar (approx ~50px down?)
                                prx, pry = 0, 0 
                            
                            # Calculate Y based on index
                            # If sidebar position is absolute, we are good. 
                            # If sidebar item is 0,0, likely parent is too. 
                            # Let's assume list starts at top of sidebar area.
                            rx = prx
                            ry = pry + (idx * row_h)
                            print(f"Manual Layout Calculation: Index {idx}, RowH {row_h} -> ({rx}, {ry})")

                        cx, cy = int(rx + rw/2), int(ry + rh/2)
                        
                        # Use direct X11 fallback
                        print(f"Moving mouse cursor to ({cx}, {cy}) for visual feedback/interaction...")
                        gx, gy = move_mouse_x11(cx, cy)
                        
                        # Trigger Click using robust X11 method
                        try:
                            time.sleep(0.2)
                            if gx is not None and gy is not None:
                                print(f"Clicking at Global ({gx}, {gy})")
                                click_mouse_x11(gx, gy)
                            else:
                                print("Skipping click due to unknown global coordinates")
                        except Exception as e: 
                            print(f"Click failed: {e}")
                        
                        time.sleep(0.2)
                    except Exception as e:
                        print(f"Visual mouse move failed: {e}")

                    # Method 1: AT-SPI Actions (Activate/Click)
                    action_performed = False
                    try:
                        actions = target_row.actions
                        print(f"Available actions: {actions.keys()}")
                        
                        if 'activate' in actions:
                            print("Triggering 'activate' action...")
                            actions['activate'].do()
                            action_performed = True
                        elif 'click' in actions:
                             print("Triggering 'click' action...")
                             actions['click'].do()
                             action_performed = True
                    except Exception as e:
                        print(f"Action trigger failed: {e}")

                    if action_performed:
                        time.sleep(1)
                    else:
                        # Method 2: Focus + Selection
                        print("Fallback to Focus + Keyboard Selection")
                        try:
                             target_row.grabFocus()
                             time.sleep(0.5)
                        except Exception as e:
                             print(f"Focus/Key interaction failed: {e!r}")
                             print(f"  Debug Message: {str(e)}")
                             if hasattr(e, 'code'): print(f"  Debug Code: {e.code}")
                             if hasattr(e, 'dbus_error_name'): print(f"  DBus Error: {e.dbus_error_name}")

                else:
                    print(f"Could not locate row for category '{category}'") 
                    
                    print("Navigation complete. Waiting for UI update...")
                    time.sleep(3.0)
                    

                # If target Row was not found by direct action search, we might be in this block
                if not target_row:
                    print(f"Could not key row for '{category}'.")
            
            else:
                print(f"Label for '{category}' not found in sidebar.")

        else:
            print("CRITICAL: Sidebar list object not found in tree.")
            dump_tree(app)
            pytest.fail("Sidebar list not found")

    except Exception as e:
        print(f"Navigation logic crash: {e}")
        dump_tree(app)
        pytest.fail(f"Navigation failed: {e}")

    # 2. Verify the message exists
    try:
        # Slightly longer timeout for category switch
        entry = find_list_and_verify_entry(app, message, timeout=10)
        assert entry is not None
        print(f"Found entry: {entry.name}")
    except Exception as e:
        pytest.fail(f"Message '{message}' not found in category '{category}': {e}")
