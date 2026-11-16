# Kiosk Direction Stickers — Image Generation Prompts

Prompts for the instruction stickers on the Smart Barangay Health Monitoring Kiosk.
The steps and wording match the kiosk's on-screen text (`i18n.py`) and the
[user manual](user_manual.md), so each sticker says the same thing as the screen.

---

## How to use these prompts

1. **Paste the Shared Style Block** at the start of every sticker prompt. This keeps the set looking the same.
2. **Text:** AI image models often misspell words, especially Tagalog and Bisaya. You have two options:
   - **Option A (recommended):** generate the art **without text** (add *"no text, leave blank banner areas for text"*), then add the exact wording from the **Sticker Text** tables in Canva, Figma or Inkscape.
   - **Option B:** use a model that renders text well (Imagen 4, GPT-Image, Ideogram) and keep each text line short.
3. **Print:** use matte or laminated vinyl. Use **anti-slip floor vinyl** for the scale decal. Leave a 3 mm bleed and a white die-cut border.

---

## Shared Style Block

```text
Flat vector sticker illustration for a public health kiosk in a Philippine barangay health center.
Clean, friendly, minimal infographic style, rounded shapes, thick consistent outlines,
simple Filipino figure with medium-brown skin and a neutral, inclusive look.
Color palette: teal #0E7490 (primary), dark teal #155E75, very light cyan #ECFDFF background,
white, with accents of green #16A34A (correct), amber #F59E0B (caution), red #DC2626 (don't).
High contrast and easy to read for seniors, large icons, numbered step circles,
check-mark (✓) for correct and red cross (✗) for wrong examples.
White die-cut sticker border, soft drop shadow, print-ready, 300 dpi, centered composition,
no photorealism, no gradients-heavy effects, no clutter, no brand logos.
```

---

## 1. Main "How to Use" Poster (front panel, portrait A4/A3)

```text
[Shared Style Block]
A vertical instruction poster titled "HOW TO USE THE HEALTH KIOSK".
Top: an illustrated kiosk with a touchscreen, a small finger hole in the front of the console, a small round forehead
temperature sensor, an overhead height sensor, a floor weighing platform, and a blood pressure cuff with monitor.
Below: 6 numbered steps in a vertical flow with arrows, each with a large icon:
1) finger tapping a big teal "Start Health Check" button on a touchscreen,
2) index finger pushed straight into a small round hole in the front of the kiosk, palm down,
3) forehead close to a small infrared sensor with a "5 cm" distance marker,
4) two bare feet centered on a weighing scale,
5) person standing straight under an overhead sensor, heels together, looking ahead,
6) blood pressure cuff on the upper arm, monitor screen facing a small camera.
Bottom strip: icons for green / amber / red results and a small "Ask the Health Worker" icon of a smiling health worker.
Leave clean banner areas for text.
```

| Element | English | Tagalog | Bisaya |
|---|---|---|---|
| Title | How to Use the Health Kiosk | Paano Gamitin ang Health Kiosk | Unsaon Paggamit ang Health Kiosk |
| 1 | Tap **Start Health Check** | Pindutin ang **Simulan ang Pagsusuri** | Pindota ang **Sugdi ang Pagsusi** |
| 2 | Finger in the hole, palm down | Daliri sa butas, nakababa ang palad | Tudlo sa lungag, nakapaubos ang palad |
| 3 | Forehead 5 cm from sensor | Noo 5 cm mula sa sensor | Agtang 5 cm gikan sa sensor |
| 4 | Both feet on the scale | Dalawang paa sa timbangan | Duha ka tiil sa timbangan |
| 5 | Stand straight, look ahead | Tumayo nang tuwid, tumingin sa harap | Tindog tul-id, tan-aw sa atubangan |
| 6 | Cuff on arm, tap **Start BP** | Cuff sa braso, pindutin ang **Simulan BP** | Cuff sa bukton, pindota ang **Sugdi BP** |
| Footer | Free • About 2 minutes • Ask a health worker for help | Libre • Mga 2 minuto • Magtanong sa health worker | Libre • Mga 2 minutos • Pangutana sa health worker |

