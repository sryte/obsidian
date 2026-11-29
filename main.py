import os
import sys
import time
import json
import base64
import hashlib
import threading
import psutil
import ctypes
import subprocess
import customtkinter as ctk
from PIL import Image, ImageDraw
import datetime

# --- PATH LOGIC ---
if "__compiled__" in globals() or getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(BASE_DIR, "data.dat")
HOSTS_PATH = r"C:\Windows\System32\drivers\etc\hosts"

# --- CONFIGURATION ---
CHECK_INTERVAL = 1.5 

# HARDCORE MODE: Block all bypass vectors
BLACKLIST_APPS = {
    "taskmgr.exe",        # Task Manager
    "systemsettings.exe", # Windows 10/11 Settings App
    "control.exe",        # Classic Control Panel
    "cmd.exe",            # Command Prompt
    "powershell.exe",     # PowerShell
    "regedit.exe",        # Registry Editor
    "mmc.exe"             # Microsoft Management Console
}

SYSTEM_SAFE_PATHS = [
    "c:\\windows\\", 
    "c:\\programdata\\"
]
SYSTEM_SAFE_NAMES = {
    "explorer.exe", "svchost.exe", "smss.exe", "wininit.exe", 
    "services.exe", "lsass.exe", "csrss.exe", "conhost.exe",
    "dwm.exe", "fontdrvhost.exe", "spoolsv.exe", "sihost.exe",
    "taskhostw.exe", "ctfmon.exe", "searchui.exe", "shellexperiencehost.exe",
    "startmenuexperiencehost.exe", "RuntimeBroker.exe"
}

# Theme Configuration
ctk.set_appearance_mode("light")
ctk.set_default_color_theme("green")

PRIMARY_BG = "#f0f2f5"      
FRAME_BG = "#ffffff"        
ACCENT_GREEN = "#5ba127"    
ACCENT_HOVER = "#4a851f"    
TEXT_PRIMARY = "#2b2b2b"    
TEXT_SECONDARY = "#6c757d"  
BORDER_COLOR = "#dee2e6"    

# --- GLOBAL STATE ---
current_config = None
is_unlocking = False 
setup_window_open = False
unlock_window_open = False
tray_icon = None # Global reference for dynamic menu updates

# --- HOSTS FILE MANAGEMENT (WEBSITE BLOCKING) ---
def block_websites(domains):
    if not domains: return
    try:
        with open(HOSTS_PATH, 'r') as f:
            content = f.read()
        
        new_entries = []
        for domain in domains:
            if f"127.0.0.1 {domain}" not in content:
                new_entries.append(f"127.0.0.1 {domain}\n")
                new_entries.append(f"127.0.0.1 www.{domain}\n")
        
        if new_entries:
            with open(HOSTS_PATH, 'a') as f:
                f.write("\n# OBSIDIAN_BLOCK_START\n")
                f.writelines(new_entries)
                f.write("# OBSIDIAN_BLOCK_END\n")
    except Exception as e:
        pass

def unblock_websites():
    try:
        if not os.path.exists(HOSTS_PATH): return
        with open(HOSTS_PATH, 'r') as f:
            lines = f.readlines()
        
        with open(HOSTS_PATH, 'w') as f:
            in_block = False
            for line in lines:
                if line.strip() == "# OBSIDIAN_BLOCK_START":
                    in_block = True
                    continue
                elif line.strip() == "# OBSIDIAN_BLOCK_END":
                    in_block = False
                    continue
                
                if not in_block:
                    f.write(line)
    except Exception as e:
        pass

# --- ENCRYPTION & CONFIG ---
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def save_config(config_dict):
    encoded = base64.b64encode(json.dumps(config_dict).encode()).decode()
    try:
        with open(CONFIG_FILE, "w") as f:
            f.write(encoded)
    except Exception as e:
        pass

def load_config():
    if not os.path.exists(CONFIG_FILE):
        return None
    try:
        with open(CONFIG_FILE, "r") as f:
            decoded = base64.b64decode(f.read().encode()).decode()
            return json.loads(decoded)
    except:
        return None

# --- PROCESS MANAGEMENT ---
def get_visible_pids():
    visible_pids = set()
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def foreach_window(hwnd, lParam):
        if ctypes.windll.user32.IsWindowVisible(hwnd):
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                pid = ctypes.c_ulong()
                ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                visible_pids.add(pid.value)
        return True
    ctypes.windll.user32.EnumWindows(WNDENUMPROC(foreach_window), 0)
    return visible_pids

