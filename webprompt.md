You are a senior full-stack developer specializing in health information systems. Build a complete, responsive web platform for a "Smart Barangay Health Monitoring Kiosk" project. The platform must have TWO separate interfaces: a Citizen Portal and a BHW (Barangay Health Worker) Administrative Dashboard.

## SYSTEM CONTEXT

This is a capstone project for a Bachelor of Science in Information Technology. The kiosk is deployed in a rural barangay in the Philippines. The web platform complements a physical kiosk that measures:
- Weight (kg)
- Height (cm)
- BMI (calculated)
- Temperature (°C)
- Heart Rate (bpm)
- SpO2 (%)
- Blood Pressure (systolic/diastolic mmHg)

The kiosk software is built with Python, CustomTkinter, Flask, and SQLite. The cloud backend uses Flask RESTful API + MySQL. The website must integrate with this backend via REST API calls.

## COMPLIANCE REQUIREMENTS

- Philippine Data Privacy Act of 2012 (RA 10173)
- Explicit informed consent before BHWs can view identifiable data
- Complete audit trail of all data access
- Role-Based Access Control (RBAC): Citizen, BHW, Admin
- HTTPS/TLS for all data transmission
- Passwords hashed with bcrypt (handled by backend)

---

## PART 1: CITIZEN PORTAL

### 1.1 Login Page
- Clean, simple login form: Username, Password
- "Login" button
- Link: "New user? Register at the kiosk"
- Mobile responsive
- Show error messages for invalid credentials
- Remember me checkbox (optional)

### 1.2 Citizen Dashboard (After Login)
Display:
- Welcome message with user's full name
- Profile summary card: Name, Age, Gender, Member since
- Recent measurements card (last 5 readings) with color-coded classifications
- Health status summary: "Your readings are within normal range" OR "You have X readings that need attention"
- Quick links: "View Full History", "Manage Consent", "Update Profile"

### 1.3 Health History Page
- Table of ALL past measurements with columns:
  Date/Time, Weight, Height, BMI, Temperature, Pulse, SpO2, BP (Systolic/Diastolic), Status
- Color-coded status badges: Green (Normal), Yellow (Caution), Red (Alert)
- Filter by date range (date pickers)
- Sort by any column
- Pagination (10-20 rows per page)
- Export to CSV button
- **Trend charts** using Chart.js:
  - Weight over time (line chart)
  - BMI over time (line chart)
  - Blood Pressure over time (dual-line chart: systolic and diastolic)
  - Temperature over time (line chart)
- Each chart should have a date range selector

### 1.4 Consent Management Page
This is critical for RA 10173 compliance.
- Display current consent status: "✅ Allowed" or "❌ Not Allowed"
- Large toggle switch or radio buttons: "Allow Barangay Health Workers to view my identifiable health records"
- Explanation text: "When you allow access, authorized BHWs can view your individual health records to monitor your health and provide follow-up care. You can change this setting at any time."
- On change, show a confirmation dialog: "Are you sure? This will be recorded in your consent history."
- Display **Consent History** table below:
  Date/Time, Action (Granted/Revoked), IP Address
- Note: "All consent changes are recorded for your protection."

### 1.5 Profile Management Page
- View and edit: Full Name, Birthdate, Gender
- Username (read-only)
- Change Password section (Current Password, New Password, Confirm New Password)
- Save button with success/error feedback

### 1.6 Citizen Portal Design
- Color scheme: Clean, warm, barangay-friendly (use green/blue health-themed colors)
- Large fonts (minimum 16px body, 24px headings)
- High contrast for accessibility
- Mobile-first responsive design (must work on phones, tablets, desktops)
- Simple navigation (top navbar with links: Dashboard, History, Consent, Profile, Logout)
- No technical jargon—use plain English suitable for rural residents
- Optional: Tagalog labels alongside English

---

## PART 2: BHW ADMINISTRATIVE DASHBOARD

### 2.1 BHW Login Page
- Separate login page (different URL: /bhw/login or separate HTML file)
- Username, Password
- Role validation: Only users with role 'bhw' or 'admin' can access
- Show error: "Access denied. This area is for Barangay Health Workers only."