---

## 2. Start Screen Sticker (beside touchscreen, ~10 × 6 cm)

```text
[Shared Style Block]
Horizontal sticker. Left: a hand tapping a touchscreen showing two buttons, a large teal one
and a smaller outlined one. Middle: a small "guest" silhouette icon with a lock symbol meaning anonymous.
Right: a globe/speech-bubble language icon with three small flag-free labels.
Two labeled panels: "Guest" and "Log In". Leave blank text areas.
```

| English | Tagalog | Bisaya |
|---|---|---|
| **Start Health Check** — no account needed, results stay anonymous | **Simulan ang Pagsusuri** — hindi kailangan ng account | **Sugdi ang Pagsusi** — dili kinahanglan og account |
| **Log In** to save your history | **Mag-log In** para ma-save ang kasaysayan | **Sulod** aron matipigan ang kasaysayan |
| Tap **Language**: English / Tagalog / Bisaya | Pindutin ang **Language** | Pindota ang **Language** |
| Auto-logout after 90 seconds | Awtomatikong log-out pagkalipas ng 90 segundo | Awtomatikong gawas human sa 90 segundos |

---

## 3. Pulse & Oxygen (beside the finger hole, ~8 × 8 cm)

The kiosk uses a **MAX30102 optical sensor inside a finger hole** in the console, not a clip-on oximeter.

```text
[Shared Style Block]
NO clip-on pulse oximeter anywhere in the image.
Square sticker titled "HEART RATE & OXYGEN" with a heart and droplet icon.
Main panel: side view of the front face of a teal kiosk box with a small round finger hole in its
vertical front wall; the tunnel runs straight back horizontally (shown in cutaway). A relaxed hand,
palm down and level, pushes the index finger horizontally all the way into the tunnel; the fingertip
pad rests on a small sensor window on the tunnel floor that glows soft red. Bold arrow pointing INTO
the hole, labeled "push in fully" (the only text in the main panel).
Small panels below: ✓ hand still, palm down, finger in the hole, "15 s" stopwatch;
✗ painted fingernail; ✗ finger only halfway in the hole with motion lines;
tip badge: two hands rubbing together to warm up.
```

| English | Tagalog | Bisaya |
|---|---|---|
| **Heart Rate & Oxygen** | **Pintig at Oksiheno** | **Pitik ug Oksiheno** |
| Push your fingertip fully into the hole | Ipasok nang buo ang daliri sa butas | Isulod sa tibuok ang tudlo sa lungag |
| Rest it gently on the sensor — don't press hard | Ipatong lang nang marahan, huwag diinan | Ipahimutang lang hinay, ayaw dinga |
| Palm down, hand flat | Nakababa ang palad | Nakapaubos ang palad |
| Stay still about 15 seconds | Huwag gumalaw mga 15 segundo | Ayaw paglihok mga 15 segundos |
| No nail polish • Warm cold hands first | Walang nail polish • Painitin ang malamig na kamay | Walay nail polish • Painita ang bugnaw nga kamot |

---

## 4. Temperature (beside IR sensor, ~8 × 8 cm)

```text
[Shared Style Block]
Square sticker with a thermometer icon. Side-profile illustration of a person's forehead facing a small
round infrared sensor, a dimension arrow labeled "5 cm" and two finger-widths shown as a size guide.
Small panels: ✓ hair pushed back, no glasses; ✗ cap and bangs covering forehead;
✗ forehead touching the sensor; tip: a sun icon with "rest 3 minutes" clock.
```

| English | Tagalog | Bisaya |
|---|---|---|
| **Temperature** | **Temperatura** | **Temperatura** |
| Forehead about 5 cm away (2 fingers) | Noo mga 5 cm ang layo (2 daliri) | Agtang mga 5 cm ang gilay-on (2 ka tudlo) |
| Remove hat, glasses; push hair back | Alisin ang sumbrero, salamin at buhok | Kuhaa ang kalo, salamin ug buhok |
| Don't touch the sensor • Hold still | Huwag hawakan ang sensor • Huwag gumalaw | Ayaw hikapa ang sensor • Ayaw paglihok |
| Came from the sun? Rest 3 minutes first | Galing sa araw? Magpahinga muna ng 3 minuto | Gikan sa init? Pahulay una 3 minutos |