def is_system_process(name, exe):
    name = (name or "").lower()
    if name in SYSTEM_SAFE_NAMES: return True
    exe = (exe or "").lower()
    if exe:
        for safe_path in SYSTEM_SAFE_PATHS:
            if safe_path in exe: return True
    return False

def get_user_apps():
    """Returns a dictionary mapping physical EXE paths to friendly app names."""
    apps = {}
    visible_pids = get_visible_pids()
    for pid in visible_pids:
        try:
            p = psutil.Process(pid)
            name = p.name()
            try: 
                raw_exe = p.exe()
                exe = os.path.realpath(raw_exe).lower() if raw_exe else ""
            except psutil.AccessDenied: exe = ""
            
            if exe and not is_system_process(name, exe): 
                apps[exe] = name
        except: pass
    return apps

def is_time_between(start_str, end_str):
    try:
        now = datetime.datetime.now().time()
        start = datetime.datetime.strptime(start_str, "%H:%M").time()
        end = datetime.datetime.strptime(end_str, "%H:%M").time()
        if start <= end:
            return start <= now <= end
        else:
            return start <= now or now <= end
    except:
        return False

# --- WARDEN LOOP (HEART OF THE APP) ---
def warden_loop():
    global is_unlocking, current_config, tray_icon
    
    current_pid = os.getpid()
    parent_pid = os.getppid()
    my_exe_name = os.path.basename(sys.executable).lower()
    
    unblock_websites()
    is_currently_blocking_hosts = False
    
    while True:
        config_data = current_config
        
        # If no config is active, clean up and idle
        if not config_data:
            if is_currently_blocking_hosts:
                unblock_websites()
                is_currently_blocking_hosts = False
            time.sleep(CHECK_INTERVAL)
            continue
            
        # Tamper protection
        if not is_unlocking and not os.path.exists(CONFIG_FILE):
            save_config(config_data)
            
        mode = config_data.get("lock_type")
        whitelist_paths = config_data.get("whitelist", []) # Now stores PATHS, not names
        blocked_sites = config_data.get("blocked_websites", [])
        
        should_block = True
        
        if mode == "schedule":
            should_block = is_time_between(config_data.get("start_time"), config_data.get("end_time"))
        elif mode == "until time":
            if time.time() > config_data.get("unlock_time", 0):
                should_block = False
                unblock_websites()
                is_currently_blocking_hosts = False
                if os.path.exists(CONFIG_FILE): os.remove(CONFIG_FILE)
                current_config = None # End session natively
                if tray_icon: root.after(0, tray_icon.update_menu) # Thread-safe tray update!
                continue

        if should_block and not is_currently_blocking_hosts:
            block_websites(blocked_sites)
            is_currently_blocking_hosts = True
        elif not should_block and is_currently_blocking_hosts:
            unblock_websites()
            is_currently_blocking_hosts = False

        if should_block:
            visible_pids = get_visible_pids()
            visible_app_names = set()
            
            for pid in visible_pids:
                try: 
                    p = psutil.Process(pid)
                    if p.pid not in (current_pid, parent_pid):
                        visible_app_names.add(p.name().lower())
                except: pass
            
            pids_to_kill = set()
            for p in psutil.process_iter(['pid', 'name', 'exe']):
                try:
                    pid = p.info.get('pid')
                    
                    if pid in (current_pid, parent_pid): continue 
                    
                    name = (p.info.get('name') or "").lower()
                    raw_exe = p.info.get('exe') or ""
                    exe = os.path.realpath(raw_exe).lower() if raw_exe else ""
                    if not name: continue
                    
                    if name in BLACKLIST_APPS:
                        pids_to_kill.add(pid)
                        continue
                        
                    if is_system_process(name, exe): continue
                    
                    if name in visible_app_names:
                        # Path-based checking prevents renaming loopholes
                        if exe not in whitelist_paths and name != my_exe_name:
                            pids_to_kill.add(pid)
                except: pass
                    
            for pid in pids_to_kill:
                try: 
                    subprocess.run(
                        ['taskkill', '/F', '/PID', str(pid), '/T'], 
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        stdout=subprocess.DEVNULL, 
                        stderr=subprocess.DEVNULL
                    )
                except: pass
                
        time.sleep(CHECK_INTERVAL)

