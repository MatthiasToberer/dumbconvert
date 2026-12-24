# DumbConvert in detail

How the app works, every key, what each control does in NegPy, and why the defaults are what
they are. For installing and running it, see the [README](../README.md).

## Rolls and single frames

When you add scans you choose how they are analysed:

- **A whole roll** (a folder, or drop on the left half): every frame is measured, the
  measurements are pooled with NegPy's `pool_frame_bounds` (median, unusual frames such as
  a red wall or a sunset left out), and the roll gets **one colour baseline** and one
  grey axis for cast removal (a frame with no grey in it is balanced like its neighbours).
  Each frame keeps its own brightness range, and an unusual frame keeps its own measurement. This is what lab scanners do: the Frontier reads the
  whole order before correcting colour. The roll is analysed as soon as it loads, and can be
  exported straight away. The **film stock** field (highlighted) and the line at the foot of the window ask for a stock until one is chosen (type to
  search NegPy's catalogue of negative stocks, pick "Other colour negative" / "Other B&W negative",
  or "No film stock", which is how the roll was already analysed, so it measures nothing again):
  - B&W stocks convert in B&W automatically;
  - colour stocks use their own dye-unmix (crosstalk) matrix when NegPy ships one, and their own
    Lab print colours (see below); respools of Kodak Vision3 (CineStill, Flic Film, Silbersalz35)
    use Vision3's;
  - choosing or changing the stock analyses the roll again (at once, even mid-analysis);
  - film, camera, roll name and frame number are written into the exported file (EXIF/XMP).
    The scan's own EXIF is not copied, because it names the scanning camera.
- **Single frames** (drop on the right half): each picture is analysed on its own.

Each roll is a group in the left column; click it to see its frames. Exports go into one
subfolder per roll.

## Keyboard workflow (like a lab scanner)

