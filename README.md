# Obsidian

A strict Windows focus and distraction blocker that runs quietly in the system tray. Obsidian blocks non-whitelisted applications, closes common bypass tools, and blocks distracting websites via the Windows `hosts` file until your focus session ends.

> [!WARNING]
> **Strict Lock Behavior:** While a focus session is active, Obsidian automatically terminates non-whitelisted visible apps as well as system/admin tools (`taskmgr.exe`, `systemsettings.exe`, `control.exe`, `cmd.exe`, `powershell.exe`, `regedit.exe`, and `mmc.exe`). Make sure you select every app you need under **Allowed Apps** before clicking **Focus**.

---

## Features

- **Whitelist-Based App Blocking:** Enumerates visible windows via Win32 `EnumWindows` and `psutil` so you can choose which apps are allowed. Matches apps by full resolved executable path (`os.path.realpath`) rather than filename alone to prevent renaming workarounds.
- **Anti-Bypass Process Blacklist:** Blocks `taskmgr.exe`, `systemsettings.exe`, `control.exe`, `cmd.exe`, `powershell.exe`, `regedit.exe`, and `mmc.exe` while active.
- **Website Blocking:** Appends blocked domains (and `www.` subdomains) to `C:\Windows\System32\drivers\etc\hosts` inside `# OBSIDIAN_BLOCK_START` / `# OBSIDIAN_BLOCK_END` markers and cleans them up when unlocked.
- **Three Lock Modes:**
  - **Password:** Unlocks only when the correct password is entered (stored as a SHA-256 hash in `data.dat`).
  - **Until Time:** Locks strictly until a specific future date and time (`YYYY-MM-DD` `HH:MM`), then unlocks automatically.
  - **Schedule:** Automatically activates and deactivates daily between configured `HH:MM` start and end times (supports overnight ranges). Can only be disabled outside active hours.
- **System Tray & Persistence:** Lives in the Windows system tray (`Setup`, `Unlock`, `Quit` when unlocked; `Unlock` when locked), prevents duplicate instances using `Global\ObsidianBlockerMutex`, and recreates `data.dat` if deleted during an active lock.

---

## Requirements

- **OS:** Windows (10 / 11, x64)
- **Privileges:** Administrator rights are required to edit `C:\Windows\System32\drivers\etc\hosts`, terminate elevated processes, and write `data.dat` inside `Program Files`.
- **Python (when running or building from source):** Python 3.11+

---

## Installation (Pre-built Installer)

1. Download `Obsidian_Installer.exe` from the repository's **Releases** page.
2. Run the installer (Administrator privileges required).
   - Installs to `Program Files\Obsidian`.
   - Registers a Windows Task Scheduler entry (`ObsidianBlocker`) to run at logon with highest privileges (`/rl highest`).
   - Adds a hidden launcher shortcut (`launcher.vbs`) to the Start Menu (and optionally the Desktop).
3. Look for the **Obsidian** icon in your Windows system tray (bottom-right taskbar overflow).

Uninstalling removes the scheduled task and stops `Obsidian.exe` automatically.

---

## Running from Source

1. Clone the repository:
   ```powershell
   git clone https://github.com/sryte/obsidian.git
   cd obsidian
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Open a terminal **as Administrator** and run:
   ```powershell
   python main.py
   ```

---

## Building the Executable & Installer

1. Compile `main.py` into `main.dist\Obsidian.exe` using [Nuitka](https://nuitka.net/):
   ```powershell
   python -m nuitka --standalone --windows-console-mode=disable --enable-plugins=tk-inter --include-data-files=icon.ico=icon.ico --windows-icon-from-ico=icon.ico --output-filename=Obsidian.exe --company-name=Obsidian --product-name=Obsidian --file-version=1.0.0.0 --product-version=1.0.0.0 main.py
   ```
2. Open [`Setup File.iss`](Setup%20File.iss) in [Inno Setup](https://jrsoftware.org/isinfo.php) and compile it to produce `Output\Obsidian_Installer.exe`.

---

## Repository Contents

- [`main.py`](main.py) — Core application, system tray UI, GUI windows, hosts-file blocker, and process warden loop.
- [`Setup File.iss`](Setup%20File.iss) — Inno Setup installer script (Task Scheduler integration & uninstaller cleanup).
- [`icon.ico`](icon.ico) — Application and installer icon.
- [`requirements.txt`](requirements.txt) — Python dependencies.

---

## Disclaimer

This software modifies the Windows `hosts` file and forcefully terminates processes (`taskkill /F /T`) while a lock is active. Provided as-is without warranty—use responsibly and at your own risk.