---

## 5. Weight — Floor Decal (on the scale platform, ~30 × 30 cm, anti-slip)

```text
[Shared Style Block]
Top-down floor decal for a weighing platform. Two large teal footprint shapes placed side by side
in the center, shoulder-width apart, inside a rounded square target outline.
Small icons around the edge: ✓ standing still; ✗ hand holding onto the kiosk frame;
✗ heavy boots and backpack. Must stay readable when viewed from standing height.
```

| English | Tagalog | Bisaya |
|---|---|---|
| **Weight** | **Timbang** | **Timbang** |
| Both feet here • Stand still | Dalawang paa dito • Huwag gumalaw | Duha ka tiil dinhi • Ayaw paglihok |
| Don't hold on or lean | Huwag kumapit o sumandal | Ayaw pagkupot o pagsandig |
| Remove heavy shoes & bags | Alisin ang mabigat na sapatos at bag | Kuhaa ang bug-at nga sapatos ug bag |
| Max 200 kg | Max 200 kg | Max 200 kg |

---

## 6. Height (on back guide / kiosk pole at eye level, ~8 × 15 cm vertical)

```text
[Shared Style Block]
Tall vertical sticker. Side-view of a person standing straight on the platform directly under an
overhead sensor emitting a cone of sound waves. Heels together against a back guide, chin level
with a horizontal "look ahead" line, arms relaxed at sides.
Small panels: ✓ correct posture; ✗ tiptoe; ✗ chin tilted up; ✗ cap or tall hair bun.
```

| English | Tagalog | Bisaya |
|---|---|---|
| **Height** | **Taas** | **Gitas-on** |
| Stand under the sensor, heels together | Tumayo sa ilalim ng sensor, magkadikit ang sakong | Tindog sa ilawom sa sensor, piduha ang tikod |
| Look straight ahead | Tumingin sa harap | Tan-aw sa atubangan |
| Don't tiptoe • Remove hats & hair buns | Huwag mag-tingkayad • Alisin ang sumbrero | Ayaw pagtindog sa tudlo • Kuhaa ang kalo |

---

## 7. Blood Pressure (at BP station, ~10 × 14 cm)

```text
[Shared Style Block]
Vertical sticker with 4 numbered steps:
1) seated person resting, clock showing "3–5 min", crossed-out coffee cup and cigarette icons;
2) cuff wrapped on the bare left upper arm, about 2 cm above the elbow crease, tube running down
   the inner arm, two fingertips sliding under the cuff edge to show snug fit;
3) digital blood pressure monitor with its screen facing a small webcam, dotted sight line,
   no glare; a finger tapping a teal "Start BP" button on the touchscreen;
4) arm resting on a table at heart level, feet flat, a "shh" no-talking icon, relaxed hand (no fist).
Small ✗ panels: cuff over thick sleeve; monitor screen tilted away from camera.
```

| Step | English | Tagalog | Bisaya |
|---|---|---|---|
| Title | **Blood Pressure** | **Presyon ng Dugo** | **Presyon sa Dugo** |
| 1 | Rest 3–5 minutes first | Magpahinga muna ng 3–5 minuto | Pahulay una 3–5 minutos |
| 2 | Cuff on bare upper arm, 2 cm above elbow, snug (2 fingers) | Cuff sa hubad na braso, 2 cm sa itaas ng siko | Cuff sa hubo nga bukton, 2 cm ibabaw sa siko |
| 3 | Monitor screen facing the camera, tap **Start BP** | Screen ng monitor nakaharap sa camera, pindutin ang **Simulan BP** | Screen sa monitor nag-atubang sa camera, pindota ang **Sugdi BP** |
| 4 | Arm at heart level • Don't talk or move | Braso kapantay ng puso • Huwag magsalita o gumalaw | Bukton patas sa kasingkasing • Ayaw pagsulti o paglihok |
| 5 | Check the numbers, then tap **Confirm** | Suriin ang numero, pindutin ang **Confirm** | Susiha ang numero, pindota ang **Confirm** |