### 2.2 BHW Dashboard Home (After Login)
Display **aggregated, anonymized community analytics**:
- Summary cards:
  - Total Measurements (all time)
  - Unique Registered Users
  - Active Consent Grants (how many users allow BHW access)
  - Guest Measurements (anonymous)
  - Health Alerts (readings flagged as abnormal in last 30 days)
- **Community BMI Distribution** (pie or bar chart): Underweight / Normal / Overweight / Obese
- **Community Blood Pressure Distribution** (pie or bar chart): Normal / Elevated / Stage 1 / Stage 2 / Crisis
- **Temperature Alerts Trend** (line chart over last 30 days): Count of fever readings per day
- **SpO2 Distribution** (bar chart): Normal / Low / Critical
- **Top Health Concerns** (list): e.g., "15 users with Stage 2 Hypertension", "8 users with High Fever"
- Filter by date range: Last 7 days / 30 days / 90 days / Custom
- **Important:** All data here is aggregated. No individual names shown on this page.

### 2.3 Citizen Search Page (Consent-Gated)
- Search bar: "Search by name or username"
- Results table with columns:
  - Name, Age, Gender, Last Measurement Date, Consent Status, Action
- **CRITICAL LOGIC:**
  - If consent_granted = TRUE: Show "View Records" button (green)
  - If consent_granted = FALSE: Show "🔒 Consent Required" badge (gray) — button disabled
- Clicking "View Records" for a consented citizen:
  - **First, log the access** to the audit trail (backend call)
  - Then navigate to Individual Citizen View
- Clicking a non-consented citizen shows: "This citizen has not authorized access to their health records. They must grant consent via the kiosk or Citizen Portal."

### 2.4 Individual Citizen View (Consent-Gated)
- **Header:** "Viewing: [Citizen Name]" with a yellow banner: "⚠️ This access is logged in the audit trail."
- Profile card: Name, Age, Gender, Consent Status (with timestamp of last consent)
- **Full health history table** (same format as Citizen Portal)
- **Trend charts** (same as Citizen Portal)
- **Health classification summary**: Current status for each vital sign
- **Notes section** (optional): Allow BHW to add private notes (stored in a separate table, visible only to BHWs)
- **"Refer to RHU" button** (optional): Logs a referral action

### 2.5 Audit Trail Page
- Table of ALL data access logs:
  - Timestamp, BHW Name, Citizen Accessed, Action Type (View/Search/Export), IP Address
- Filter by date range and BHW name
- **Append-only** — no delete or edit options
- Export to CSV (for compliance reporting)
- This page demonstrates RA 10173 compliance to your panel

### 2.6 Reports Page
- Generate downloadable reports:
  - Community Health Summary (PDF/CSV): Aggregated stats for a date range
  - Consent Compliance Report: Number of citizens with/without consent
  - Access Audit Report: All BHW access logs for a date range
  - Health Alerts Report: List of abnormal readings (aggregated, no names unless consent)
- All reports should be downloadable as CSV or PDF

### 2.7 BHW Dashboard Design
- Professional, clinical look (white/blue/gray palette)
- Desktop-first but responsive (BHWs may use tablets during home visits)
- Clear data visualization (Chart.js)
- Navigation: Top navbar with links: Dashboard, Citizen Search, Audit Trail, Reports, Logout
- Show logged-in BHW's name in the top right corner
- **Guest data handling:** Guest readings appear in aggregate charts only, labeled "Guest (Anonymous)" — never in individual search

---

## PART 3: TECHNICAL REQUIREMENTS

### 3.1 Tech Stack
- **Frontend:** HTML5, CSS3 (Tailwind CSS or Bootstrap), Vanilla JavaScript (or Alpine.js for simplicity)
- **Charts:** Chart.js
- **Backend API:** Flask RESTful API (already exists) — the website consumes it via Fetch API
- **Authentication:** JWT tokens stored in HTTP-only cookies or localStorage
- **No frontend framework required** — keep it simple and maintainable

### 3.2 API Endpoints to Consume

Assume these Flask endpoints exist:

**Authentication:**
- POST /api/login → { token, user }
- POST /api/logout
- GET /api/me → current user profile

