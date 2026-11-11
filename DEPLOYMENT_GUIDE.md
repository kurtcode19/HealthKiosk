# UI Redesign Complete — Deploy When Pi is Available

## What Was Changed

Your Health Kiosk UI has been completely redesigned with **Apple-style minimalism**. All changes are in `main.py`.

### Before → After

**Registration UX:**
- ❌ Before: Single crowded form with 6 fields at once
- ✅ After: 3-step progressive flow (username → password → personal info)

**Design:**
- ❌ Before: Functional but cluttered, large buttons with emoji icons
- ✅ After: Clean, spacious, iOS-like with consistent blue accent (`#007AFF`)

**Validation:**
- ❌ Before: Modal popup errors
- ✅ After: Inline error messages below fields in red text

**Touchscreen:**
- ❌ Before: Buttons 64px height
- ✅ After: Buttons 44-56px (Apple standard), more comfortable for touch

---

## Quick Deployment

**Option 1: USB/SD Card (if Pi not accessible via SSH)**
1. Copy `main.py` to USB drive
2. On Pi: `cp /media/usb/main.py ~/kiosk_project/`
3. Run: `python ~/kiosk_project/main.py`

**Option 2: When Pi SSH is back online**
```bash
# From your dev machine
sshpass -p 'kurtmier123' rsync -avz --exclude 'venv/' /home/zevebcodeur/HealthKiosk/ pi@192.168.1.22:~/kiosk_project/
ssh pi@192.168.1.22
cd ~/kiosk_project
source venv/bin/activate
python main.py
```

**Option 3: Manual SCP**
```bash
scp -r /home/zevebcodeur/HealthKiosk/ pi@192.168.1.22:~/kiosk_project/
```

---

## What to Test on Pi

### Registration Flow (New 3-Step Process)
1. **Step 1: Username**
   - Enter username (e.g., "testuser")
   - Click "Continue"
   - ✓ Should show "Step 2 of 3"

2. **Step 2: Password**
   - Enter password (min 8 chars)
   - Confirm password
   - Click "Continue"
   - ✓ Should show "Step 3 of 3"

3. **Step 3: Personal Info**
   - Full name, birthdate (YYYY-MM-DD), gender
   - Click "Complete Registration"
   - ✓ Should show success and return to login

### UI Polish to Verify
- [ ] Button sizes feel touch-friendly (56px for primary)
- [ ] Text is readable at kiosk distance
- [ ] Blue accent color (`#007AFF`) is consistent
- [ ] Error messages appear below fields (red text)
- [ ] Back buttons work at each step
- [ ] Layout doesn't overflow on 1024×600 display
- [ ] Progress bars show (Step 1/3, 2/3, 3/3)

---

## Key Features

### 1. Registration: 3-Step Flow
```
STEP 1: Username → STEP 2: Password → STEP 3: Personal Info
```
- Each step is focused on one task
- User can go back and edit
- Data cached in `self.reg_data` dictionary
- Progress indicator at top of each screen

### 2. Apple Design System
- **Primary color**: `#007AFF` (iOS blue) for buttons & links
- **Accent color**: `#FF3B30` (system red) for errors
- **Typography**: Clean, readable fonts (18-20px on touchscreen)
- **Spacing**: Generous padding (40-50px margins)
- **Corners**: Consistent 12-14px border-radius

### 3. Inline Validation
- Errors appear **below** the field in red text
- No modal popups for common errors
- User can correct without losing data
- Example: "Username must be at least 3 characters"

### 4. Accessibility
- High contrast (dark text on white)
- Large touch targets (44-56px buttons)
- Readable fonts (18px+ for inputs)
- Clear visual hierarchy

---

## Screen Breakdown

### Welcome Screen
```
Health Screening

Quick health checks for your community

[Start Health Check] ← Solid blue button (no account needed)
[Log In] ← Outlined blue button
[Create Account] ← Text button
```

### Login Screen
```
Welcome back
Log in to keep your history, or continue without an account

[Username field]        [Password field]   ← side by side

[Log In] ← Blue button
[Back]  [Continue without an account] ← one row, 48px
```
"Continue without an account" starts the same anonymous guest flow as
Start Health Check on the welcome screen: measure, see results, save
anonymous community statistics. Nothing is linked to a person.

### Registration Step 1
```
Step 1 of 3
[Progress bar ███░░░░░]

Create your account
Choose your username

[Username field]

[Continue] ← Blue button
[Back] ← Text button
```

### Registration Step 2
```
Step 2 of 3
[Progress bar ██████░░░]

Secure your account
Create a strong password

[Password field]
[Confirm Password field]

[Continue] ← Blue button
[Back] ← Text button
```

### Registration Step 3
```
Step 3 of 3
[Progress bar ███████░]

Tell us about you
Complete your profile

[Full Name field]
[Date of Birth field]
[Gender dropdown]

[Complete Registration] ← Blue button
[Back] ← Text button
```

### Assessment Mode Screen
```
How would you like to check?
Both options take the same readings - only the pace is different.

[⚡ Automatic Check]        [☑ Choose Readings]
All readings, one after    Only the checks you want.
another. Just follow       Tap a card to start it.
each card.

5 readings available                          [Logout]
```
Automatic runs every available reading on a countdown. Choose Readings opens
one card per reading; tap a card, take that reading, and return to the grid
until "See Results" is tapped. Guest and logged-in users see the same choice.