---

## 8. Reading Your Results (beside screen, ~10 × 6 cm)

```text
[Shared Style Block]
Horizontal sticker with three large rounded color chips in a row: green with a check-mark smiling icon,
amber with an exclamation icon, red with a health-worker icon. Below the red chip, a small icon of a
person resting with a clock "5 min" and a repeat arrow. Leave text areas under each chip.
```

| Color | English | Tagalog | Bisaya |
|---|---|---|---|
| 🟢 | Normal — keep it up | Normal — ipagpatuloy | Normal — padayona |
| 🟡 | Caution — re-check soon | Mag-ingat — suriin muli | Pag-amping — susiha pag-usab |
| 🔴 | Rest 5 min and re-test. Still red? See the health worker | Magpahinga 5 min at ulitin. Pula pa rin? Lumapit sa health worker | Pahulay 5 min ug balika. Pula gihapon? Adto sa health worker |

---

## 9. Hygiene (near hand sanitizer, ~8 × 8 cm)

```text
[Shared Style Block]
Square sticker: hands under a sanitizer dispenser with sparkle icons, arrows forming a loop
labeled "before" and "after". Small secondary icon of a health worker wiping the finger hole sensor in the kiosk console with an alcohol pad.
```

| English | Tagalog | Bisaya |
|---|---|---|
| Sanitize your hands before and after | Mag-sanitize ng kamay bago at pagkatapos | Pag-sanitize sa kamot sa wala pa ug human |
| Staff: wipe the finger hole after each person | Staff: punasan ang butas ng daliri pagkatapos ng bawat tao | Staff: pahiran ang lungag sa tudlo human sa matag tawo |

---

## 10. Safety Notice & Privacy (side panel, ~10 × 10 cm)

```text
[Shared Style Block]
Square notice sticker split into two halves. Top half (amber border): a stethoscope icon with an
"i" information symbol and a small emergency icon (heart with pulse line and alert).
Bottom half (teal border): a shield with a padlock and a person silhouette, symbolizing data privacy.
Serious but calm and reassuring tone, no scary imagery.
```

| English | Tagalog | Bisaya |
|---|---|---|
| **For screening only — not a medical diagnosis.** | **Para sa pagsusuri lamang — hindi ito diagnosis.** | **Para sa pagsusi lamang — dili kini diagnosis.** |
| Chest pain, hard breathing, numbness, or high fever? Tell a health worker now. | May sakit sa dibdib, hirap huminga, pamamanhid o mataas na lagnat? Sabihan agad ang health worker. | Sakit sa dughan, lisod ginhawa, pamanhid o taas nga hilanat? Sultihi dayon ang health worker. |
| **Your data is private (RA 10173).** Guest results are anonymous. Health workers see your records only if you allow it. | **Pribado ang iyong datos (RA 10173).** Anonymous ang resulta ng bisita. | **Pribado ang imong datos (RA 10173).** Anonymous ang resulta sa bisita. |

---

## Placement Map

```mermaid
flowchart TD
    P1["1 - Main poster: front panel, eye level"] --> S2["2 - Start: beside touchscreen"]
    S2 --> S3["3 - Pulse/SpO2: beside finger hole"]
    S3 --> S4["4 - Temperature: beside IR sensor"]
    S4 --> S5["5 - Weight: on scale platform (floor)"]
    S5 --> S6["6 - Height: back guide / pole"]
    S6 --> S7["7 - Blood pressure: BP station"]
    S7 --> S8["8 - Results legend: beside screen"]
    S9["9 - Hygiene: by sanitizer"]
    S10["10 - Safety and privacy: side panel"]
```

> [!TIP]
> Have a native Tagalog and Bisaya speaker (for example a BHW) check the wording before printing.
> Lines not taken from `i18n.py` (footers, tips and the safety notice) were written for these stickers.