# --- SYSTEM TRAY & GUI ---
def trigger_full_unlock(prompt):
    """Safely disarms the blocker without closing the background process."""
    global is_unlocking, current_config, unlock_window_open, tray_icon
    is_unlocking = True
    unblock_websites()
    if os.path.exists(CONFIG_FILE):
        os.remove(CONFIG_FILE)
    current_config = None
    is_unlocking = False
    unlock_window_open = False
    if prompt: prompt.destroy()
    if tray_icon: root.after(0, tray_icon.update_menu) # Thread-safe tray update!

def show_unlock_window():
    global unlock_window_open, current_config
    if unlock_window_open: return
    
    config_data = current_config
    if not config_data: return
    
    unlock_window_open = True
    
    prompt = ctk.CTkToplevel(root)
    prompt.title("Obsidian Status")
    prompt.geometry("450x380")
    prompt.configure(fg_color=PRIMARY_BG)
    prompt.attributes("-topmost", True)
    prompt.resizable(False, False)
    
    icon_path = os.path.join(BASE_DIR, "icon.ico")
    if os.path.exists(icon_path):
        prompt.after(200, lambda: prompt.iconbitmap(icon_path))
    
    def on_closing():
        global unlock_window_open
        unlock_window_open = False 
        prompt.destroy()
        
    prompt.protocol("WM_DELETE_WINDOW", on_closing)

    main_frame = ctk.CTkFrame(prompt, fg_color=FRAME_BG, border_color=BORDER_COLOR, border_width=1, corner_radius=15)
    main_frame.pack(pady=20, padx=20, fill="both", expand=True)

    title_label = ctk.CTkLabel(main_frame, text="Obsidian", font=("Segoe UI Black", 22), text_color=TEXT_PRIMARY)
    title_label.pack(pady=(20, 5))
    
    lock_type = config_data.get("lock_type", "password")
    
    if lock_type == "password":
        desc_label = ctk.CTkLabel(main_frame, text="Enter password:", font=("Segoe UI", 14), text_color=TEXT_PRIMARY)
        desc_label.pack(pady=(0, 15))

        pwd_entry = ctk.CTkEntry(main_frame, show="*", width=250, placeholder_text="Password", border_color=BORDER_COLOR, fg_color="#f8f9fa", text_color=TEXT_PRIMARY)
        pwd_entry.pack(pady=5)
        pwd_entry.focus() 

        error_label = ctk.CTkLabel(main_frame, text="", text_color="#ff4444", font=("Segoe UI", 12))
        error_label.pack(pady=5)

        def attempt_unlock():
            pwd = pwd_entry.get()
            if hash_password(pwd) == config_data.get('password_hash'):
                trigger_full_unlock(prompt)
            else:
                error_label.configure(text="Incorrect password.")
                pwd_entry.delete(0, 'end')

        prompt.bind('<Return>', lambda event: attempt_unlock())
        btn = ctk.CTkButton(main_frame, text="Unlock", command=attempt_unlock, fg_color=ACCENT_GREEN, hover_color=ACCENT_HOVER, text_color="#ffffff", font=("Segoe UI", 14, "bold"), height=40)
        btn.pack(pady=15)

    elif lock_type == "until time":
        unlock_time = config_data.get("unlock_time", 0)
        target_str = datetime.datetime.fromtimestamp(unlock_time).strftime('%Y-%m-%d %H:%M')
        info_label = ctk.CTkLabel(main_frame, text=f"Locked until: {target_str}", font=("Segoe UI", 14), text_color=TEXT_SECONDARY)
        info_label.pack(pady=(0, 5))
        
        timer_label = ctk.CTkLabel(main_frame, text="...", font=("Segoe UI Black", 28), text_color=ACCENT_GREEN)
        timer_label.pack(pady=(15, 20))
        
        btn = ctk.CTkButton(main_frame, text="Unlock", fg_color=ACCENT_GREEN, hover_color=ACCENT_HOVER, text_color="#ffffff", font=("Segoe UI", 14, "bold"), height=40)
        
        def update_timer():
            if not prompt.winfo_exists(): return
            if not current_config: return # Automatically close if expired natively
            remaining = unlock_time - time.time()
            if remaining > 0:
                days = int(remaining // 86400)
                rem_sec = remaining % 86400
                hours, rem_sec = divmod(int(rem_sec), 3600)
                mins, secs = divmod(rem_sec, 60)
                time_str = f"{days}d {hours:02d}:{mins:02d}:{secs:02d}" if days > 0 else f"{hours:02d}:{mins:02d}:{secs:02d}"
                timer_label.configure(text=time_str)
                prompt.after(1000, update_timer)
            else:
                timer_label.configure(text="Time's up.", text_color=ACCENT_GREEN)
                info_label.configure(text="Unlocked.")
                btn.configure(command=lambda: trigger_full_unlock(prompt))
                btn.pack(pady=10)

        update_timer()
        
    elif lock_type == "schedule":
        start_t = config_data.get("start_time")
        end_t = config_data.get("end_time")
        
        info_label = ctk.CTkLabel(main_frame, text=f"Daily Schedule: {start_t} to {end_t}", font=("Segoe UI", 14), text_color=TEXT_SECONDARY)
        info_label.pack(pady=(0, 15))
        
        status_label = ctk.CTkLabel(main_frame, text="Checking status...", font=("Segoe UI Black", 20))
        status_label.pack(pady=(15, 20))
        
        btn = ctk.CTkButton(main_frame, text="Disable Schedule", fg_color="#ff4444", hover_color="#cc0000", text_color="#ffffff", font=("Segoe UI", 14, "bold"), height=40)
        
        def update_sched_status():
            if not prompt.winfo_exists(): return
            if not current_config: return
            if is_time_between(start_t, end_t):
                status_label.configure(text="STATUS: ACTIVE", text_color="#ff4444")
                btn.pack_forget() 
            else:
                status_label.configure(text="STATUS: INACTIVE", text_color=ACCENT_GREEN)
                btn.configure(command=lambda: trigger_full_unlock(prompt))
                btn.pack(pady=10) 
            prompt.after(5000, update_sched_status)
            
        update_sched_status()

def show_setup_window():
    global setup_window_open, current_config, tray_icon
    if setup_window_open: return
    setup_window_open = True
    
    prompt = ctk.CTkToplevel(root)
    prompt.title("Obsidian Setup") 
    prompt.geometry("550x760")
    prompt.configure(fg_color=PRIMARY_BG)
    prompt.resizable(False, False)
    
    def on_closing():
        global setup_window_open
        setup_window_open = False
        prompt.destroy()
        
    prompt.protocol("WM_DELETE_WINDOW", on_closing)
    
    icon_path = os.path.join(BASE_DIR, "icon.ico")
    if os.path.exists(icon_path): prompt.after(200, lambda: prompt.iconbitmap(icon_path))
    
    content_frame = ctk.CTkFrame(prompt, fg_color=FRAME_BG, border_color=BORDER_COLOR, border_width=1, corner_radius=15)
    content_frame.pack(pady=20, padx=20, fill="both", expand=True)

    header_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
    header_frame.pack(pady=(15, 5))

    title_lbl = ctk.CTkLabel(header_frame, text="Obsidian", font=("Segoe UI Black", 32), text_color=TEXT_PRIMARY)
    title_lbl.pack()
    desc_lbl = ctk.CTkLabel(header_frame, text="Configure your focus environment.", font=("Segoe UI", 14), text_color=TEXT_SECONDARY)
    desc_lbl.pack()
    
    tabview = ctk.CTkTabview(content_frame, fg_color="#f8f9fa", border_color=BORDER_COLOR, border_width=1, segmented_button_selected_color=ACCENT_GREEN, segmented_button_selected_hover_color=ACCENT_HOVER)
    tabview.pack(pady=10, padx=20, fill="both", expand=True)
    tabview.add("Allowed Apps")
    tabview.add("Blocked Sites")
    
    scroll_frame = ctk.CTkScrollableFrame(tabview.tab("Allowed Apps"), fg_color="transparent")
    scroll_frame.pack(fill="both", expand=True)
    
    apps = get_user_apps()
    checkboxes = {}
    if not apps:
        empty_lbl = ctk.CTkLabel(scroll_frame, text="No visible apps found.\nOpen the apps you want to use, then restart Setup.", text_color=TEXT_SECONDARY, font=("Segoe UI", 12))
        empty_lbl.pack(pady=40)
    else:
        for exe_path, app_name in apps.items():
            var = ctk.StringVar(value="off")
            # Displays the app name, but secretly saves the PATH
            cb = ctk.CTkCheckBox(scroll_frame, text=app_name, variable=var, onvalue="on", offvalue="off", fg_color=ACCENT_GREEN, hover_color=ACCENT_HOVER, border_color=BORDER_COLOR, text_color=TEXT_PRIMARY, font=("Segoe UI", 13))
            cb.pack(pady=6, anchor="w", padx=10)
            checkboxes[exe_path] = var

    site_desc = ctk.CTkLabel(tabview.tab("Blocked Sites"), text="Enter domains to block (one per line)\ne.g. youtube.com", text_color=TEXT_SECONDARY)
    site_desc.pack(pady=(5,5))
    websites_textbox = ctk.CTkTextbox(tabview.tab("Blocked Sites"), fg_color="#ffffff", border_color=BORDER_COLOR, border_width=1, text_color=TEXT_PRIMARY)
    websites_textbox.pack(pady=5, padx=10, fill="both", expand=True)

    lock_mode = ctk.StringVar(value="Password")
    lock_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
    lock_frame.pack(pady=5, fill="x")
    
    seg_btn = ctk.CTkSegmentedButton(lock_frame, values=["Password", "Until Time", "Schedule"], variable=lock_mode, 
                                     selected_color=ACCENT_GREEN, selected_hover_color=ACCENT_HOVER, unselected_color="#e9ecef", unselected_hover_color="#dde2e6", text_color=TEXT_PRIMARY)
    seg_btn.pack(pady=10)
    
    pwd_container = ctk.CTkFrame(lock_frame, fg_color="transparent")
    pwd_entry = ctk.CTkEntry(pwd_container, show="*", placeholder_text="Password", width=320, border_color=BORDER_COLOR, fg_color="#ffffff", text_color=TEXT_PRIMARY)
    pwd_entry.pack(pady=5)
    pwd_confirm = ctk.CTkEntry(pwd_container, show="*", placeholder_text="Confirm password", width=320, border_color=BORDER_COLOR, fg_color="#ffffff", text_color=TEXT_PRIMARY)
    pwd_confirm.pack(pady=5)
    
    until_container = ctk.CTkFrame(lock_frame, fg_color="transparent")
    dt_frame = ctk.CTkFrame(until_container, fg_color="transparent")
    dt_frame.pack(pady=5)
    now = datetime.datetime.now()
    date_entry = ctk.CTkEntry(dt_frame, width=155, placeholder_text="YYYY-MM-DD", border_color=BORDER_COLOR, fg_color="#ffffff", text_color=TEXT_PRIMARY)
    date_entry.insert(0, now.strftime("%Y-%m-%d"))
    date_entry.pack(side="left", padx=(0, 5))
    time_entry = ctk.CTkEntry(dt_frame, width=155, placeholder_text="HH:MM (24h)", border_color=BORDER_COLOR, fg_color="#ffffff", text_color=TEXT_PRIMARY)
    time_entry.insert(0, (now + datetime.timedelta(hours=1)).strftime("%H:%M"))
    time_entry.pack(side="left", padx=(5, 0))
    timer_desc = ctk.CTkLabel(until_container, text="Locks everything strictly until exact time.", text_color=TEXT_SECONDARY, font=("Segoe UI", 11))
    timer_desc.pack(pady=2)

    sched_container = ctk.CTkFrame(lock_frame, fg_color="transparent")
    sc_frame = ctk.CTkFrame(sched_container, fg_color="transparent")
    sc_frame.pack(pady=5)
    sched_start = ctk.CTkEntry(sc_frame, width=155, placeholder_text="Start HH:MM", border_color=BORDER_COLOR, fg_color="#ffffff", text_color=TEXT_PRIMARY)
    sched_start.insert(0, "18:00")
    sched_start.pack(side="left", padx=(0, 5))
    sched_end = ctk.CTkEntry(sc_frame, width=155, placeholder_text="End HH:MM", border_color=BORDER_COLOR, fg_color="#ffffff", text_color=TEXT_PRIMARY)
    sched_end.insert(0, "22:00")
    sched_end.pack(side="left", padx=(5, 0))
    sched_desc = ctk.CTkLabel(sched_container, text="Automatically enforces block between these hours.", text_color=TEXT_SECONDARY, font=("Segoe UI", 11))
    sched_desc.pack(pady=2)

    def update_lock_ui(*args):
        pwd_container.pack_forget()
        until_container.pack_forget()
        sched_container.pack_forget()
        if lock_mode.get() == "Password": pwd_container.pack(pady=5)
        elif lock_mode.get() == "Until Time": until_container.pack(pady=5)
        elif lock_mode.get() == "Schedule": sched_container.pack(pady=5)

    lock_mode.trace_add("write", update_lock_ui)
    update_lock_ui()
    
    err_lbl = ctk.CTkLabel(content_frame, text="", text_color="#ff4444", font=("Segoe UI", 12))
    err_lbl.pack(pady=0)
    
    def on_start():
        global current_config, setup_window_open, tray_icon
        mode = lock_mode.get().lower()
        config_dict = {"lock_type": mode}
        
        raw_domains = websites_textbox.get("1.0", "end").splitlines()
        clean_domains = []
        for d in raw_domains:
            d = d.replace("https://", "").replace("http://", "").strip("/")
            if d.startswith("www."): d = d[4:]
            if d: clean_domains.append(d)
        config_dict["blocked_websites"] = clean_domains
        config_dict["whitelist"] = [path for path, var in checkboxes.items() if var.get() == "on"]

        if mode == "password":
            pwd1, pwd2 = pwd_entry.get(), pwd_confirm.get()
            if not pwd1 or pwd1 != pwd2:
                err_lbl.configure(text="Passwords do not match or are empty.")
                return
            config_dict["password_hash"] = hash_password(pwd1)
            
        elif mode == "until time":
            try:
                target_dt = datetime.datetime.strptime(f"{date_entry.get().strip()} {time_entry.get().strip()}", "%Y-%m-%d %H:%M")
                if target_dt.timestamp() <= time.time():
                    err_lbl.configure(text="Time must be in the future.")
                    return
                config_dict["unlock_time"] = target_dt.timestamp()
            except ValueError:
                err_lbl.configure(text="Invalid format. Use YYYY-MM-DD and HH:MM.")
                return
                
        elif mode == "schedule":
            try:
                datetime.datetime.strptime(sched_start.get().strip(), "%H:%M")
                datetime.datetime.strptime(sched_end.get().strip(), "%H:%M")
                config_dict["start_time"] = sched_start.get().strip()
                config_dict["end_time"] = sched_end.get().strip()
            except ValueError:
                err_lbl.configure(text="Invalid schedule format. Use HH:MM.")
                return
            
        save_config(config_dict)
        current_config = config_dict
        setup_window_open = False
        prompt.destroy()
        if tray_icon: root.after(0, tray_icon.update_menu) # Thread-safe tray update!
        
    btn = ctk.CTkButton(content_frame, text="Focus", command=on_start, fg_color=ACCENT_GREEN, hover_color=ACCENT_HOVER, text_color="#ffffff", font=("Segoe UI", 16, "bold"), height=45, corner_radius=8)
    btn.pack(pady=(5, 15))

def create_tray_image():
    icon_path = os.path.join(BASE_DIR, "icon.ico")
    if os.path.exists(icon_path):
        return Image.open(icon_path)
        
    image = Image.new('RGBA', (64, 64), color=(0, 0, 0, 0))
    dc = ImageDraw.Draw(image)
    dc.ellipse([8, 8, 56, 56], fill=(240, 240, 240), outline=(91, 161, 39), width=4)
    dc.polygon([(32, 20), (44, 40), (20, 40)], fill=(91, 161, 39))
    return image

def start_tray():
    global tray_icon
    import pystray
    from pystray import MenuItem as item
    image = create_tray_image()
    
    def is_setup_visible(menu_item):
        return current_config is None

    def is_unlock_visible(menu_item):
        return current_config is not None

    def is_quit_visible(menu_item):
        return current_config is None

    menu = pystray.Menu(
        item('Setup', lambda icon, menu_item: root.after(0, show_setup_window), visible=is_setup_visible),
        item('Unlock', lambda icon, menu_item: root.after(0, show_unlock_window), visible=is_unlock_visible),
        item('Quit', lambda icon, menu_item: os._exit(0), visible=is_quit_visible)
    )
    
    tray_icon = pystray.Icon("Obsidian", image, "Obsidian Blocker", menu)
    tray_icon.run()

if __name__ == "__main__":
    try:
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\ObsidianBlockerMutex")
        if ctypes.windll.kernel32.GetLastError() == 183:  
            sys.exit(0)

        try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('obsidian.warden.app.1')
        except: pass

        root = ctk.CTk()
        root.withdraw()
        
        current_config = load_config()
        
        killer_thread = threading.Thread(target=warden_loop, daemon=True)
        killer_thread.start()
        
        tray_thread = threading.Thread(target=start_tray, daemon=True)
        tray_thread.start()
        
        root.mainloop()
    except Exception as e:
        import traceback, tkinter as tk; from tkinter import messagebox
        log_path = os.path.join(BASE_DIR, "crash.log")
        with open(log_path, "w") as f: 
            f.write("CRASH REPORT:\n" + traceback.format_exc())
        err_root = tk.Tk(); err_root.withdraw()
        messagebox.showerror("Crash", f"Obsidian crashed:\n{e}\n\nCheck crash.log for details.")