Rolls are on the left, one card each (name, film stock, frame count; the chevron opens the roll's details);
the frames of the selected roll sit in a **filmstrip** at the bottom, numbered on the thumbnail. Once a roll is loaded you can work from the keyboard alone.

**Every key can be changed** in the **Keys** tab at the top of the window (or press F1). It shows a
keyboard with each key's job on it: click a key, or press it, and choose what it does from the list. Changes apply
at once and are saved (`keys.py` stores them with Qt's `QSettings`). Keys that aren't on the drawing, such as
Home or keys of a non-US layout, can be set by pressing them.

The defaults:

| Keys | Action |
|---|---|
| ← / → | Previous / next frame |
| Space or Return | Next frame, continuing into the next roll |
| ↑ / ↓ | Previous / next roll |
| **Hold Q, W or E, then ↑ / ↓** | Density (darker / lighter) · Contrast · Saturation |
| **Hold A, S or D, then ↑ / ↓** | Cyan ↔ Red · Magenta ↔ Green · Yellow ↔ Blue |
| Shift + ↑ / ↓ while holding | 4× step |
| Z / X / C / V | Zoom · Crop · Auto crop · Auto straighten |
| B (hold) / N / M | Before · Pick a neutral spot (then click it) · Mirror |
| J / K / L | Rotate left · Auto WB (also 0) · Rotate right |
| U / I | Heal dust (click specks, Alt+scroll for brush size) · Clean an area (draw around it) |
| F / P | Full screen: only the photo (F or Esc to leave) · Contact sheet of the roll |
| , / . | Straighten 0.1° (Shift: 1°) |
| Backspace | Reset the frame |
| Cmd + Backspace | Remove the selected frames from the list (right-click a frame or a roll does the same; files on disk are never touched) |
| Crop (X) | A frame appears on the photo, held to the frame's own shape (Original). Pull its corners or edges, drag inside to move it, pick another format under the photo (Free, 3:2, 4:3, 5:4, 6:7, 1:1, XPan; Turn swaps upright and landscape), or rotate and flip the picture. The white border shows around the frame (O toggles it). Return applies, Esc cancels |
| F1 | Keys tab |

The six corrections sit under the left hand (Q W E above A S D), so it never has to move: hold one and
press ↑ or ↓ with the right hand, which is on the arrows anyway to move through the frames. Each colour is one control with two directions: less
cyan is more red, which is why the on-screen C column has a cyan + and a red −. Unassigned actions you can
put on a key: one-step + / − keys for every correction, copy, paste, undo, redo, export.

Always the same (Ctrl instead of Cmd on Windows and Linux): Cmd+Z / Cmd+Shift+Z undo/redo, Cmd+C / Cmd+V copy/paste settings, Cmd+A select every frame
(then any correction changes them all), Cmd+E export, Esc to leave a text field. Letters typed in text fields
never change the picture.

## Zoom

The preview is rendered at the picture area's own pixels (two per point on a Retina screen, 1600 to 3200 px on
its long side), so it shows one to one instead of enlarged; a larger window renders it again.

Check grain, focus and dust like in Lightroom: **Z** or a click toggles between Fit and 100% (one scan pixel per
screen pixel) around the pointer; **pinch** or **Cmd + scroll** zooms smoothly; **drag** or **scroll** pans. Fit is
the furthest out. Past the preview's resolution DumbConvert renders the full-resolution picture in the background
("Loading detail…", a few seconds for a 24 MP raw) and swaps it in; edits while zoomed update it. Healing works
at any zoom (Alt + scroll sizes the brush). A new frame, a turn, a crop or straightening goes back to Fit.

## Exif tab

The **Exif** tab keeps the rolls, the photo and the filmstrip, and swaps the right column for the
metadata written into exported files: **date**, **location**, **camera**, **lens**, **exposure** and **film stock**.

- The roll details on the left are every frame's defaults; they show greyed out ("· from roll").
  Typing in the Exif tab gives the selected frames their own value; clearing a field goes back to the roll's.
- **Date** is the day you shot the film, written as EXIF *DateTimeOriginal*: what the iPhone's Photos and
  Lightroom show as "taken" (without it they fall back to the scan or export date). It is a date picker:
  click it for a calendar, or type with the keyboard; an impossible date cannot be entered. Delete clears it.
  When exporting again from Lightroom, keep its metadata setting on "All Metadata" (or "All Except Camera Raw
  Info"): "Copyright Only" drops the date.
- **Location** (magnifying glass) works like the Weather app: type a place, pick it from the list (↑ ↓ Return or a click), and its GPS coordinates
  are attached. You can also paste coordinates (`35.0116, 135.7681`, a Google Maps link, `40.7128° N, 74.0060° W`).
  Only coordinates go into the file, as the iPhone does: Photos and Lightroom show the place on their map
  and look up its name themselves. The roll's Location field on the left works the same way.
  The search uses Photon (photon.komoot.io, OpenStreetMap data); only the typed words are sent.
- Under the photo: **Copy EXIF**, **Paste to Selected**, **Paste to Whole Roll**, **Set as Roll Defaults**
  (this frame's values become the roll's details) and **Clear Selected** (back to the roll's details).
  Select several frames (Cmd/Shift-click, Cmd+A) and a field edit changes all of them.
- **Camera and lens presets**, in the Exif tab and in the roll details alike: typing suggests matching presets;
  the ▾ inside the field lists them, saves the current value as a preset, and opens **Edit Presets…**.
  One shared list, saved between sessions.
- **Saved as you go**: a field lights up when its value is stored, and "✓ Saved · 3 frames" shows how many
  frames it reached. Roll details say so in the status bar.
- **Roll details** fold away (ROLL DETAILS), so a session with several rolls keeps the list in view.
- **Exposure** is what the camera was set to, as text (`1/250s f/8 ISO 400`); it is written instead of the
  scanning camera's own exposure. A Negativicer roll fills it for every frame.

## Negativicer rolls (.nfr)

A light-meter app can keep a log of a roll while it is shot: the camera, lens and film, and for every
frame the time, place, exposure, what the meter read and a picture of the scene. DumbConvert reads such
a log in the open NFR format ([Negative Film Roll 1.x](https://github.com/MatthiasToberer/nfr-format), `.nfr`
or `.nfr.json`), as written by the [Negativicer](https://negativicer.com) app, and its older `.negativicer` files.

**Opening one.** Put the roll file in the folder of the scans (or the folder above it) and drop the folder as a
roll, or use **+ › Add Roll from Negativicer…**, or right-click a roll › **Import Negativicer Roll…**, or drop
the file on the window. A window then pairs the scans with the frames of the log:

- Each scan's row shows the scan, the frame it is paired with, the phone's picture of that frame and its notes,
  so a wrong pairing shows at a glance.
- **Order**: by the number the file name ends in (`roll2_00007.ARW` is frame 7), or the scans in order of their
  names, or the same from the last. Automatic takes the numbers when every numbered scan names a frame of the
  roll, else the order. Scans whose name has no number (`flatfile.ARW`) are paired with no frame.
- **Shift** moves every scan that many frames on (frame 1 not scanned, a leader scanned first). A row's menu
  pairs one scan by hand.
- **Skip frame** leaves out a logged frame that is not on the film, e.g. the first one, taken before the film was
  wound on far enough: the next frames move up. It stays in the list, **Use again** takes it back.
- **Insert blank** is for a scan that is not in the log (you forgot to meter it): it gets no frame, and the logged
  frames move on by one. It still gets what belongs to the whole roll: film, camera, lens, development.
- The line below the list names the frames left without a scan. Both choices are kept with the roll.
- **Film**: the roll's film found in the film list by maker and name (`HP5+` is Ilford HP5 Plus), else
  "Other B&W / colour negative"; it can be changed.
- **Fill in** picks what the log fills in. A detail you typed is kept, unless **Also replace** is on. Importing
  again replaces what the last import filled in.

**What it fills in.** Film stock; camera and lens (a frame shot with another lens gets its own); date and time
of every frame; the place of every frame that has one (the log's place name is shown, only coordinates go
into the file); the roll's place (its first frame's); the exposure of every frame; developer, dilution, time,
temperature and push/pull into the exported metadata.

**What it changes in the conversion.** Only what the photographer decided at the camera, and every change is an
ordinary slider value that Undo and Reset take back:

- **Print as metered** (on by default). A converter brings every frame to a normal brightness, also a frame
  that was darker or lighter on purpose. The log knows what the meter read and what was set, so DumbConvert
  sets **Exposure** and **Contrast** to print each frame as metered, once the roll is measured. It renders the
  frame, measures it and corrects, a few times over.
  - *Spots placed in zones* (Zone System metering). Each zone is one stop of print brightness: zone V middle
    grey (18 % reflectance), zone III 4.5 %, zone VII 72 %. Exposure moves the spots' average to their zones,
    Contrast their spread, like the time and the paper grade under an enlarger.
    The spots are measured where they lie in the phone's picture (inside the part the film frame covers, when
    the log says). They are used only when they agree with the scan: the spot that read brighter on the meter
    must be brighter in the scan too, and the scan must be turned like the picture (landscape or portrait).
    Turn and crop the frame first, then **Meter This Frame**. Zones that ask for the brighter spot to print
    darker are not used either.
  - *Otherwise* the deviation from the meter: the stops the film got over or under what the meter read
    (a filter's light loss and a long exposure's reciprocity counted). The light in the middle of the frame,
    averaged as a reflected-light meter does, prints that many stops off middle grey.
  - The Negativicer panel (right, under Refine) runs it again for one frame or the whole roll.
- **Push/pull.** A pushed roll's thin shadows open up a little (Shadows +0.08 a stop, at most +0.24); a pulled
  roll's flat negatives get a little more Contrast (+5 % a stop). A starting point for the roll, nothing more.
- **Blank frames** (skipped or wasted, as the log says) are left out of the roll's analysis.

The phone's picture never takes part in the conversion: it is a reference for you, in the import window and in
the **Negativicer** panel (colour or monochrome, folds away like Refine). The roll file is read, never changed;
the session remembers where it is.

## Editing tools

- **Undo / Redo** (Cmd+Z / Cmd+Shift+Z), per frame. An edit becomes one step once you pause.
- **Strip and Grid views**: the two icons at the right of the bottom bar. Grid shows the whole roll where the photo
  was (the slider beside them sets the frame size); click or Cmd/Shift-click to select, and the panels edit the
  selection as in the strip. Double-click a frame to open it; Crop, Heal and full view open it too.
- **Sliders never scroll**: scrolling over a fader, a slider or a dropdown scrolls the panel and changes nothing.
  Drag, click a fader's arrows, use its key, or type the number.
- **Type a number**: click the number under a fader or beside a Refine slider and type one; Return or clicking away
  applies it, Esc keeps the old one. Double-click resets.
- **Hold for Before**: shows the automatic conversion without your adjustments (same crop).
- **Batch editing**: select several frames (Cmd/Shift-click) and any adjustment changes all of
  them. **Copy / Paste** does the same between any frames. The arrow beside Copy picks what Paste
  carries, like Sync's: the same groups, remembered on their own. Crop and rotation stay per frame
  unless ticked there.
- **Straighten**: ±15° slider, or **Auto**, which levels the picture using the film frame's edges.
  The empty corners are cropped away.
- **Roll details**: film stock, Develop preset, camera, lens, date shot (2024 / 2024-06 / 2024-06-21)
  and location, all written into exported files.

## Pro toolbar

**Settings ▸ Pro toolbar** adds a strip above the photo. It looks like the toolbar under the photo and hides with
it: during cropping, on the Exif tab and in full view. None of its tools changes the picture or the export.

- **Histogram**: the RGB histogram of the photo as shown, updated while you edit. The marks at its ends light up
  when shadows (blue) or highlights (red) clip in any channel.
- **Clipping**: paints the clipped highlights red and the clipped shadows blue on the photo.
- **Samplers**: click the photo to place up to four colour samplers; each shows its R, G and B values, and they
  update while you edit. Drag one to move it; drag it off the photo or right-click it to remove it. Samplers stay
  with their frame; **Sync ▸ Colour samplers** sends them to the rest of the group.
- **Loupe**: the photo at 100% around the pointer. It uses the full-resolution render, so it is sharp a moment
  after a frame or an edit (the preview, enlarged, shows until then). It hides while healing and when zoomed in.
- **Colour**: a colour mask. Point at a colour and everything outside its Colour mixer band turns grey, so you
  see exactly what that band's sliders change (the mask weighs colours as the mixer does). It keeps the last colour
  when the pointer leaves the photo; a click chooses that colour in the Colour mixer, and choosing one there shows
  its mask.

One tool is on at a time: turning one on turns the last one off. Samplers stay placed while another tool is on.

## Export formats

**Export…** opens one dialog with every option: what to export (everything, this group, or the selected frames), format, size (full, long edge in pixels, or print size in cm at a dpi), colour space (sRGB, Display P3, Adobe RGB), a file-name pattern (`{name}`, `{roll}`, `{film}`, `{frame}`, `{camera}`), keep both or overwrite, one subfolder per roll, and Show in Finder (Explorer on Windows, the file manager on Linux). Every format gets the crop, rotation
and all adjustments, plus the roll's camera and film in its metadata.

| Format | Best for |
|---|---|
| JPEG | Sharing, anywhere |
| TIFF / PNG (16-bit) | Archiving, printing, editing without quality loss |
| HEIC (10-bit) | Small files with smooth gradients (Apple devices) |
| AVIF / WebP / JPEG XL | Very small files for the web |
| **DNG (compact, 14-bit, recommended)** | The best DNG for most uses. Editing further in any raw editor, at about the size of the original raw. The converted, cropped picture is stored like a camera raw: one 14-bit value per pixel in an RGGB pattern (linear, Adobe RGB primaries, lossless JPEG). The raw editor demosaics it again; fine colour edges soften slightly (avg error under 1 level out of 255). |
| **DNG (lossless, 16-bit, large files)** | The same picture with all three colours per pixel, exact 16-bit linear data. About 3× larger (≈85–105 MB for 24 MP), because film grain barely compresses. Saved as `*_lossless.dng`. |

JPEG XL has no Adobe RGB: with that colour space chosen, JPEG XL files are saved in Display P3.

## Contact sheet

Every roll can be printed on one sheet, like a darkroom contact print: open the roll's details in
the left column and press **Contact Sheet** (or right-click the roll, or press **P**). The frames lie
on the paper at their real size, with their adjustments, in the roll's order. Options: paper size,
film (35mm, half frame, 120 sizes, or detected from the frames), strips of film with perforations and
edge print or upright frames in rows, black or white around the film, 150 or 300 dpi, and a line with
the roll's name, film, camera and date. Saved as JPEG (sRGB) next to the roll's exports; a roll that
does not fit continues on a second sheet. The sheet is drawn by NegPy's contact-sheet code.

## Proof sheet

A sheet that shows the finished picture beside the film negative it came from: right-click a frame ›
**Proof Sheet…**, the arrow beside **Export**, or the button in the Negativicer panel. Two kinds:

- **Graphic**: a JPEG to share (4:5, 1:1 or 9:16, dark or light), with or without data.
- **Certificate**: an A4 PDF of two pages to hand over with a print. The picture with its details, print, edition,
  buyer and room for a signature; then the negative and the phone's picture. It is the photographer's own
  statement and says so: nothing is verified.

The negative is the photo in the roll file (NFR 1.2) when there is one, else the scan before conversion; you can
choose. Black-and-white film is shown in neutral grey, whatever the colour of the light behind it. Title, place, print, edition and note start with what the roll file says and are kept with the frame; the
buyer is not. You pick which data is shown; coordinates are off at first. The finished picture (as the Export
window is set) and the negative (JPEG) can be saved beside the sheet as files of their own.

## The files

| File | What it does |
|---|---|
| `dumbconvert/engine.py` | Maps DumbConvert's sliders onto NegPy's `WorkspaceConfig` and calls its renderer. **Start here.** |
| `dumbconvert/app.py` | The window: film strip, preview, sliders, export. |
| `dumbconvert/keys.py` | Key bindings: the list of actions, the defaults, the keyboard drawing, saving. |
| `dumbconvert/nfr.py` | Reads Negativicer rolls (NFR and `.negativicer`) and pairs scans with their frames. |
| `dumbconvert/nfr_dialog.py` | The window that pairs a roll's scans with the frames of a Negativicer roll. |
| `dumbconvert/proof.py`, `proof_dialog.py` | Proof sheets: painting the graphic and the certificate, and their window. |
| `dumbconvert/metering.py` | Exposure and contrast from a frame's metering: deviation and Zone System spots. |
| `vendor/negpy/` | NegPy's conversion engine (a trimmed copy, changed for this app). Its `docs/PIPELINE.md` explains the colour science. |

## How the controls map to NegPy

| DumbConvert | NegPy control |
|---|---|
| Contrast (1.00 = auto) | The contrast NegPy chose for the frame, scaled (+0.05 = about 3 % steeper). NegPy's own Grade cannot print softer than its automatic shadow floor, so DumbConvert reads the automatic result and prints it by hand with the new slope (`engine._with_contrast`) |
| Density (1.00 = auto) | Print Density (higher = darker) |
| Saturation | Chroma |
| C / M / Y | Cyan / Magenta / Yellow filtration, balanced so a step of each moves the picture equally (yellow ×1.40, magenta ×0.87). One step = 0.02; the fader covers the full range |
| L / Mirror / R | Rotation (quarter turns) / Flip horizontal |
| Crop: Edit / Auto | Manual crop rect / Auto Crop. Auto also levels a tilted scan (NegPy's frame-edge measure), unless you straightened it yourself |
| Auto WB | DumbConvert's own: makes the least colourful pixels neutral by setting C/M/Y |
| Settings (gear tab) ▸ Flat field | Flat field gain map from a photo of the bare light panel (NegPy's `compute_gain`), all images: fixes uneven light and vignetting |
| Refine ▸ Light: Exposure, Highlights, Shadows, Whites, Blacks | Lightroom-like tone controls on the finished positive (`exposure_ev`, `tone_*`, Lab stage) |
| Refine ▸ Color: Temp / Tint | White balance on the positive, like a raw converter's (`wb_temp` / `wb_tint`); the dropper sets them from a spot that should be grey |
| Refine ▸ Color: Split toning | One hue for the highlights and one for the shadows, at one gentle strength: NegPy's toning stage (`highlight_tint_*` / `shadow_tint_*`, CIELAB), after the lab, so DC Conversion's curves never undo it; far left is off. Colour film only |
| Refine ▸ Color: Mixer | Hue, saturation and luminance per colour band, in Oklab (`hsl_*`); the dropper picks the band from the photo |
| Refine ▸ Finish: Print look | Lab print (the default, see below), None (a straight conversion) or one of NegPy's papers and minilab renderings (`paper_profile`) |
| (automatic) Dye separation | `dye_separation` 1.1 under white light, 1.0 under RGB light |
| Refine ▸ Finish: Glow | `glow_amount` (Lab stage): a soft glow around bright areas, like a minilab scan's soft focus |
| Refine ▸ Sharpen | `sharpen` (Lab stage), NegPy's default 0.25 |
| Refine ▸ Colour noise | `chroma_denoise` 0–3, default 1.0 (NegPy's 2.5 removes barely more speckle and costs some colour) |
| Heal Dust (H) | `manual_heal_strokes`: each click is a search area; NegPy repairs only what stands out from the film around it. Clicks are mapped to the raw scan with NegPy's UV grid, so crop and rotation can change later. Scroll for brush size; every spot is one undo step |
| Clean Area (A) | The shape you draw is filled with heal bands (`manual_heal_strokes`), so inside it NegPy repairs whatever stands out from the film around it and leaves clean film alone. Right-click a shape to remove it; each shape is one undo step. |
| Pick Grey (W) | DumbConvert's own: sets C/M/Y so the clicked spot comes out grey |
| (automatic) Film crosstalk | From the roll's film stock (`crosstalk_matrix`), the film's own dye matrix under either light |
| Settings ▸ Scanning light | White (a broadband panel: dye separation 1.1) or RGB (separate LEDs: no extra separation). Camera RAWs never decode on the camera's white balance: a roll decodes on one balance read from its film base |
| Settings ▸ Accent | The colour of what is chosen: purple, blue, gold or teal |
| Settings ▸ Vintage theme | The look of a minilab scanner's software around 2000 (a Windows 2000 desktop: grey bevelled buttons and panels, white sunken fields, navy title-bar headers, Tahoma). Only the look changes; every control stays where it is. The accent is fixed to navy while it is on |

## Saving a session

There are no projects or sidecar files. The save icon in the tab bar (Cmd+S, Ctrl+S on Windows
and Linux) keeps the open rolls and their adjustments inside the app; a dot beside it shows unsaved
changes. Quitting with unsaved changes asks whether to save, and the next start offers the saved
session back. A crash loses nothing either: the work in progress is written to a small recovery
file every few seconds, in the app's data folder, and offered back at the next start.

The place search in the Exif tab sends the words you type to Photon (photon.komoot.io), a free
search over OpenStreetMap. No key or account is used, and nothing else leaves your computer.

## Why these defaults

DumbConvert starts from a more film-like setup than NegPy's neutral defaults:

| Setting | NegPy default | DumbConvert | Why |
|---|---|---|---|
| Look | Digital (a straight conversion) | Lab print | A straight scan conversion leaves out what printing on photo paper does to a negative's colour. Lab print adds it back, per film stock, from the makers' data sheets: a spectral simulation of each film exposed, scanned under a white LED by real camera sensors, and printed on the paper its maker pairs it with (`PRINT_CHARACTER` in `engine.py`, method in `tools/print_character/`). Kodak stocks turn yellows toward amber and blues toward teal with quieter greens; Fujifilm keeps lemon yellows and cooler greens. A stock with no data of its own gets its maker's average: Fujifilm's for Fujifilm stocks, Kodak's for the rest. With no film stock chosen there is no character to add: the conversion stays straight, so choosing the film is what brings its look. The full measured hue turns, with the overall colourfulness left as it is; a colour is only ever made quieter, never stronger. |
| Crosstalk | off | the film's dye matrix (Generic C41 or the roll's stock), 1.0 | Under white light a camera mixes the dye layers a little; the film's own matrix unmixes the film. |
| Dye Separation | 1.0 | 1.1 (white light) | A small overall lift for what a broadband light and a Bayer sensor lose. |
| Cast Removal | 0.5 | 0.2 | NegPy's 0.5 tints the greys of a roll; the auto curves (below) balance each frame instead. |

### Develop: Neutral, DC Conversion, DC Conversion + Grade

Every colour frame has a Develop preset: set it for a whole roll in the roll's details, or per frame above
the colour faders. New frames start on Neutral, or on the preset chosen in Settings, and Sync carries it. Each is measured once per frame from the whole scan, rendered with the look at its
defaults: the picture is the auto crop's box, so your crop, straightening and sliders never change it,
and your sliders work on top. NegPy draws everything (both engines), so preview, zoom and export agree.

- **Neutral**: the plain conversion. Cinema film (CineStill, Kodak Vision3 and its respools, Lomography
  Cine200) and B&W film start on it when chosen (`engine.neutral_develop`); a regular film chosen after one
  goes back to the Settings preset. B&W has no other preset.
- **DC Conversion** (`dumbconvert/curves.py`): DumbConvert's colour engine, three tone curves per frame (lab `channel_curves`).

| Rule | What it does |
|---|---|
| Stretch | each channel half way toward its own darkest and brightest 0.5 % |
| Balance | each channel's average 40 % of the way toward a shared midtone, by a power: black and white stay |
| Balance per tone | shadows, midtones and highlights each 30 % toward grey; blue and cyan areas (sky, water, shade) never count |
| Print | one fixed curve per channel: the final contrast and character |
| Rebate | when the scan shows the film's border, tones at its level print black; brighter tones are untouched |

- **DC Conversion + Grade** (`dumbconvert/grade.py` on top of DC Conversion): DumbConvert's own edit, close to a final export.
  Each per-photo change is found by trying it on the frame's analysis render as DC Conversion prints it.

| Rule | How |
|---|---|
| Brighter when dim | shadows and midtones lift 60 % of the way toward a median L* of 54; highlights and sky keep their values; a frame is never darker; a night frame (median under 22) barely moves |
| A little warmer | the near-grey parts move 70 % of the way toward b* 3, never cooler; bright blue areas (sky) never count |
| Sky detail | Highlights comes down (up to 0.3) when the brightest parts run into white; a print shoulder on every frame, stronger near white; large bright areas held back (NegPy tone mask); the curves ease into white (0.78 to 0.99, encoded) |
| Skies and water calmer | blues lose up to 18 % saturation (aquas 0.8 of it), by how strong the frame's blues are |
| Colours apart | saturation x 0.95; NegPy film finish: subtle colours up, strong ones calmer |
| A touch of colour | shadows a little warmer (deep blues warm a touch), highlights a faint warm cream; any cast left in the near-grey shadows and highlights goes |

Each frame is balanced on its own, so the frames of a bracket can differ a little in colour.

To expose another NegPy control, find its field in `vendor/negpy/negpy/features/*/models.py`
(the comments there say what it does), add it to `Settings` in `engine.py`,
map it in `to_config()`, and add a `line(...)` row in `app.py`'s `_build_more` (the Refine section).

## Updating NegPy

```sh
cd vendor/negpy && git pull
cd ../.. && .venv/bin/pip install ./vendor/negpy/negpy_core
```

## License

DumbConvert includes NegPy, so the whole project is **GPLv3** (see `LICENSE`).
You can use and change it freely. If you share it, share the source under GPLv3 too.