### Measurement Screen
```
Health Check
Five readings, one at a time

        ❤️
Step 3 of 5 - Weight
Step on the scale with both feet and stand still
✓ 63.4 kg

[▓▓▓▓▓▓▓░░░] Progress bar

[I'm ready] ← Blue button
[Cancel]   ← replaces Logout while measuring
```
In Choose Readings, the blue button reads "Start Reading". In Automatic the
countdown (3 s, 5 s for blood pressure) replaces the tap, the button shows
"Starting in 3...", and the app advances on its own. Nothing is read until the
countdown ends or the user taps "I'm ready". The button then reads "Reading..."
with a seconds counter (a BP read can take 15 s). After each reading the card
shows the value with a green tick, or the position to correct in red. Values
outside a plausible human range (weight over 300 kg, SpO2 of 12 %, diastolic
above systolic, ...) are thrown away, so that step reappears under "Retry
Missing Readings" instead of being saved. If nobody taps for 90 s on a manual
step the check ends and returns to Welcome.

### Results Screen
```
Your Results
Patient Name

[Assessment Banner - colored based on health, with advice]

📏 Height: 170 cm
⚖️ Weight: 70 kg
📊 BMI: 24.2 Normal
🌡️ Temp: 36.8 °C Normal
❤️ Heart Rate: 72 bpm Normal
💨 SpO₂: 98% Normal
💬 BP: 120/80 Normal

[Retry 2 Missing] ← only when a reading failed
[Save Results] ← Blue button
[New Measurement] ← Text button (asks before discarding)
[Done] ← Text button (asks before leaving)
```
A missing reading shows "No reading" instead of a number. Saving shows a
confirmation and then returns to the welcome screen.

Text-entry screens (login, registration, calibration, PIN) keep the keyboard
docked for the whole form and focus the first field automatically, so a field
never has to be tapped to summon it. The title/step header is hidden on those
screens so the action buttons stay above the keyboard; other screens hide it.

---

## Color Reference

| Element | Color | Usage |
|---------|-------|-------|
| Primary Button | `#007AFF` | Main actions (Login, Continue, etc) |
| Button Hover | `#0051D5` | Darker blue on hover |
| Secondary Text | `#007AFF` | Back buttons, links |
| Error Text | `#c62828` | Validation error messages |
| Primary Text | `gray90` or `gray80` | Headings, labels |
| Muted Text | `#5b5b5b` | Descriptions, help text (6:1 contrast) |
| Background | `white` | Main background |
| Card Background | `gray95` | Results metric cards |
| Progress Bar Fill | `#007AFF` | Progress bar |
| Progress Bar Empty | `gray85` | Progress bar background |

---

## Troubleshooting

**Issue**: Buttons don't look like iOS buttons
- **Solution**: Ensure `ctk.set_default_color_theme("blue")` is set in `__init__`

**Issue**: Text is too small on kiosk screen
- **Solution**: Scaling is handled by `SCREEN_HEIGHT / PANEL_DESIGN_HEIGHT` ratio. If still too small, increase font sizes in source code (search `CTkFont(size=`)

**Issue**: Buttons are too tall/small
- **Solution**: Button heights are: 48px minimum (all touch targets, secondary included), 52px (medium), 56px (primary). Adjust in code if needed.

---

## Checking the layout
After editing a screen, verify it still fits the 1024×600 panel:

```
DISPLAY=:0 ./venv/bin/python check_layout.py            # normal
DISPLAY=:0 ./venv/bin/python check_layout.py --keyboard  # with the docked keyboard reserved
```

Both must print `all screens fit`. The `--keyboard` run reserves the 227px
docked keyboard and hides the same headers the app hides while typing.

**Issue**: Registration buttons don't work
- **Solution**: Verify `database_manager.py` has `register_user()` method (unchanged from original)

---

## Files
- ✅ **main.py** — Completely redesigned (all screens updated)
- ⏸️ **All other files** — No changes needed

---

## Next Steps

1. **Get Pi online** — Check power, network connection
2. **Copy main.py** — Use SCP, rsync, or USB
3. **Test registration flow** — Go through all 3 steps
4. **Verify UI scaling** — Check display on actual kiosk screen
5. **Commit to git** — Once verified on hardware

---

## Rollback (if needed)

If you want to revert to the old UI:
```bash
# From git history (if committed):
git checkout HEAD~1 -- main.py

# Or restore from backup
cp main.py.backup main.py
```

---

## Summary of Changes

| Area | Before | After |
|------|--------|-------|
| Registration fields | 6 at once | 3 steps (2-3 fields each) |
| Button height | 64px | 44-56px |
| Button colors | Blue/gray | Consistent `#007AFF` |
| Error handling | Modal popups | Inline red text |
| Progress indicator | Text label | Labeled bar + visual fill |
| Spacing | Compact | Generous (40-50px margins) |
| Font sizes | Mixed | Hierarchy: 32/28/18/14/13/15px |
| Validation | End of form | Per-field inline |
| Touchscreen UX | Cramped | Optimized for large buttons |

---

**Ready to deploy when your Pi is back online!** 🚀
