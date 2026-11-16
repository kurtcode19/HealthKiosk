"""Kiosk UI language: English source text -> Tagalog / Bisaya.

Keys are the exact English strings the UI draws, so a widget can wrap its
literal in t() on the spot. A missing entry (or English mode) returns the key
unchanged, so a forgotten string still shows something readable.

wordings are community-health Filipino; have a BHW read them before rollout.
"""
from config import Config

LANGUAGES = ("English", "Tagalog", "Bisaya")

# English: (Tagalog, Bisaya)
_T = {
    # ------------------------------------------------------------ chrome
    "Health Screening": ("Pagsusuri ng Kalusugan", "Pagsusi sa Panglawas"),
    "Quick health checks for your community":
        ("Mabilis na pagsusuri para sa inyong komunidad",
         "Dali nga pagsusi alang sa inyong komunidad"),
    "Start Health Check": ("Simulan ang Pagsusuri", "Sugdi ang Pagsusi"),
    "No account needed - results stay anonymous":
        ("Hindi kailangan ng account - anonymous ang resulta",
         "Dili kinahanglan og account - anonymous ang resulta"),
    "Log In": ("Mag-log In", "Sulod"),
    "Create Account": ("Gumawa ng Account", "Paghimo og Account"),
    "Logout": ("Mag-log Out", "Gawas"),
    "Exit": ("Lumabas", "Gawas"),
    "Back": ("Bumalik", "Balik"),
    "← Back": ("← Bumalik", "← Balik"),
    "Continue": ("Magpatuloy", "Padayon"),
    "Cancel": ("Kanselahin", "Kanselaha"),
    "Done": ("Tapos", "Human"),
    "OK": ("OK", "OK"),
    "Discard": ("Itapon", "Ilabay"),
    "Leave": ("Umalis", "Biya"),
    "Unlock": ("I-unlock", "Ablihi"),
    "Re-check": ("Muling suriin", "Balik susiha"),

    # ------------------------------------------------------------ login
    "Welcome back": ("Maligayang pagbabalik", "Maayong pagbalik"),
    "Log in to keep your history":
        ("Mag-log in para mapanatili ang kasaysayan",
         "Sulod aron matipigan ang kasaysayan"),
    "Username": ("Username", "Username"),
    "Password": ("Password", "Password"),
    "Enter username": ("Ilagay ang username", "Isulat ang username"),
    "Enter password": ("Ilagay ang password", "Isulat ang password"),
    "Invalid username or password":
        ("Mali ang username o password", "Sayop ang username o password"),

    # ------------------------------------------------------- registration
    "Create your account": ("Gumawa ng account", "Paghimo og account"),
    "Choose your username": ("Pumili ng username", "Pilia ang username"),
    "Step 1 of 3": ("Hakbang 1 ng 3", "Lakang 1 sa 3"),
    "Step 2 of 3": ("Hakbang 2 ng 3", "Lakang 2 sa 3"),
    "Step 3 of 3": ("Hakbang 3 ng 3", "Lakang 3 sa 3"),
    "Username is required": ("Kailangan ang username", "Kinahanglan ang username"),
    "Username must be at least 3 characters":
        ("Dapat may 3 character ang username",
         "Kinahanglan 3 ka character ang username"),
    "That username is already taken":
        ("Ginagamit na ang username na iyan", "Gigamit na ang username"),
    "Secure your account": ("I-secure ang account", "Siguroha ang account"),
    "Create a strong password":
        ("Gumawa ng matibay na password", "Paghimo og lig-on nga password"),
    "Confirm password": ("Kumpirmahin ang password", "Kumpirmaha ang password"),
    "Confirm Password": ("Kumpirmahin ang Password", "Kumpirmaha ang Password"),
    "Password is required": ("Kailangan ang password", "Kinahanglan ang password"),
    "Password must be at least 8 characters":
        ("Dapat may 8 character ang password",
         "Kinahanglan 8 ka character ang password"),
    "Passwords do not match": ("Hindi tugma ang password", "Dili parehas ang password"),
    "Tell us about you": ("Sabihin ang tungkol sa iyo", "Isulti ang bahin nimo"),
    "Complete your profile": ("Kumpletuhin ang profile", "Kompletoha ang profile"),
    "Full Name": ("Buong Pangalan", "Tibuok Ngalan"),
    "Enter full name": ("Ilagay ang buong pangalan", "Isulat ang tibuok ngalan"),
    "Date of Birth": ("Petsa ng Kapanganakan", "Petsa sa Pagkatawo"),
    "Gender": ("Kasarian", "Kasarian"),
    "Full name is required": ("Kailangan ang buong pangalan", "Kinahanglan ang tibuok ngalan"),
    "Enter a valid date of birth (DD MM YYYY)":
        ("Maglagay ng tamang petsa ng kapanganakan (DD MM YYYY)",
         "Isulat ang husto nga petsa sa pagkatawo (DD MM YYYY)"),
    "Username is already taken":
        ("Ginagamit na ang username", "Gigamit na ang username"),
    "Account created! Please log in.":
        ("Nagawa ang account! Mag-log in na.", "Nahimo ang account! Sulod na."),
    "Success": ("Tagumpay", "Malampuson"),

    # ----------------------------------------------------------- assessment
    "How would you like to check?":
        ("Paano mo gustong magsuri?", "Unsaon nimo pagsusi?"),
    "Both options take the same readings - only the pace is different.":
        ("Pareho ang resulta ng dalawang opsyon - iba lang ang bilis.",
         "Parehas ang sukod sa duha ka opsyon - lahi lang ang dagan."),
    "This kiosk cannot take a reading right now.":
        ("Hindi makapagsukat ang kiosk ngayon.", "Dili makasukod ang kiosk karon."),
    "This kiosk cannot take a reading right now - ask a health worker.":
        ("Hindi makapagsukat ang kiosk ngayon - magtanong sa health worker.",
         "Dili makasukod ang kiosk karon - pangutana sa health worker."),
    "Automatic Check": ("Awtomatikong Pagsusuri", "Awtomatikong Pagsusi"),
    "All readings, one after another.\nJust follow each card.":
        ("Lahat ng pagsukat, isa-isa.\nSundan lang ang bawat card.",
         "Tanang sukod, usa-usa.\nSunod lang sa matag card."),
    "Choose Readings": ("Pumili ng Pagsukat", "Pilia ang Sukod"),
    "Only the checks you want.\nTap a card to start it.":
        ("Ang mga check na kailangan mo lang.\nPindutin ang card para simulan.",
         "Ang mga sukod nga gusto lang nimo.\nPindota ang card aron sugdan."),

    # -------------------------------------------------------- reading menu
    "Tap a card to take that reading. Take one or all of them.":
        ("Pindutin ang card para sa pagsukat. Maaari kang pumili ng isa o lahat.",
         "Pindota ang card aron masukod. Pwede usa o tanan."),
    "Tap a card to take that reading. Grey cards are not available on this kiosk.":
        ("Pindutin ang card para sa pagsukat. Hindi available ang kulay-abo na card sa kiosk na ito.",
         "Pindota ang card aron masukod. Dili available ang abohon nga card dinhi sa kiosk."),
    "Tap to measure": ("Pindutin para sukatin", "Pindota aron sukdon"),
    "Not available": ("Hindi available", "Dili available"),
    "Heart rate and oxygen": ("Pintig at oksiheno", "Pitik ug oksiheno"),
    "Temperature": ("Temperatura", "Temperatura"),
    "Weight": ("Timbang", "Timbang"),
    "Height": ("Taas", "Gitas-on"),
    "Blood pressure": ("Presyon ng dugo", "Presyon sa dugo"),
    "Blood Pressure": ("Presyon ng Dugo", "Presyon sa Dugo"),
    "Heart Rate": ("Pintig", "Pitik"),
    "BMI": ("BMI", "BMI"),
    "Temp": ("Temp", "Temp"),
    "SpO₂": ("SpO₂", "SpO₂"),
    "See Results": ("Tingnan ang Resulta", "Tan-awa ang Resulta"),

    # ------------------------------------------------------------ cards
    "Health Check": ("Pagsusuri ng Kalusugan", "Pagsusi sa Panglawas"),
    "Hands-free - follow each card, no tapping":
        ("Hands-free - sundan ang bawat card, walang pipindutin",
         "Hands-free - sunda ang matag card, walay pinduton"),
    "Take this reading when you are ready":
        ("Sukatin kapag handa ka na", "Sukda kung andam ka na"),
    "Retrying the missing readings":
        ("Sinusubukang muli ang kulang na pagsukat",
         "Gisulayan pag-usab ang kulang nga sukod"),
    "Look straight at the camera and stay still":
        ("Tumingin nang diretso sa camera at huwag gumalaw",
         "Tan-aw deretso sa camera ug ayaw paglihok"),
    "Face the sensor, forehead about 5 cm away, and stay still":
        ("Harapin ang sensor, mga 5 cm ang noo, at huwag gumalaw",
         "Atubanga ang sensor, mga 5 cm ang agtang, ug ayaw paglihok"),
    "Forehead at the infrared sensor, 5 cm away, hair and glasses clear":
        ("Noo sa infrared sensor, 5 cm ang layo, alisin ang buhok at salamin",
         "Agtang sa infrared sensor, 5 cm ang gilay-on, kuhaa ang buhok ug salamin"),
    "Pulse/SpO2": ("Pulse/SpO2", "Pulse/SpO2"),
    "Test": ("Subukan", "Sulayi"),
    "Reading...": ("Nagbabasa...", "Nagbasa..."),
    "No finger": ("Walang daliri", "Walay tudlo"),
    "Weak signal": ("Mahinang signal", "Huyang nga signal"),
    "Place your finger fully into the hole":
        ("Ilagay nang buo ang daliri sa butas",
         "Ibutang sa tibuok ang tudlo sa lungag"),
    "Place your finger fully into the clip":
        ("Ilagay nang buo ang daliri sa clip",
         "Ibutang sa tibuok ang tudlo sa clip"),
    "Reading is not stable - keep still":
        ("Hindi stable ang reading - huwag gumalaw",
         "Dili stable ang sukod - ayaw paglihok"),
    "Cancelled": ("Kinansela", "Gikansela"),
    "hold still": ("huwag gumalaw", "ayaw paglihok"),
    "Motion - hold still": ("Gumagalaw - huwag gumalaw", "Naglihok - ayaw paglihok"),
    "Saturated - lower LED current":
        ("Sobra ang liwanag - babaan ang LED current",
         "Sobra ang kahayag - paubsa ang LED current"),
    "SpO2 is not reference-calibrated; this only checks the signal.":
        ("Hindi reference-calibrated ang SpO2; sinusuri lang nito ang signal.",
         "Dili reference-calibrated ang SpO2; gisusi lang niini ang signal."),
    "Temp (IR)": ("Temp (IR)", "Temp (IR)"),
    "Put your finger fully into the hole, palm down, and stay still":
        ("Ilagay ang daliri nang buo sa butas, nakababa ang palad, at huwag gumalaw",
         "Ibutang ang tudlo sa tibuok lungag, nakapaubos ang palad, ug ayaw paglihok"),
    "Put your finger fully into the clip, palm down, and stay still":
        ("Ilagay ang daliri nang buo sa clip, nakababa ang palad, at huwag gumalaw",
         "Ibutang ang tudlo sa tibuok clip, nakapaubos ang palad, ug ayaw paglihok"),
    "Step on the scale with both feet and stand still":
        ("Tumapak sa timbangan gamit ang dalawang paa at huwag gumalaw",
         "Tindog sa timbangan sa duha ka tiil ug ayaw paglihok"),
    "Stand straight under the sensor, look ahead, feet together":
        ("Tumayo nang tuwid sa ilalim ng sensor, tumingin sa harap, magkadikit ang paa",
         "Tindog tul-id sa ilawom sa sensor, tan-aw sa atubangan, piduha ang tiil"),
    "Cuff on your arm, monitor screen facing the camera. Tap Start BP and hold still":
        ("Cuff sa braso, screen ng monitor nakaharap sa camera. Pindutin ang Start BP at huwag gumalaw",
         "Cuff sa bukton, screen sa monitor nag-atubang sa camera. Pindota ang Start BP ug ayaw paglihok"),
    "Push your fingertip fully into the hole and keep still":
        ("Isuot nang buo ang daliri sa butas at huwag gumalaw",
         "Isulod sa tibuok ang tudlo sa lungag ug ayaw paglihok"),
    "Push your fingertip fully into the clip and keep still":
        ("Isuot nang buo ang daliri sa clip at huwag gumalaw",
         "Isulod sa tibuok ang tudlo sa clip ug ayaw paglihok"),
    "Look straight at the camera, take off hats and glasses":
        ("Tumingin nang diretso sa camera, magtanggal ng sumbrero at salamin",
         "Tan-aw deretso sa camera, kuhaa ang kalo ug salamin"),
    "Both feet on the scale, stand still and do not hold on":
        ("Dalawang paa sa timbangan, huwag gumalaw at huwag kumapit",
         "Duha ka tiil sa timbangan, ayaw paglihok ug ayaw pagkupot"),
    "Stand under the sensor, look straight ahead, do not tiptoe":
        ("Tumayo sa ilalim ng sensor, tumingin sa harap, huwag mag-tingkayad",
         "Tindog sa ilawom sa sensor, tan-aw sa atubangan, ayaw pagtindog sa tudlo"),
    "Keep the monitor steady, screen facing the camera, until the reading appears":
        ("Panatilihing steady ang monitor, screen sa camera, hanggang lumabas ang resulta",
         "Padayon nga steady ang monitor, screen sa camera, hangtod mogawas ang sukod"),
    "Tap Start when you are in position":
        ("Pindutin ang Start kapag nasa tamang posisyon ka na",
         "Pindota ang Start kung naa na ka sa husto nga posisyon"),
    "Nothing was saved - tap Start to try again":
        ("Walang na-save - pindutin ang Start para subukan muli",
         "Walay na-save - pindota ang Start aron sulayan pag-usab"),
    "I'm ready": ("Handa na ako", "Andam na ko"),
    "Start BP": ("Simulan BP", "Sugdi BP"),
    "Start Measurement": ("Simulan ang Pagsukat", "Sugdi ang Pagsukod"),
    "Start Reading": ("Simulan ang Pagsukat", "Sugdi ang Pagsukod"),
    "Retry Missing Readings": ("Ulitin ang Kulang na Pagsukat", "Balika ang Kulang nga Sukod"),
    "Starting...": ("Nagsisimula...", "Gisugdan..."),
    "Reading...": ("Nagsusukat...", "Nagasukod..."),
    "Cancel measurement": ("Kanselahin ang pagsukat", "Kanselaha ang pagsukod"),
    "Finishing this reading...": ("Tinatapos ang pagsukat...", "Gitiwas ang pagsukod..."),
    "Next step...": ("Susunod...", "Sunod..."),
    "Hold still... {} s": ("Huwag gumalaw... {} s", "Ayaw paglihok... {} s"),
    "Starting in {}...": ("Magsisimula sa {}...", "Magsugod sa {}..."),
    "Cuff on in {} s...": ("Isuot ang cuff sa {} s...", "Isul-ob ang cuff sa {} s..."),
    "Start now": ("Simulan na", "Sugdi na"),

    # ------------------------------------------------------------ data gathering
    "Data Gathering": ("Pangangalap ng Datos", "Pangolekta og Datos"),
    "Enter PIN for Data Gathering": ("Ilagay ang PIN para sa Pangangalap ng Datos", "Isulat ang PIN alang sa Pangolekta og Datos"),
    "Data Gathering & Reference Comparison": ("Pangangalap ng Datos at Paghahambing", "Pangolekta og Datos ug Pagtandi"),
    "Subject ID:": ("Subject ID:", "Subject ID:"),
    "Reference Input": ("Reference Input", "Reference Input"),
    "Kiosk Reading": ("Kiosk Reading", "Kiosk Reading"),
    "Save Trial & Next Subject": ("I-save ang Trial at Susunod", "I-save ang Trial ug Sunod"),
    "Export CSV": ("I-export ang CSV", "I-export ang CSV"),

    # ------------------------------------------------------------ results
    "Your Results": ("Iyong Resulta", "Imong Resulta"),
    "Guest": ("Bisita", "Bisita"),
    "Age": ("Edad", "Edad"),
    "Prefer not to say": ("Ayaw sabihin", "Dili isulti"),
    "under 18": ("wala pang 18", "wala pa 18"),
    "18-30": ("18-30", "18-30"),
    "31-45": ("31-45", "31-45"),
    "46-60": ("46-60", "46-60"),
    "60+": ("60+", "60+"),
    "male": ("lalaki", "lalaki"),
    "female": ("babae", "babae"),
    "other": ("iba pa", "lain"),
    "optional, kept anonymous": ("opsyonal, anonymous", "opsyonal, anonymous"),
    "New Measurement": ("Bagong Pagsukat", "Bag-ong Pagsukod"),
    "Save Results": ("I-save ang Resulta", "I-save ang Resulta"),
    "Retry {} Missing": ("Ulitin ang {} Kulang", "Balika ang {} Kulang"),
    "No reading": ("Walang resulta", "Walay sukod"),
    "No reading available.": ("Walang available na resulta.", "Walay available nga sukod."),

    # ------------------------------------------------------------ consent
    "Barangay Health Worker (BHW) Access":
        ("Pahintulot sa Barangay Health Worker (BHW)",
         "Pagtugot sa Barangay Health Worker (BHW)"),
    "Access Granted": ("May Pahintulot", "Gitugotan"),
    "Access Not Granted": ("Walang Pahintulot", "Wala Gitugotan"),
    "Grant Access to BHW": ("Pahintulutan ang BHW", "Tugoti ang BHW"),
    "Revoke Access": ("Bawiin ang Pahintulot", "Bawia ang Pagtugot"),
    "BHW Access: Granted": ("BHW Access: May Pahintulot", "BHW Access: Gitugotan"),
    "BHW Access: Off": ("BHW Access: Naka-off", "BHW Access: Naka-off"),
    "Allow Barangay Health Workers to view these records on the portal for health monitoring and care.":
        ("Pahintulutan ang mga BHW na tingnan ang mga rekord na ito sa portal para sa pagsubaybay sa kalusugan.",
         "Tugoti ang mga BHW nga motan-aw niini nga mga rekord sa portal alang sa pag-atiman sa panglawas."),
    "Your records are private. Barangay health workers cannot view your records until you grant access.":
        ("Pribado ang iyong mga rekord. Hindi ito makikita ng BHW hanggang hindi mo pinapahintulutan.",
         "Pribado ang imong mga rekord. Dili kini makita sa BHW hangtod dili nimo itugot."),
    "Allow Barangay Health Workers to view my records for healthcare support":
        ("Pahintulutan ang mga BHW na tingnan ang aking rekord para sa serbisyong pangkalusugan",
         "Tugoti ang mga BHW nga motan-aw sa akong rekord alang sa serbisyong panglawas"),
    "Access granted! Barangay Health Workers can now view your records.":
        ("May pahintulot na! Makikita na ng mga BHW ang iyong mga rekord.",
         "Gitugotan na! Makita na sa mga BHW ang imong mga rekord."),
    "Access revoked. Barangay Health Workers can no longer view your records.":
        ("Binawi ang pahintulot. Hindi na makikita ng mga BHW ang iyong mga rekord.",
         "Gibawi ang pagtugot. Dili na makita sa mga BHW ang imong mga rekord."),

    # ----------------------------------------------------------- dialogs
    "Exit kiosk?": ("Lumabas sa kiosk?", "Gawas sa kiosk?"),
    "Close the kiosk app?": ("Isara ang kiosk app?", "Sirad-i ang kiosk app?"),
    "Nothing to save": ("Walang mai-save", "Walay ma-save"),
    "No readings were captured. Please measure again.":
        ("Walang naitalang resulta. Pagsukat muli.",
         "Walay narekord nga sukod. Sukda pag-usab."),
    "Start over?": ("Magsimula muli?", "Sugdan pag-usab?"),
    "These results will be discarded without saving.":
        ("Itatapon ang resultang ito nang hindi na-save.",
         "Ilabay kini nga resulta nga wala ma-save."),
    "Switch mode?": ("Palitan ang mode?", "Ilisan ang mode?"),
    "The readings you already took will be discarded.":
        ("Itatapon ang mga pagsukat na nagawa mo na.",
         "Ilabay ang mga sukod nga nahimo na nimo."),
    "Finish?": ("Tapusin?", "Humanon?"),
    "Leave without saving these results?":
        ("Umalis nang hindi nagse-save ng resulta?",
         "Biya nga wala ma-save ang resulta?"),
    "Save failed": ("Nabigo ang pag-save", "Napakyas ang pag-save"),
    "Could not save your results. Please ask the health worker.":
        ("Hindi ma-save ang resulta. Magtanong sa health worker.",
         "Dili ma-save ang resulta. Pangutana sa health worker."),
    "Saved": ("Na-save", "Na-save"),
    "Your health data has been saved!":
        ("Na-save ang iyong health data!", "Na-save ang imong health data!"),
    "Anonymous result saved for community statistics!":
        ("Na-save ang anonymous na resulta para sa estadistika ng komunidad!",
         "Na-save ang anonymous nga resulta alang sa estadistika sa komunidad!"),
    "Simulated result saved locally (not synced).":
        ("Na-save lokal ang simulated na resulta (hindi naka-sync).",
         "Na-save lokal ang simulated nga resulta (wala ma-sync)."),
    "Results unavailable": ("Walang resulta", "Walay resulta"),
    "A reading could not be displayed. Please measure again.":
        ("Hindi maipakita ang isang resulta. Pagsukat muli.",
         "Dili maipakita ang usa ka sukod. Sukda pag-usab."),

    # --------------------------------------------------------- calibration
    "Calibration": ("Calibration", "Calibration"),
    "Enter calibration PIN": ("Ilagay ang calibration PIN", "Isulat ang calibration PIN"),
    "SIMULATION - connect the sensors to calibrate":
        ("SIMULASYON - ikonekta ang mga sensor para mag-calibrate",
         "SIMULASYON - ikonektar ang mga sensor aron maka-calibrate"),
    "Put the reference on the sensor, type its value, tap Calibrate. The live value settles as you hold still.":
        ("Ilagay ang reference sa sensor, i-type ang value, pindutin ang Calibrate. Nagiging stable ang live value kapag hindi gumagalaw.",
         "Ibutang ang reference sa sensor, i-type ang value, pindota ang Calibrate. Mogawas ang tinuod nga value kung dili ka molihok."),
    "Zero scale": ("I-zero ang timbangan", "I-zero ang timbangan"),
    "Calibrate": ("I-calibrate", "I-calibrate"),
    "Check sensors": ("Suriin ang sensors", "Susiha ang sensors"),
    "Sensor status": ("Status ng sensor", "Status sa sensor"),
    "Test Signal Jitter & Jumps":
        ("Subukan ang Jitter at Pagtalon ng Signal",
         "Sulayi ang Jitter ug Paglukso sa Signal"),
    "Auditing sensor signal stability...":
        ("Sinusuri ang katatagan ng signal ng sensor...",
         "Gisusi ang kalig-on sa signal sa sensor..."),
    "Signal Stability & Jitter":
        ("Katatagan ng Signal at Jitter",
         "Kalig-on sa Signal ug Jitter"),
    "Re-check": ("Suriin muli", "Susiha pag-usab"),
    "Check camera": ("Suriin ang camera", "Susiha ang camera"),
    "Camera alignment": ("Alignment ng camera", "Alignment sa camera"),
    "All three rows should be boxed. The numbers are a preview, not a reading.":
        ("Dapat may kahon ang tatlong rows. Preview lang ang mga numero, hindi resulta.",
         "Kinahanglan naa sa kahon ang tulo ka rows. Preview lang ang mga numero, dili resulta."),
    "3 of 3 rows found - aligned":
        ("3 sa 3 rows ang nakita - aligned", "3 sa 3 rows ang nakit-an - aligned"),
    "{} of 3 rows found - move the monitor until all three rows fit":
        ("{} sa 3 rows ang nakita - ilipat ang monitor hanggang kasya ang tatlong rows",
         "{} sa 3 rows ang nakit-an - ibalhin ang monitor hangtod masulod ang tulo ka rows"),
    "No frame from camera {}":
        ("Walang frame mula sa camera {}", "Walay frame gikan sa camera {}"),
    "OCR unavailable - install tesseract on this kiosk":
        ("Walang OCR - i-install ang tesseract sa kiosk na ito",
         "Walay OCR - i-install ang tesseract sa kiosk nga kini"),
    "Adjust": ("Isaayos", "I-adjust"),
    "Read": ("Basahin", "Basaha"),
    "Video only - fastest for aiming":
        ("Video lang - pinakamabilis para sa pag-align",
         "Video lang - pinakapaspas para sa pag-align"),
    "Reading digits...": ("Binabasa ang digits...", "Gibasa ang digits..."),
    "Capture": ("Kunan ng larawan", "Kuhai og litrato"),
    "Extract BP": ("I-extract ang BP", "Kuhaa ang BP"),
    "Extracting with Gemini...":
        ("Kinukuha ang BP gamit ang Gemini...",
         "Gikuha ang BP gamit ang Gemini..."),
    "Is this your reading?": ("Ito ba ang resulta mo?", "Kini ba ang imong sukod?"),
    "Looks right": ("Tama ito", "Sakto kini"),
    "Retake": ("Ulitin", "Balanse pag-usab"),
    "Check the reading": ("Suriin ang resulta", "Susiha ang sukod"),
    "Read {} / {} - pulse {}": ("Nabasa {} / {} - pulse {}", "Nabasa {} / {} - pulse {}"),

    # ------------------------------------------------------ BP / OCR diagnostics
    "BP / OCR": ("BP / OCR", "BP / OCR"),
    "Camera view, confidence and repeatability":
        ("View ng camera, confidence at repeatability",
         "View sa camera, confidence ug repeatability"),
    "BP / OCR diagnostics": ("Diagnostics ng BP / OCR", "Diagnostics sa BP / OCR"),
    "Box all three rows first, then read the panel to see why a digit is rejected.":
        ("I-box muna ang tatlong rows, pagkatapos basahin ang panel para malaman "
         "kung bakit tinatanggihan ang isang digit.",
         "I-box una ang tulo ka rows, unya basaha ang panel aron mahibalo "
         "nganong gisalikway ang usa ka digit."),
    "Current frame": ("Kasalukuyang frame", "Karon nga frame"),
    "Video only - tap Read for OCR metrics.":
        ("Video lang - pindutin ang Read para sa OCR metrics.",
         "Video lang - pindota ang Read para sa OCR metrics."),
    "No frame yet.": ("Wala pang frame.", "Wala pa'y frame."),
    "Rows": ("Rows", "Rows"),
    "Verdict": ("Resulta", "Resulta"),
    "ok": ("ok", "ok"),
    "no row": ("walang row", "walay row"),
    "low confidence": ("mababang confidence", "ubos nga confidence"),
    "value rejected": ("tinanggihan ang value", "gisalikway ang value"),
    "ready": ("handa", "andam"),
    "Blurry - steady the camera and clean the lens":
        ("Malabo - patatagin ang camera at linisin ang lens",
         "Malabo - pabaroga ang camera ug limpyohi ang lens"),
    "Too dark - add light on the display":
        ("Masyadong madilim - dagdagan ng ilaw ang display",
         "Masyadong ngitngit - dugangi og suga ang display"),
    "Too bright - reduce glare on the display":
        ("Masyadong maliwanag - bawasan ang glare sa display",
         "Masyadong hayag - pakunhi ang glare sa display"),
    "Repeat x5": ("Ulitin x5", "Balika x5"),
    "Reading 5 frames...": ("Nagbabasa ng 5 frames...", "Nagbasa og 5 frames..."),
    "Repeat: {}/{} complete, {}/{} identical":
        ("Ulit: {}/{} kumpleto, {}/{} pareho",
         "Balik: {}/{} kompleto, {}/{} parehas"),
    "No frame captured.": ("Walang nakuhang frame.", "Walay nakuha nga frame."),
    "What this kiosk can read right now":
        ("Ano ang kayang sukatin ng kiosk ngayon",
         "Unsa ang masukod sa kiosk karon"),
    "Failed - check the sensor": ("Nabigo - suriin ang sensor", "Napakyas - susiha ang sensor"),
    "Not connected": ("Hindi konektado", "Wala makonektar"),
    "Simulated": ("Simulated", "Simulated"),
    "Scale not ready": ("Hindi handa ang timbangan", "Dili andam ang timbangan"),
    "Scale not calibrated - ask a health worker":
        ("Hindi naka-calibrate ang timbangan - magtanong sa health worker",
         "Wala ma-calibrate ang timbangan - pangutana sa health worker"),
    "Empty the scale, check the HX711 wiring and try again.":
        ("Alisin ang laman ng timbangan, suriin ang HX711 wiring at subukan muli.",
         "Kuhaa ang butang sa timbangan, susiha ang HX711 wiring ug sulayi pag-usab."),
    "Scale zeroed": ("Na-zero ang timbangan", "Na-zero ang timbangan"),
    "Keep the scale empty. Next, put the known mass on and tap Calibrate in the Weight row.":
        ("Iwanang walang laman ang timbangan. Sunod, ilagay ang kilalang timbang at pindutin ang Calibrate sa Weight row.",
         "Ibilin nga walay sulod ang timbangan. Sunod, ibutang ang nahibal-an nga timbang ug pindota ang Calibrate sa Weight row."),
    "Enter a number": ("Maglagay ng numero", "Isulat ang numero"),
    "Invalid": ("Mali", "Sayop"),
    "reads {} {}": ("nagbabasa ng {} {}", "nagabasa og {} {}"),
    "known {}": ("kilalang {}", "nahibal-an {}"),

    # ------------------------------------------------------------ dynamic
    "{} of {} readings": ("{} ng {} pagsukat", "{} sa {} ka sukod"),
    "{} of {} readings available":
        ("{} ng {} pagsukat ang available", "{} sa {} ka sukod ang available"),
    "{} readings available": ("{} pagsukat ang available", "{} ka sukod ang available"),
    "Not available: {}": ("Hindi available: {}", "Dili available: {}"),
    "Not available: {} - ask a health worker to check the kiosk.":
        ("Hindi available: {} - magtanong sa health worker para suriin ang kiosk.",
         "Dili available: {} - pangutana sa health worker aron susihon ang kiosk."),
    "{} readings, one at a time": ("{} pagsukat, isa-isa", "{} ka sukod, usa-usa"),
    "Step {} of {} - {}": ("Hakbang {} ng {} - {}", "Lakang {} sa {} - {}"),
    "{} of {} readings taken": ("{} ng {} pagsukat ang nagawa", "{} sa {} ka sukod ang nahimo"),
    "SIMULATION - readings are not real":
        ("SIMULASYON - hindi totoong resulta", "SIMULASYON - dili tinuod nga sukod"),

    # ------------------------------------------------------- classifier
    "Unknown": ("Hindi alam", "Wala mahibaloi"),
    "Normal": ("Normal", "Normal"),
    "Underweight": ("Kulang sa timbang", "Kulang sa timbang"),
    "Overweight": ("Sobra sa timbang", "Sobra sa timbang"),
    "Obese Class I": ("Obesidad Klase I", "Obesidad Klase I"),
    "Obese Class II": ("Obesidad Klase II", "Obesidad Klase II"),
    "Obese Class III": ("Obesidad Klase III", "Obesidad Klase III"),
    "Hypertensive Crisis": ("Krisis sa Altapresyon", "Krisis sa Alta Presyon"),
    "Stage 2 Hypertension": ("Stage 2 na Altapresyon", "Stage 2 nga Alta Presyon"),
    "Stage 1 Hypertension": ("Stage 1 na Altapresyon", "Stage 1 nga Alta Presyon"),
    "Elevated": ("Medyo Mataas", "Medyo Taas"),
    "Hypothermia": ("Mababang temperatura ng katawan", "Ubos ang temperatura sa lawas"),
    "Below Normal": ("Mababa sa Normal", "Ubos sa Normal"),
    "Fever (Low)": ("Lagnat (Bahagya)", "Hilab (Gamay)"),
    "Fever (Moderate)": ("Lagnat (Katamtaman)", "Hilab (Tunga-tunga)"),
    "Fever (High)": ("Lagnat (Mataas)", "Hilab (Taas)"),
    "Bradycardia": ("Mabagal na pintig", "Hinay ang pitik"),
    "Tachycardia": ("Mabilis na pintig", "Paspas ang pitik"),
    "Low (Mild)": ("Mababa (Bahagya)", "Ubos (Gamay)"),
    "Low (Moderate)": ("Mababa (Katamtaman)", "Ubos (Tunga-tunga)"),
    "Low (Severe)": ("Mababa (Malubha)", "Ubos (Grabe)"),
    "No readings": ("Walang resulta", "Walay sukod"),
    "Good": ("Maayos", "Maayo"),
    "Fair": ("Katamtaman", "Tunga-tunga"),
    "Needs Attention": ("Kailangan ng Pansin", "Kinahanglan og Pagtagad"),
    "Consider a balanced diet with more calories.":
        ("Kumain ng balanseng pagkain na may mas maraming calories.",
         "Kaon og balanseng pagkaon nga mas daghan og calories."),
    "Great job! Keep a balanced diet and stay active.":
        ("Magaling! Panatilihin ang balanseng pagkain at pagiging aktibo.",
         "Maayo! Padayon sa balanseng pagkaon ug paglihok."),
    "Try regular exercise and smaller portions.":
        ("Subukang mag-ehersisyo nang regular at bawasan ang dami ng pagkain.",
         "Sulayi ang regular nga ehersisyo ug gamit gamay nga bahin sa pagkaon."),
    "A healthy diet and daily activity are advised.":
        ("Inirerekomenda ang malusog na pagkain at araw-araw na paggalaw.",
         "Girekomendar ang himsog nga pagkaon ug adlaw-adlaw nga kalihokan."),
    "Please consult a health worker for guidance.":
        ("Kumonsulta sa health worker para sa gabay.",
         "Konsultaha ang health worker alang sa tambag."),
    "Please see a doctor as soon as possible.":
        ("Magpatingin agad sa doktor.", "Pagpakonsulta sa doktor sa labing dali."),
    "Seek medical attention immediately.":
        ("Humingi agad ng medikal na tulong.", "Pangayo og medikal nga tabang dayon."),
    "See a doctor and monitor daily.":
        ("Magpatingin sa doktor at sukatin araw-araw.",
         "Pagpakonsulta sa doktor ug sukda adlaw-adlaw."),
    "Reduce salt, exercise, and monitor.":
        ("Bawasan ang asin, mag-ehersisyo, at mag-monitor.",
         "Kunhoran ang asin, ehersisyo, ug monitor."),
    "Keep an eye on it; stay active and eat well.":
        ("Bantayan ito; manatiling aktibo at kumain nang tama.",
         "Bantayi kini; padayon sa paglihok ug kaon og tarong."),
    "Great job! Keep up healthy habits.":
        ("Magaling! Ituloy ang malusog na gawi.",
         "Maayo! Padayon sa himsog nga batasan."),
    "Keep warm and seek medical attention.":
        ("Panatilihing mainit ang katawan at humingi ng medikal na tulong.",
         "Padayon sa init sa lawas ug pangayo og medikal nga tabang."),
    "Keep warm and rest.": ("Panatilihing mainit at magpahinga.",
                            "Padayon sa init ug pahulay."),
    "Temperature is normal.": ("Normal ang temperatura.", "Normal ang temperatura."),
    "Rest and drink plenty of fluids.":
        ("Magpahinga at uminom ng maraming tubig.",
         "Pahulay ug inom og daghan nga tubig."),
    "Rest, hydrate, and take fever relief.":
        ("Magpahinga, uminom ng tubig, at gumamit ng gamot sa lagnat.",
         "Pahulay, inom og tubig, ug gamita ang tambal sa hilab."),
    "Seek medical attention promptly.":
        ("Humingi agad ng medikal na tulong.", "Pangayo og medikal nga tabang dayon."),
    "Slow heart rate; monitor and consult if dizzy.":
        ("Mabagal ang pintig; i-monitor at kumonsulta kung nahihilo.",
         "Hinay ang pitik; i-monitor ug konsultaha kung malipong."),
    "Heart rate is normal.": ("Normal ang pintig ng puso.",
                              "Normal ang pitik sa kasingkasing."),
    "Fast heart rate; rest and consult a health worker.":
        ("Mabilis ang pintig; magpahinga at kumonsulta sa health worker.",
         "Paspas ang pitik; pahulay ug konsultaha ang health worker."),
    "Oxygen level is normal.": ("Normal ang lebel ng oksiheno.",
                                "Normal ang lebel sa oksiheno."),
    "Breathe deeply and re-test shortly.":
        ("Huminga nang malalim at mag-test muli mamaya.",
         "Pagginhawa og lawom ug balik pagsukod."),
    "Consult a health worker soon.":
        ("Kumonsulta sa health worker sa lalong madaling panahon.",
         "Konsultaha ang health worker sa madali."),
    "Seek medical help immediately.":
        ("Humingi agad ng medikal na tulong.", "Pangayo og medikal nga tabang dayon."),
    "All readings look great. Keep it up!":
        ("Maganda ang lahat ng resulta. Ituloy mo lang!",
         "Maayo ang tanan nga sukod. Padayona!"),
    "No readings were captured. Please try again.":
        ("Walang naitalang resulta. Subukan muli.",
         "Walay narekord nga sukod. Sulayi pag-usab."),
    "Overall: {} ({} abnormal finding(s))":
        ("Kabuuan: {} ({} abnormal na resulta)",
         "Kinatibuk-an: {} ({} abnormal nga sukod)"),
    "Advice: {}": ("Payo: {}", "Tambag: {}"),
    "{}: {}": ("{}: {}", "{}: {}"),
    "{}: {} - {}": ("{}: {} - {}", "{}: {} - {}"),

    # -------------------------------------------------- calibration wizards
    "Pick a sensor. Each wizard takes a few reference points and saves the fit to this kiosk.":
        ("Pumili ng sensor. Ang bawat wizard ay kumukuha ng reference points "
         "at sine-save ang fit sa kiosk na ito.",
         "Pilia ang sensor. Ang matag wizard magkuha og reference points "
         "ug i-save ang fit niini nga kiosk."),
    "Multi-point weights: gain + zero":
        ("Maraming timbang: gain + zero", "Daghang timbang: gain + zero"),
    "Two tape distances + sound speed":
        ("Dalawang distansya ng tape + bilis ng tunog",
         "Duha ka distansya sa tape + tulin sa tingog"),
    "Two reference temperatures":
        ("Dalawang reference na temperatura", "Duha ka reference nga temperatura"),
    "1-point offset or 2-point fit":
        ("1-point offset o 2-point fit", "1-point offset o 2-point fit"),
    "1-Point": ("1-Point", "1-Point"),
    "2-Point": ("2-Point", "2-Point"),
    "1-Point (Offset)": ("1-Point (Offset)", "1-Point (Offset)"),
    "2-Point (Gain + Offset)": ("2-Point (Gain + Offset)", "2-Point (Gain + Offset)"),
    "Calibrate Temp": ("I-calibrate ang Temp", "I-calibrate ang Temp"),
    "Nothing to save — measure at least one metric first.":
        ("Walang mai-save — magsukat muna ng kahit isang metric.",
         "Walay ma-save — magsukod una og bisan usa ka metric."),
    "Single reference: trims offset (gain = 1.0)":
        ("Isang reference: inaayos ang offset (gain = 1.0)",
         "Usa ka reference: gi-adjust ang offset (gain = 1.0)"),
    "Two references ≥ 5 °C apart: fits gain + offset":
        ("Dalawang reference ≥ 5 °C ang agwat: kinakalkula ang gain + offset",
         "Duha ka reference ≥ 5 °C ang gintang: gina-kalkula ang gain + offset"),
    "Signal check + spot-check SpO2 curve":
        ("Signal check + spot-check na SpO2 curve",
         "Signal check + spot-check nga SpO2 curve"),
    "Last calibration: {}": ("Huling calibration: {}", "Katapusang calibration: {}"),
    "No calibration has been saved yet.":
        ("Wala pang na-save na calibration.", "Wala pa'y na-save nga calibration."),
    "Validation": ("Validation", "Validation"),
    "History": ("Kasaysayan", "Kasaysayan"),
    "Calibration history": ("Kasaysayan ng calibration",
                            "Kasaysayan sa calibration"),
    "Restore puts a previous fit back into .env. Use it after a bad recalibration.":
        ("Ibinabalik ng Restore ang dating fit sa .env. Gamitin pagkatapos ng "
         "maling recalibration.",
         "Ibalik sa Restore ang daang fit ngadto sa .env. Gamita human sa "
         "sayop nga recalibration."),
    "Restore": ("Ibalik", "Ibalik"),
    "Restore failed": ("Bigo ang pag-restore", "Napakyas ang pag-restore"),
    "This saved fit is incomplete or no longer valid.":
        ("Kulang o hindi na valid ang na-save na fit.",
         "Kulang o dili na valid ang na-save nga fit."),
    "Calibration restored": ("Na-restore ang calibration",
                             "Na-restore ang calibration"),
    "{} fit from {} is active.": ("Aktibo na ang {} fit mula {}.",
                                  "Aktibo na ang {} fit gikan {}."),

    # -------------------------------------------------- wizard instructions
    "Zero the empty scale, then capture at least two certified masses at least 5 kg apart (e.g. 20 kg and 60 kg). Keep each mass still.":
        ("I-zero ang walang laman na timbangan, pagkatapos kumuha ng dalawang "
         "certified na timbang na hindi bababa sa 5 kg ang layo (hal. 20 kg at "
         "60 kg). Panatilihing hindi gumagalaw ang bawat timbang.",
         "I-zero ang walay sulod nga timbangan, unya kuhaa ang duha ka certified "
         "nga timbang nga labing menos 5 kg ang kalayo (pananglitan 20 kg ug "
         "60 kg). Pabiling dili molihok ang matag timbang."),
    "Place a rigid flat target under the sensor at two tape-measured distances (e.g. 60 cm and 120 cm). Enter each true distance, then capture it. The fit corrects gain and offset.":
        ("Maglagay ng matigas at pantay na target sa ilalim ng sensor sa "
         "dalawang distansyang sinukat ng tape (hal. 60 cm at 120 cm). Ilagay "
         "ang totoong distansya, pagkatapos i-capture. Iniwasto ng fit ang "
         "gain at offset.",
         "Butangi og gahi ug patag nga target sa ilawom sa sensor sa duha ka "
         "distansya nga gisukod sa tape (pananglitan 60 cm ug 120 cm). Isulod "
         "ang tinuod nga distansya, unya i-capture. Ang fit magwasto sa gain "
         "ug offset."),
    "Aim at two stable references at least 5 °C apart, both within 20-45 °C. Enter the reference reading and capture the raw sensor value at each one.":
        ("I-aim sa dalawang stable na reference na hindi bababa sa 5 °C ang "
         "layo, parehong nasa 20-45 °C. Ilagay ang reference reading at "
         "i-capture ang raw sensor value sa bawat isa.",
         "I-aim sa duha ka stable nga reference nga labing menos 5 °C ang "
         "kalayo, parehong naa sa 20-45 °C. Isulod ang reference reading ug "
         "i-capture ang raw sensor value sa matag usa."),
    "Pair the kiosk ratio R with a reference oximeter at three or more saturation levels. Spot-check only, not A_arms validation.":
        ("Ipares ang ratio R ng kiosk sa reference oximeter sa tatlo o higit "
         "pang saturation level. Spot-check lang, hindi A_arms validation.",
         "Ipares ang ratio R sa kiosk sa reference oximeter sa tulo o daghan "
         "pa nga saturation level. Spot-check lang, dili A_arms validation."),

    # -------------------------------------------------- wizard controls
    "Known mass (kg)": ("Kilalang timbang (kg)", "Nahibaluan nga timbang (kg)"),
    "True distance from sensor (cm)":
        ("Totoong distansya mula sa sensor (cm)",
         "Tinuod nga distansya gikan sa sensor (cm)"),
    "Reference temperature (°C)":
        ("Reference na temperatura (°C)", "Reference nga temperatura (°C)"),
    "Reference SpO2 (%)": ("Reference na SpO2 (%)", "Reference nga SpO2 (%)"),
    "Fit & save": ("I-fit at i-save", "I-fit ug i-save"),
    "Capture point": ("Kunin ang point", "Kuhaa ang point"),
    "Capture distance": ("Kunin ang distansya", "Kuhaa ang distansya"),
    "Capture temperature": ("Kunin ang temperatura", "Kuhaa ang temperatura"),
    "Known height (cm)": ("Kilalang taas (cm)", "Nahibal-an nga gitas-on (cm)"),
    "Capture & save": ("Kunin at i-save", "Kuhaa ug i-save"),
    "Measuring... stand still":
        ("Nagsusukat... manatiling hindi gumagalaw",
         "Nagsukod... pabiling dili molihok"),
    "Calibration failed - stand still under the sensor and retry":
        ("Bigo ang calibration - tumayo nang hindi gumagalaw sa ilalim ng "
         "sensor at subukan muli",
         "Napakyas ang calibration - tindog nga dili molihok sa ilawom sa "
         "sensor ug sulayi pag-usab"),
    "Enter the known height first":
        ("Ilagay muna ang kilalang taas", "Isulod una ang nahibal-an nga gitas-on"),
    "Height must be 50-250 cm": ("Dapat 50-250 cm ang taas",
                                 "Kinahanglan 50-250 cm ang gitas-on"),
    "Height calibrated. Offset {} cm.":
        ("Na-calibrate ang taas. Offset {} cm.",
         "Na-calibrate ang gitas-on. Offset {} cm."),
    "Test signal": ("Subukan ang signal", "Sulayi ang signal"),
    "Reading 15 s... keep the finger still":
        ("Nagbabasa ng 15 s... panatilihing hindi gumagalaw ang daliri",
         "Nagbasa og 15 s... pabiling dili molihok ang tudlo"),
    "Fit SpO2 curve": ("I-fit ang SpO2 curve", "I-fit ang SpO2 curve"),
    "Capture paired point": ("Kunin ang paired point", "Kuhaa ang paired point"),
    "Spot-check calibration only - not A_arms validation.":
        ("Spot-check calibration lang - hindi A_arms validation.",
         "Spot-check calibration lang - dili A_arms validation."),
    "Stabilizing... keep the mass still":
        ("Nag-e-stabilize... panatilihing hindi gumagalaw ang timbang",
         "Nag-stabilize... pabiling dili molihok ang timbang"),
    "Pinging... keep the target still":
        ("Nagpi-ping... panatilihing hindi gumagalaw ang target",
         "Nag-ping... pabiling dili molihok ang target"),
    "Reading...": ("Nagbabasa...", "Nagbasa..."),
    "Point saved. Put the next mass on the scale.":
        ("Na-save ang point. Ilagay ang susunod na timbang sa timbangan.",
         "Na-save ang point. Ibutang ang sunod nga timbang sa timbangan."),
    "Point saved. Move the target to the second distance.":
        ("Na-save ang point. Ilipat ang target sa ikalawang distansya.",
         "Na-save ang point. Ibalhin ang target sa ikaduhang distansya."),
    "Point saved. Move to the second reference.":
        ("Na-save ang point. Lumipat sa ikalawang reference.",
         "Na-save ang point. Balhin sa ikaduhang reference."),
    "Point saved ({} of 3 minimum).":
        ("Na-save ang point ({} sa 3 minimum).",
         "Na-save ang point ({} sa 3 minimum)."),
    "Failed - keep the mass still and try again":
        ("Bigo - panatilihing hindi gumagalaw ang timbang at subukan muli",
         "Napakyas - pabiling dili molihok ang timbang ug sulayi pag-usab"),
    "No agreeing echo - clear the path and retry":
        ("Walang tugmang echo - linisin ang daan at subukan muli",
         "Walay tugma nga echo - limpyohi ang dalan ug sulayi pag-usab"),
    "Sensor did not settle - aim again and retry":
        ("Hindi nag-settle ang sensor - i-aim muli at subukan",
         "Wala ni-settle ang sensor - i-aim pag-usab ug sulayi"),
    "Signal failed - adjust the finger or LED current":
        ("Bigo ang signal - ayusin ang daliri o LED current",
         "Napakyas ang signal - ayuhon ang tudlo o LED current"),
    "Enter the known mass first": ("Ilagay muna ang kilalang timbang",
                                   "Isulod una ang nahibaluan nga timbang"),
    "Enter the tape distance first": ("Ilagay muna ang distansya ng tape",
                                      "Isulod una ang distansya sa tape"),
    "Enter the reference temperature first":
        ("Ilagay muna ang reference na temperatura",
         "Isulod una ang reference nga temperatura"),
    "Enter the reference SpO2 first":
        ("Ilagay muna ang reference na SpO2",
         "Isulod una ang reference nga SpO2"),
    "Mass must be 1-300 kg": ("Dapat 1-300 kg ang timbang",
                              "Kinahanglan 1-300 kg ang timbang"),
    "Distance must be 20-250 cm": ("Dapat 20-250 cm ang distansya",
                                   "Kinahanglan 20-250 cm ang distansya"),
    "Reference must be 20-45 °C": ("Dapat 20-45 °C ang reference",
                                   "Kinahanglan 20-45 °C ang reference"),
    "Reference SpO2 must be 70-100%": ("Dapat 70-100% ang reference SpO2",
                                       "Kinahanglan 70-100% ang reference SpO2"),
    "Fit rejected - use two masses at least 5 kg apart, both steady":
        ("Tinanggihan ang fit - gumamit ng dalawang timbang na 5 kg ang layo, "
         "parehong steady",
         "Gisalikway ang fit - gamita ang duha ka timbang nga 5 kg ang kalayo, "
         "parehong steady"),
    "Fit rejected - use two distances at least 5 cm apart, both steady":
        ("Tinanggihan ang fit - gumamit ng dalawang distansyang 5 cm ang layo, "
         "parehong steady",
         "Gisalikway ang fit - gamita ang duha ka distansya nga 5 cm ang kalayo, "
         "parehong steady"),
    "Fit rejected - use two references at least 5 °C apart":
        ("Tinanggihan ang fit - gumamit ng dalawang reference na 5 °C ang layo",
         "Gisalikway ang fit - gamita ang duha ka reference nga 5 °C ang kalayo"),
    "Fit rejected - use three points across different SpO2 levels":
        ("Tinanggihan ang fit - gumamit ng tatlong point sa iba't ibang SpO2 level",
         "Gisalikway ang fit - gamita ang tulo ka point sa lain-laing SpO2 level"),
    "Weight calibrated. Slope {} counts/kg.":
        ("Na-calibrate ang timbang. Slope {} counts/kg.",
         "Na-calibrate ang timbang. Slope {} counts/kg."),
    "Weight calibrated. Slope {} counts/kg{}.":
        ("Na-calibrate ang timbang. Slope {} counts/kg{}.",
         "Na-calibrate ang timbang. Slope {} counts/kg{}."),
    "Height distance calibrated. Residual {} cm.":
        ("Na-calibrate ang distansya ng taas. Residual {} cm.",
         "Na-calibrate ang distansya sa gitas-on. Residual {} cm."),
    "Temperature calibrated. Gain {}.":
        ("Na-calibrate ang temperatura. Gain {}.",
         "Na-calibrate ang temperatura. Gain {}."),
    "Temperature calibrated. Gain {}{}.":
        ("Na-calibrate ang temperatura. Gain {}{}.",
         "Na-calibrate ang temperatura. Gain {}{}."),
    "Temperature calibrated (1-point). Offset {:+.2f} °C.":
        ("Na-calibrate ang temperatura (1-point). Offset {:+.2f} °C.",
         "Na-calibrate ang temperatura (1-point). Offset {:+.2f} °C."),
    "Point saved. Tap 'Fit & save' to apply, or switch to 2-Point.":
        ("Na-save ang point. Pindutin ang 'Fit & save' para i-apply, o lumipat sa 2-Point.",
         "Na-save ang point. Pindota ang 'Fit & save' aron i-apply, o balhin sa 2-Point."),
    "Choose 1-Point to calibrate offset against a single reference thermometer, or 2-Point (≥ 5 °C apart) to fit gain and offset.":
        ("Pumili ng 1-Point para i-calibrate ang offset gamit ang isang reference thermometer, o 2-Point (≥ 5 °C ang layo) para sa gain at offset.",
         "Pilia ang 1-Point aron i-calibrate ang offset gamit ang usa ka reference thermometer, o 2-Point (≥ 5 °C ang kalayo) para sa gain ug offset."),
    "SpO2 curve saved. Residual {}%.":
        ("Na-save ang SpO2 curve. Residual {}%.",
         "Na-save ang SpO2 curve. Residual {}%."),
    "SpO2 curve saved. Residual {}%{}.":
        ("Na-save ang SpO2 curve. Residual {}%{}.",
         "Na-save ang SpO2 curve. Residual {}%{}."),
    "🟢 Platform stable! Locking measurement...":
        ("🟢 Steady na ang timbangan! Sine-save ang sukat...",
         "🟢 Stable na ang timbangan! Gi-save ang sukod..."),
    "🟡 Settling (±{:.0f} counts)... keep mass still":
        ("🟡 Nag-e-settle (±{:.0f} counts)... panatilihing steady",
         "🟡 Nag-settle (±{:.0f} counts)... pabiling steady"),
    "Empty platform detected. Place the mass on the scale first.":
        ("Walang laman ang timbangan. Ilagay muna ang timbang.",
         "Walay sulod ang timbangan. Ibutang una ang timbang."),
    "Point saved ({} counts). Put the next mass on the scale.":
        ("Na-save ang point ({} counts). Ilagay ang susunod na timbang.",
         "Na-save ang point ({} counts). Ibutang ang sunod nga timbang."),
    "Notice: Platform is not zeroed. Click 'Zero scale' first.":
        ("Paunawa: Hindi naka-zero ang timbangan. I-click muna ang 'Zero scale'.",
         "Pahibalo: Wala na-zero ang timbangan. I-click una ang 'Zero scale'."),
    "🟢 Stable echo captured! Calculating offset...":
        ("🟢 Nakuha ang stable na echo! Kinakalkula ang offset...",
         "🟢 Nakuha ang stable nga echo! Gikalkula ang offset..."),
    "🟡 Measuring... echo spread ±{:.2f} cm (keep still)":
        ("🟡 Nagsusukat... echo spread ±{:.2f} cm (huwag gumalaw)",
         "🟡 Nagsukod... echo spread ±{:.2f} cm (ayaw paglihok)"),
    "🟢 Stable thermal reading locked!":
        ("🟢 Naka-lock na ang stable na temperatura!",
         "🟢 Naka-lock na ang stable nga temperatura!"),
    "🟡 Reading temp... spread ±{:.2f} °C":
        ("🟡 Nagbabasa ng temp... spread ±{:.2f} °C",
         "🟡 Nagbasa og temp... spread ±{:.2f} °C"),

    # ---------------------------------------------------------- validation
    "Take a reference reading, then let the kiosk read the same thing. Trials stay on this kiosk and export to CSV.":
        ("Kumuha ng reference reading, pagkatapos hayaang basahin ng kiosk ang "
         "parehong bagay. Nananatili sa kiosk ang trials at nage-export sa CSV.",
         "Kuhaa ang reference reading, unya tugoti ang kiosk nga mobasa sa "
         "parehas nga butang. Magpabilin sa kiosk ang trials ug mo-export sa CSV."),
    "Reference value": ("Reference na value", "Reference nga value"),
    "Add trial": ("Magdagdag ng trial", "Pagdugang og trial"),
    "No trials for {} yet.": ("Wala pang trial para sa {}.", "Wala pa'y trial alang sa {}."),
    "Trial saved.": ("Na-save ang trial.", "Na-save ang trial."),
    "No kiosk reading - check the sensor":
        ("Walang reading ang kiosk - suriin ang sensor",
         "Walay reading ang kiosk - susiha ang sensor"),
    "Taking the kiosk reading...": ("Kinukuha ang reading ng kiosk...",
                                    "Gikuha ang reading sa kiosk..."),
    "Enter the reference value first": ("Ilagay muna ang reference na value",
                                        "Isulod una ang reference nga value"),
    "No trials to export.": ("Walang trial na i-export.", "Walay trial nga i-export."),
    "Could not write the CSV: {}": ("Hindi maisulat ang CSV: {}",
                                    "Dili masulat ang CSV: {}"),
    "Exported {} trials to {}": ("Na-export ang {} trial sa {}",
                                 "Na-export ang {} trial sa {}"),
    "Export CSV": ("I-export ang CSV", "I-export ang CSV"),
    "Clear": ("Burahin", "Papasa"),
    "Trials cleared.": ("Nabura ang mga trial.", "Napasa ang mga trial."),
    "Clear trials?": ("Burahin ang trials?", "Papason ang trials?"),
    "Delete the stored {} trials?": ("Burahin ang naka-save na {} trial?",
                                     "Papason ang na-save nga {} trial?"),
    "Delete": ("Burahin", "Papasa"),
}

TRANSLATIONS = {
    lang: {en: pair[i] for en, pair in _T.items()}
    for i, lang in enumerate(LANGUAGES[1:])
}

_current = Config.LANGUAGE if Config.LANGUAGE in LANGUAGES else "English"


def current_language():
    return _current


def set_language(name):
    """Switch the UI language and remember it across reboots (.env)."""
    global _current
    if name not in LANGUAGES:
        return
    _current = name
    if Config.LANGUAGE != name:
        Config.set('LANGUAGE', name)


def t(text):
    """Translate a UI string; English or an unknown key comes back as-is."""
    return TRANSLATIONS.get(_current, {}).get(text, text)


def untranslate(text):
    """Reverse t() for a picked option, so the English value is what gets stored."""
    for en, shown in TRANSLATIONS.get(_current, {}).items():
        if shown == text:
            return en
    return text