**Citizen:**
- GET /api/citizen/health-logs → list of own health logs
- PUT /api/citizen/consent → { consent_granted: true/false }
- GET /api/citizen/consent-history → list of consent changes
- PUT /api/citizen/profile → update profile

**BHW:**
- GET /api/bhw/dashboard → aggregated stats
- GET /api/bhw/citizens?search=query → search citizens
- GET /api/bhw/citizen/:id/health-logs → individual records (requires consent)
- GET /api/bhw/audit-trail → access logs
- GET /api/bhw/reports?type=summary&from=&to= → generate report

**Guests:**
- GET /api/bhw/guest-stats → aggregated guest data only

### 3.3 File Structure

Generate a clean file structure:
web/
├── index.html (redirects to login)
├── citizen/
│ ├── login.html
│ ├── dashboard.html
│ ├── history.html
│ ├── consent.html
│ └── profile.html
├── bhw/
│ ├── login.html
│ ├── dashboard.html
│ ├── search.html
│ ├── citizen-view.html
│ ├── audit-trail.html
│ └── reports.html
├── css/
│ ├── style.css
│ └── bhw-style.css
├── js/
│ ├── auth.js
│ ├── citizen.js
│ ├── bhw.js
│ └── charts.js
└── assets/
└── logo.png

text

### 3.4 Security Requirements
- All API calls include JWT in Authorization header
- On 401 (Unauthorized), redirect to login
- Role check on the client side (hide BHW links for citizens), but **enforce on the server side**
- Sanitize all user inputs before display (prevent XSS)
- Use HTTPS only
- Clear session on logout
- Show "Session expired" message when token expires

### 3.5 Responsive Design
- Citizen Portal: Mobile-first (most citizens will use phones)
- BHW Dashboard: Desktop-first (BHWs use desktops/tablets at the health center)
- Test breakpoints: 320px (mobile), 768px (tablet), 1024px (desktop)

---

## PART 4: UX AND CONTENT GUIDELINES

### 4.1 Tone
- Citizen Portal: Friendly, simple, reassuring. Example: "Your readings look good!" instead of "All values within normal parameters."
- BHW Dashboard: Professional, clinical, efficient. Example: "15 alerts require follow-up" instead of "15 abnormal readings detected."

### 4.2 Empty States
- No health history yet: "You haven't taken any measurements yet. Visit the kiosk to get started!"
- No search results: "No citizens found. Try a different name."
- No audit trail entries: "No access logs recorded yet."

### 4.3 Loading States
- Show spinner or skeleton screens while data loads
- Disable buttons during API calls

### 4.4 Error States
- Network error: "Could not connect. Please check your internet and try again."
- 403 Forbidden: "You don't have permission to access this page."
- 404 Not Found: "Page not found. Return to dashboard."

### 4.5 Accessibility
- All images have alt text
- Form inputs have labels
- Color is not the only indicator (use icons + text: "✅ Normal" not just green)
- Keyboard navigation works
- Minimum contrast ratio 4.5:1

---

## PART 5: SAMPLE DATA FOR DEMONSTRATION

Include a `demo-data.js` file with sample data so the website can be demonstrated without the live backend. The sample data should include:
- 5 sample citizens (with health logs and consent status)
- 10 sample BHW audit trail entries
- Aggregated stats for the dashboard charts

---

## DELIVERABLES

Please generate:
1. **All HTML files** with complete markup
2. **All CSS files** with responsive styling
3. **All JavaScript files** with API integration and cha  rt rendering
4. **demo-data.js** with sample data
5. **A README.md** explaining how to run the website (e.g., `python -m http.server` or serve via Flask)
6. **Brief comments** in the code explaining key logic (especially consent checks and audit logging)

## CONSTRAINTS

- Do NOT use React, Vue, or Angular — keep it vanilla HTML/CSS/JS for simplicity
- Use Chart.js from CDN
- Use Tailwind CSS from CDN (or plain CSS if you prefer)
- All forms must have client-side validation
- All pages must gracefully handle missing/invalid data
- The consent gate must be visually obvious — a BHW should never accidentally view a non-consented citizen's data

## TONE FOR THE AI

Generate complete, working code — not pseudocode or snippets. Every HTML file should be runnable in a browser. Every JS function should be complete. Include error handling for all API calls.

Please generate the complete implementation.