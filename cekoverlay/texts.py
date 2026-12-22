# Langues, textes de l'interface (tr), aide intégrée, formats de date et d'heure

import base64
from datetime import datetime

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

from cekoverlay.assets import LOGO_DISPLAY_WIDTH, LOGO_PNG_BASE64
from cekoverlay.paths import log_once
from cekoverlay.version import APP_AUTHOR, APP_DISPLAY_NAME, APP_VERSION, VERSION_HISTORY, VERSION_HISTORY_TITLE

# Texte de l'onglet Aide (syntaxe Markdown : ## titre, - liste, **gras**, `code`)
HELP_TEXT = {
    "en": """
## What is this?

A small, always-on-top overlay that shows your hardware sensors live (temperatures, loads, clock speeds, FPS, network…) read from **HWiNFO**, **LibreHardwareMonitor** or **Windows** itself. It is made of blocks that you place on a plan: buttons, clock, date, gauges, linear gauges, graphs, sensor blocks (GPU, CPU…), text blocks and image blocks.

---

## Prerequisites

1. For temperatures, fan speeds and voltages, **HWiNFO** (64-bit) must be running, with its sensors active (Sensors window); LibreHardwareMonitor can replace it (see below), and a few sensors are read from Windows without either.
2. In the HWiNFO settings, check **Shared Memory Support**. The overlay reads the sensor values through this feature.
3. With the **free** version of HWiNFO, Shared Memory Support switches itself off after **12 hours** and has to be enabled again by hand. HWiNFO Pro has no such limit.

**Source warning**: if a source whose sensors are shown stops answering (HWiNFO closed, LibreHardwareMonitor closed…), an orange banner appears over the blocks, with one line per missing source: after about 6 s for HWiNFO (3 of its update intervals, at least 6 s), 2 to 3 s for LibreHardwareMonitor. The values of its sensors turn to a gray “—”. The banner stays until the source is back; *System…* opens the *System* tab (where each source shows its state). Clicking **×**, or opening the *System* tab, shrinks it to a small **⚠** badge in the bottom-left corner (“⚠ 2” for two warnings): hover it to read the details, click it to open the *System* tab. If another source stops in turn, the full banner comes back; everything disappears by itself once the sources answer again. On a narrow overlay the banner uses short texts (“⚠ HWiNFO missing”), the full text being in the tooltip. The same banner says when the **settings could not be saved** (full disk, protected folder…): what you change then would be lost when CEKOverlay closes; it goes away at the next successful save.

**Windows sensors**: even without HWiNFO, the overlay reads a few sensors from Windows itself (performance counters): CPU load (total and per core), memory, free space of the drives, disk and network rates, GPU load and video memory. Windows gives no temperatures, fan speeds or voltages: for those, HWiNFO or LibreHardwareMonitor is needed. The *Source* column of the *Sensors* tab shows where each sensor comes from; the same sensor read by several sources appears on several lines.

**LibreHardwareMonitor** (free, portable) can be a third source: start it as administrator (it installs its PawnIO driver the first time), then in its options turn on *Remote Web Server → Run* (port 8085; listen address 127.0.0.1 recommended, so that the sensors are not shown on the network). Its sensors appear with the *LHM* source; its transfer rates are always shown in KB/s for the network and in MB/s for disks and the GPU bus. The *System* tab turns each source on or off, sets the LibreHardwareMonitor port and shows the state of each source.

---

## Using the overlay

- **Open the settings**, in three ways:
  - the **gear** of the *Buttons* block;
  - a **right-click on the overlay**: *Settings…*, *Lock the overlay position and size*; *Undo* and *Redo* (those of the settings when they are open; otherwise the moves, zooms and sizes made with the mouse on the overlay, 20 steps); *Profile* (choose another profile), *Overlay* (show another overlay of the profile, or *Next overlay*); *Fit window to content*, *Hide the overlay*; *Quit*;
  - the **CEKOverlay icon next to the Windows clock**: the same menu, without *Fit window to content* and with *Bring back to the main screen*. Double-click the icon to open the settings.
- **Profiles button**: choose another profile from a list. It is disabled while the settings window is open (so is the *Profile* line of the menus; hover it to see why).
- **Padlock**: locks or unlocks position and size. Closed and orange means locked. It is the same setting as *Lock the overlay position and size* in *Overlay window and background* (*Overlay* tab) and in the right-click menu.
- **Move, resize**: drag the overlay with the left mouse button to move it. Its bottom-right corner (three small lines when hovered) zooms the whole overlay, its right and bottom edges give it room: the same handles as its frame on the plan.
- When locked, the overlay cannot be moved.
- **Hidden overlay** (*Hide the overlay*): show it again with the icon next to the Windows clock, or with your keyboard shortcut (*System* tab). It is shown again at the next start.
- **Keyboard shortcuts** (*System* tab): one key combination, for example Ctrl + Alt + H, hides or shows the overlay from any application, even in a game; another one, *Next overlay* (for example Ctrl + Alt + O), shows the next overlay of the profile.
- **Starting CEKOverlay again** while it runs shows the overlay instead of opening a second one. `CEKOverlay.exe --quit` closes the running overlay cleanly (settings saved), for example from a script.

---

## The settings window

- Every change is **applied and saved at once** (text and sliders after a short pause). **↶ Undo** and **↷ Redo** (Ctrl + Z, Ctrl + Y) step back and forward through your last 50 changes. They are always at the bottom of the window, and at the top of the right-click menus of the plan, of the list of blocks and of the overlay. **Undo all** goes back to the settings you had when the window was opened (it can itself be undone). **OK**, the close cross and Esc close the window and keep the changes. Switching profile or overlay starts a new history.
- The windows always use CEKOverlay's dark theme, whatever the Windows theme (light or dark).
- **Help** tab: a *Contents* on the left (a click brings a part to the top; it follows your reading) and a search field at the top: every match is highlighted, the counter says where you are (*1 / 5*), **↑ / ↓** or **Enter / Shift + Enter** go to the next or previous one; capitals and accents do not count.
- The **mouse wheel** changes a list, a number or a slider only after you click it; otherwise it scrolls the page, so a setting cannot change by accident.
- The active tab and block are shown in **pale yellow**.
- On a small screen, the settings window opens on your largest screen.
- The settings window first opens beside the overlay; if you move it, it reopens where you left it until CEKOverlay is restarted.
- Like any Windows window, it can be **minimized** or **maximized** (buttons at the top right); it shows in the taskbar with the CEKOverlay logo.

---

### Sensors

*Every sensor your sources read, to check as favorites: only favorites go into the blocks.*

- **Favorites**: check your **favorite** sensors: they come first when you choose a sensor for a block (a sensor chosen among *All sensors* becomes a favorite). Checking a sensor does not show it yet: place it in one or more blocks in the *Overlay* tab. Unchecking a favorite that is placed in blocks asks for confirmation, then leaves an empty slot (⌖) in its place in these blocks. A sensor you uncheck stays in the list until the filter changes, so you can check it again.
- **Sources**: the sensor sources are turned on or off in the *System* tab (the favorites of a source you uncheck show OFF; with no source checked, a line above the list leads there).
- **The list**: the columns *Favorite*, *Sensor*, *Source*, *Custom name* and *Live value* (with the unit of the source, translated into your language; it follows the overlay every second). Drag the bar between the list and the explanation to widen the list (the extra width goes to the *Sensor* and *Custom name* columns, and is kept); double-click it to go back to the automatic width. **Drag a row** up or down to change the order of your favorites: they keep this order in the profile.
- **Find a sensor**: click the title of the *Favorite*, *Sensor*, *Source* or *Custom name* column (funnel): favorites only or non-favorites only, a part of the name (or simply type it in the list), sources to show, custom names only or original names only. A filtered column has a teal funnel, and a line at the right of the list, under the explanation, says how many sensors are shown, with the **✕ Clear filters** button. The *Favorite*, *Source* and *Custom name* filters are kept when you reopen the settings.
- **Rename**: 30 characters at most; a custom name, different from the name of the source, is shown in pale yellow; type the name of the source again, or empty the field, to go back to it: a name is never empty, an emptied field gets the name of the source back when you leave it.
- **Where it is placed**: **hover over a sensor** to see it (blocks, gauge, graph, linear gauge). The name, the decimals and the unit shown in each block are set in the block itself (*Overlay* tab, *Content*). Their font, size and colors are set in the *Overlay* tab too: the style of a sensor in each block it is placed in, and the default style (every sensor without its own style) with *Default style ▾* in a block.

---

### Overlay

*Everything the overlay shows: its blocks, placed on the plan, its window and its background.*

#### The profile's overlays

- **Several overlays per profile**: a profile can have several **overlays** (24 at most), for example one for games and one for the desktop; only one is shown at a time. Each has its own blocks, background, styles, place and size; the favorites (*Sensors* tab) are shared by all the overlays of the profile.
  - **The Overlay card**: the overlay shown (choose another one to show it at once, its settings replace those of the tab), the number of overlays.
  - **Manage ▾**: *New overlay…* (the buttons, the clock and the date, in the original style), *Duplicate…* (a copy of the overlay shown), *Rename…* (30 characters at most, like the name of a profile).
  - *Export this overlay…* (the overlay shown in a `.cekoverlay` file, in Documents by default: its blocks, background, styles, images and the sensors it uses, to keep it or to share it).
  - *Import an overlay…* (adds the overlay of a `.cekoverlay` file to the profile and shows it; a window first gives its name, which you can change, and what its sensors become on this PC: read here, found under the same name and unit (taken at once), or not found, which become slots to fill unless you uncheck the box; a file made by a newer version of CEKOverlay is refused, a whole profile is imported in the *Profiles* tab).
  - *Delete* (after a confirmation; a copy of the overlay, a `.cekoverlay` file, goes to the Recycle Bin; the last overlay of a profile cannot be deleted).
  - **Switching overlays**: Showing another overlay starts the history again (*Undo* does not go back to the other overlay). You can also switch from the right-click menu (*Overlay*) and with the *Next overlay* shortcut (*System* tab), in the order of the list.

#### The tab at a glance

- From left to right:
  - **Left column (in two parts)**: at the top, the *Overlay* card holds what acts on the overlay itself (its title with the number of overlays, e.g. *2 / 24*, the overlay shown and *Manage ▾*); under *Blocks*, the list of the blocks (the eye in front of a block shows or hides it on the overlay with one click, a hidden block is gray; the padlock after it locks or unlocks it; click a line to select it, right-click for its menu; the eye and the padlock each have a tooltip; a name that is too long ends with “…”, the whole name is in its tooltip), with *+ Add a block ▾* under it.
  - **Tool column (what the selected blocks can do)**: *Shown* / *Hidden*, *⤢ Fit* (*↺ Zoom 100 %* for a block with a zoom), *🔒 Lock*, *🎨 Style ▾*, *⧉ Duplicate*, *🗑 Delete*, then *▲ Front* and *▼ Back* (the level of the selected blocks, in blue; see *Place of a block*) (grayed out when no block is selected; with several blocks selected, also *Align ▾* and *Distribute ▾*; the full name of each button is in its tooltip).
  - **Plan of the overlay**: with the zoom, *X* / *Y* of the selected block, *▦ Show grid*, *💬 Tooltips* and *?* (what you can do on the plan) under it. An overlay without any block shows *+ Add a block* in the middle of the plan.
  - **On the right**: the settings of what is selected, under *🖥 Overlay ›* when a block is selected (a click on it goes back to *Window and background*).
  - **Grips**: A grip between the list and the plan sets the width of the list (double-click: usual width), another one between the plan and the settings shares the room between them (double-click: narrowest settings, as at the first opening); both widths are remembered.
  - *Undo* / *Redo* (Ctrl + Z / Ctrl + Y) are shared with the settings.

#### The plan

{{PLAN_KEYS}}

- **The view of the plan**: the plan opens framed on the whole overlay (its window and every shown block, even those that go past it), centered, and stays framed when its size changes, until you zoom or scroll yourself. The zoom is in real size: 100 % = the blocks as big as on the overlay (from 25 % to 400 %); a click on the percentage goes back to 100 %. Ctrl + wheel zooms on the plan (then the wheel, the scroll bars or the middle mouse button move the view); *Frame the overlay*, in the right-click menu of an empty area of the plan, shows it whole again. *💬 Tooltips* (under the plan, next to *?*): unchecked, the Overlay tab shows no tooltip; checking it again brings them all back. The lighter area with a thin outline, marked *overlay*, is the part of the plan the overlay shows. *▦ Show grid* (next to the zoom, unchecked by default): unchecked, the plan shows neither the grid nor the frame of the overlay, and looks like the overlay on the screen; the choice is remembered. The plan can still be changed the same way.
- **On the plan**: the blocks are drawn as they look on the overlay, live (values and clock follow), on a grid whose spacing, in pixels of the overlay, is set next to the *Show grid* box (1 square = 1 sensor line). Places count in squares: changing the font of the sensors moves the blocks with it, so set it before lining blocks up on a background image.
  - **Selecting a block**: click a block to edit its settings (Tab / Shift + Tab: next / previous block). A click in an empty area selects *Window and background*; a right-click there opens a menu: *Window and background…*, *Add a block*, *Frame the overlay* and, for an overlay of fixed size, *Show the whole plan*. A block shows four corner marks around it, outside (nothing is drawn over it: the plan is a true preview), when the mouse is over it, in yellow when it is selected.
  - **Moving, resizing**: drag a block to move it; it stays where you drop it, even over other blocks (Esc during the drag cancels). Its handles are just outside it: the yellow square at its bottom-right corner, a small bar in the middle of its right edge for a block that has a width, and one in the middle of its bottom edge for a sensor block (its height). Arrows move the selected block to the next line of the grid, or by one pixel when the grid is hidden (Alt + arrows: always one pixel; Shift + arrows: its size or its zoom).
  - **Block zoom**: the clock, the date, the buttons, a gauge, the sensor blocks and the text blocks grow or shrink without distortion: the **corner handle** sets their **zoom**, from 25 to 400 % (Shift + arrows: ± 5 %; ± 1 % with Alt). The clock, the date, the buttons, a gauge and a text without *Wrap long lines* always take the size of their content, and *↺ Zoom 100 %* (tool column or right-click) puts them back to 100 %. A sensor block and a text with *Wrap long lines* also have a **width**: the bar in the middle of their right edge changes it. A sensor block keeps the size you give it (the bar of its bottom edge sets its height): *Rows* and *Vertical position* only place its lines inside it, and *Fit* gives it the size of its content. A graph, a linear gauge and an image block have no zoom: the corner handle changes their width and height. **Several blocks** selected (Ctrl + click, a rectangle or Ctrl + A): a yellow handle at the corner of the group makes them all grow or shrink together, their places too. Changing a zoom moves no other block: if the block then covers a neighbor, move one of them. Not to be confused with the zoom of the plan view or the *Image zoom* of a background image.
  - **Several blocks at once**: Ctrl + click adds or removes a block, a rectangle drawn from an empty area of the plan selects the blocks it touches, Ctrl + A selects them all; dragging one of them moves them all together, arrows too.
  - **Right-click** on a block (or on the selection): hide or show on the overlay, fit to its content, duplicate, lock or unlock, copy and paste the style, bring to front or send to back, delete (the Delete key deletes too); with several blocks selected, *Align ▸* and *Distribute ▸* too.
  - **Content size, warnings**: double-click (or *⤢ Fit*, in the tool column) gives a block without a zoom the size its content needs. A ⚠ after its name in the list shows a block too small for its content or past the edge of a fixed-size overlay, and *⚠ N blocks to review ▾* (under *Manage ▾*) lists them, with the blocks waiting for a sensor: click one to select it.
- **Hidden blocks**: dotted on the plan, with *(hidden)*. On the overlay their place stays empty: no other block moves.

#### The overlay frame

- **The overlay frame**: the size of the overlay, the same on the plan and on the desktop. With no block selected, the plan draws its edge in dashes with three gray handles.
  - **Corner of the frame**: zooms the whole overlay: every block (locked and hidden ones too), the background image and the size of the window grow or shrink together. Nothing is kept aside: the zoom goes straight into the blocks, so the plan always shows the overlay exactly. *Undo* brings it back in one step.
  - **Right and bottom edges**: give the overlay room; nothing else moves or grows. The overlay then keeps this size: blocks past its edge are cut and get the ⚠ in the list, and *Fit window to content* is grayed out in the menu.
  - **W × H** (*Window* part of *Overlay window and background*): always the real size of the overlay; typing a size fixes it. *Fit frame to blocks*: the overlay follows its blocks again, with the same margin (half a square) on all four sides. *Fit frame to background image*: it takes the size of its image, placed in the corner. Larger than its screen, a red line says so: nothing shrinks the overlay to its screen.
  - **Background image**: when it is copied, an image larger than 2000 px is brought down to 2000 px; after that it is never shrunk. It keeps its own size in pixels (times its *Image zoom*), placed from the top-left corner of the overlay. With *Overlay window and background* shown, click the image on the plan where there is no block: drag it to move it, pull its yellow handle to zoom it. To select blocks over it without catching it, right-click the plan where there is no block: *Lock the background image*.
  - **Under the plan**: *−* / *+* (zoom by small steps, keeping the overlay in the middle of the view; hold the button to keep zooming; also Ctrl + mouse wheel, which zooms around the mouse and puts the overlay back in the middle as soon as it fits in the view).
  - **Right-click in an empty area**: *Frame the overlay* (zoom on the blocks: the view at opening; the very first time, the plan opens at real size, 100 %, if it fits) and, with a frame, *Show the whole plan* (the frame and all the blocks); with a background image, *Lock the background image*.
  - **Plan gestures**: The *?* under the plan lists what you can do on the plan, one line per gesture.

#### Window and background

- **Overlay window and background** (shown when no block is selected: a click in an empty area of the plan, *Window and background…* in its right-click menu, or *🖥 Overlay ›* above the settings of a block), on one page in two parts separated by a line.
  - **Window**: *Overlay above other windows*, *Lock the overlay position and size* and *Overlay size* (W × H). *Overlay above other windows* and *Lock the overlay position and size* are shared by all profiles and all overlays; the rest belongs to this overlay.
  - **Background**: background opacity (0 to 100 %; at 0 % the background and the frame are invisible), background color and background image. The plan shows this background (color and image) behind the blocks.
  - **Background image**: *🖼 Choose an image…* opens the *Background image* window: *My images* — no image, the current image, or *Browse…* for an image of your own — and the 15 *built-in backgrounds*, drawn at their native size of 1920 × 1080, the same picture as their thumbnail; *Preview:* shows the chosen background; *OK*, Esc or closing the window applies it, *Cancel* changes nothing, a double-click chooses a background and closes the window; the image is copied into `%APPDATA%\\CEKOverlay\\images`.
  - **Animated GIF**: an animated GIF (20 MB and 2000 px at most) stays animated, as background of the overlay or of a block: it plays at its own pace, 15 images per second at most, slows down with the animated models when the program uses too much of the processor, pauses while the overlay is hidden, and shows its first image when *Animations* is unchecked (System tab) and on the USB screen without its animations. Thumbnails show its first image. A large GIF costs more processor time than a small one: when the animations slow down to stay within 10 % of a core, the GIF itself plays more slowly.
  - **Framing the image**: *Image zoom* (25 to 400 %), *Horizontal position* and *Vertical position* to frame it as you like (*↺ Back to the corner*: 100 %, in the corner of the overlay), opacity and darkening; saved per overlay; the recommended image size is shown, updated live.

#### The list of blocks and common settings

- **Selecting in the list**: as on the plan, a click selects a block, **Ctrl + click** adds or removes one, **Shift + click** selects a run of blocks; **Delete** removes the selected blocks and **Ctrl + D** duplicates them; a right-click under the lines opens the menu of an empty area of the plan.
- **Order of the blocks**: right-click a block (plan or list): *Bring to front* puts it in front of every other block, *Send to back* behind all of them. The list order is the order of Tab, and between two blocks on the same level the lower one in the list is in front: drag a line of the list to move it. A new block goes at the end of the list (it is placed under the others), a duplicated block just after the original (it is in front of it). *Undo* puts the previous order back.
- **+ Add a block ▾** (under the list of the blocks): sensor block, image block, text block, gauge, linear gauge or graph (24 blocks of each type at most per overlay: past that, the choice is grayed out), then clock, date and buttons (one of each per overlay: grayed out when the overlay already has it). It is placed below the others at the size of its content, without moving anything, then selected (a teal flash shows it) with its *Content* tab open. A gauge, a linear gauge or a graph without a sensor is drawn on the plan with *choose a sensor →*. **What to choose opens by itself**: for a gauge, a linear gauge or a graph, the window of the models, then *Choose a sensor* (*Sensor 1*, then *Sensor 2* for a model with two sensors); for a sensor block, *Choose a sensor* (several at once); for an image block, the window of the images. Closing a window without choosing stops there: everything stays settable in the panel.
- **Colors**: a color button shows the color on its left and its code on its right. Color of a surface (frame, background, arc of a gauge): a swatch. Color of a text (title, name, value, unit, clock, date, text block): *Abc* written in this color on the real background of the block (its background if it is shown, otherwise the background of the overlay), to see at once whether it will be readable. When what it colors is off (frame or background unchecked), the button is faded but still opens the color choice.
- **Duplicate** (right-click on a block of the plan, or **Ctrl + D**): copies a sensor block, a gauge, a linear gauge, a graph, a text block or an image block, with all its content and its style, one square to the right and down. Several selected blocks are duplicated together. A title gets “(copy)”, then “(copy 2)”…; a gauge, graph or linear gauge whose title comes from its sensor keeps it, so that it follows the sensor you choose. The buttons, the clock and the date have only one copy each: they cannot be duplicated. *Undo* removes the copies.
- **Sizes**: every size comes from the blocks, their zoom and their handles on the plan. Not to be confused with the zoom of the plan (Ctrl + mouse wheel, *−* / *+*), which only enlarges the drawing of the plan. The overlay window follows its blocks by itself whenever the plan changes; *Fit window to content* (right-click on the overlay) brings it back around the content.

#### A block's panel

- **On the right, the selected block** (the bar between the plan and the panel sets its width; when the window is too narrow for the list, the tools, the plan and the panel side by side, the panel goes under the plan): its name (a name that is too long ends with “…”), an orange banner when the block is hidden on the overlay (a hidden block keeps its content), then two tabs (the last one chosen is kept from one block to the next): *Content* and *Frame and background*. In the tool column, *⤢ Fit* gives the block the size its content needs (double-click on the block does the same; the button turns orange, *⚠ Fit*, when the content no longer fits in the block) and *Shown* (green) / *Hidden* (gray) shows or hides the selected blocks on the overlay. With several blocks selected, the panel and the tool column hold what they can do together: *Align ▾*, *Distribute ▾*, *Duplicate*, *Shown* / *Hidden* and *Delete*. To delete a block (any block, the buttons, the clock and the date too): right-click on it, or the *Delete* key; *Undo* brings it back. The settings reopen on the last tab and the last block.
- **Content tab**: the title (*Show the title*, its place and color, then *Title text*), then what is proper to the block (sensors, or sensor and model for a gauge…).
  - **Titles**: every block that has one (sensors, gauge, linear gauge, graph) sets it the same way, in the *Title* part at the top of *Content*: *Title text*, then *Show the title* (and *Bold* for a sensor block), its *Position* (*Above*, *Below* for a gauge, or *In the frame*, which needs a frame in *Frame and background*; without a frame the title is drawn normally and the choice is kept), its *Color* (*Default*: the usual color) and an *Icon* in front of it, in the color of the title.
  - **Style of a sensor in a block**: select a sensor in the *Sensors in block* window; in its STYLE part, *Own style in this block* gives it its own font, size (and *Unit size*, in % of the value; *Unit position*: right or left of the value, above or below it, a line then taking two heights and the block growing) and colors in this block only; with several lines chosen (Ctrl + click), a change applies to all of them, each keeping the rest of its style (a sensor placed in two blocks can look different in each; an orange dot marks it in the list); unchecked, it follows the **default style** of the sensors (the one of every sensor without its own style).
  - **Default style ▾**: *Use the default style* (this sensor follows it again), *Make this style the default style* (a confirmation says how many sensors change, in all blocks; its box *Also in my other overlays of this profile* extends it to the other overlays, where *Undo* cannot revert it), *Restore the original default style* (the style of CEKOverlay).
  - *Apply to the whole block* gives this style to every sensor of the block; *Copy to its other blocks* gives it to this sensor in the other blocks where it is placed.
- **Layout** (last part of *Content*, for the blocks that have it): how the content sits in the block. *Rows* for a sensor block (see *Sensor blocks*), *Alignment* for the clock, the date and a text block (with its *Vertical position*), *Direction* for the buttons (*Vertical (stacked)*: gear on top, then padlock, then Profiles button), *Vertical text* for a text block and the date. The place of a block is under the plan (*X*, *Y*), its level in the tool column (see *Place of a block*).
- **Frame and background tab**: the style of the block (each block has its own; a new block starts with the default colors), in three parts like *Content*: **Frame** (*Show the frame*, color, shape, thickness, corner size…), **Background** (*Show the background*, color, opacity) and **Image**, as for the overlay: its preview and *🖼 Choose an image…*, which opens the same window as the background of the overlay (*Block image: …*, its preview at the proportions of the block; a built-in background is drawn at the size of the block), and *Remove*; then its *Fit* (fill, fit, stretch, center), *Zoom* (25 to 400 %), *Horizontal position* and *Vertical position* (*↺ Re-center*: 100 %, centered; a new image starts centered at 100 %), its *Opacity* and its *Darkening*. The zoom of the image only changes the image: the block keeps its size. Every block can have one, under its content; the plan shows it.
- **Frame shape and effects** (*Frame and background*):
  - *Shape* *Rounded*, *Cut corners* or *Stepped corners* (two steps; the small buttons choose the corners), *Corner brackets* (only the corners are drawn) or *Lines* (the small buttons choose the sides: top, right, bottom, left); *Corner size* (up to 24 px) is the rounding, the size of the cut or stepped corners or the length of the brackets.
  - **Drawn frames** (the orange *Shape* button opens every frame as a thumbnail): *Neon sign*, *Circuit board*, *Fighter HUD*, *Hazard zone*, *Armor plate*, *Notches*, *Hexagonal*, *Sweep*, *Glitch*, *Hologram*, *Gangway*, *Art deco*, *Scrolls*, *Glass*, *Tactical*, *Aurora*, *Console window*, *Dashboard*, *Airlock* and *Carbon*. Choosing one turns the frame on and sets its color and its *2nd color*; they keep room around the content (the *Circuit board* tracks go out of the frame). *Notches*, *Tactical*, *Console window* and *Dashboard* place the title themselves (tab, banner, title bar, label); the others keep it above the content. *Neon sign*, *Circuit board*, *Sweep*, *Glitch*, *Hologram*, *Aurora*, *Console window*, *Gangway* and *Airlock* move by themselves. The frame's drawing replaces the line: *Thickness*, *Line*, *Double line*, *Glow*, *Corner braces* and *Rivets* have no effect and are grayed out. The block's background, image and shadow take the frame's shape (hexagon, cut or rounded corners).
  - *Line*: *Solid*, *Dashes* or *Dotted*.
  - *Gradient* gives the frame (from the top left to the bottom right) or the background (from top to bottom) a second color.
  - *Effects*: *Double line* (a second, thinner line inside the first) and *Drop shadow*.
  - *Glow* (0 to 100 %) makes the frame shine, in its own color or in the one chosen next to it. The glow and the shadow are drawn around the frame, inside the block: a block that gets one may need a little more room (*⤢ Fit*; a block with a zoom follows by itself).
  - *Details*: *Corner braces* (a thicker, lighter bracket on each corner of the frame), *Rivets* (a dot in each corner, inside the frame; the content moves away from them) and *Accent bar* (a bar of the color chosen next to it, on the left inside the block; the content starts after it).
  - **Text glow**: in the style of a sensor (each part shines in its own color), of the clock and of the date; *Dark halo* makes it a dark halo instead, which keeps a light text readable on a light background (checked with a glow at 0 %, the glow goes to 50 %). *Hard shadow* (*Text shadow*) replaces the glow: a darker copy of the text, shifted down and to the right, without blur.

#### Buttons, clock and date

- **Buttons** (gear, padlock, profile): can be hidden (*Shown* / *Hidden*, or *Show on the overlay* in its *Content*), or deleted, since the settings stay available with the right-click on the overlay (even locked) and the icon next to the Windows clock. Hidden, its icons can appear **when the mouse is over the overlay**, in the corner of your choice (*On hover*, *Corner*: grayed out while the block is shown). If Windows cannot show the icon, this block cannot be hidden (deleted, the right-click on the overlay still gives the settings).
- **Clock**: seconds, font, size, color, bold, letter spacing, text glow, with a preview.
  - **Clock style**: *Text* (in the chosen font), *7-segment display* (drawn like a digital clock, whatever the font), *Hands (analog)*, *Nixie tubes* or *Scope*. *Italic* slants the text or the segments.
  - **Text**: *Thinner minutes and seconds* (*Digits*; the hours stay as chosen, bold or not), a *Gradient* from top to bottom toward a second color, and an *Outline* (0 to 4 px, in the color of your choice).
  - **7-segment display**: the *Unlit segments* stay faintly visible (0 to 40 %, 0 = hidden), and a *Plate* behind the digits makes an LCD (choose dark digits).
  - **Hands**: a *Dial* color (optional), the *Dial numbers* (none, 12, 3, 6, 9, or all), a *Date window at 3 o'clock*, and the color of the *Second hand*, shown with the seconds; the font is that of the numbers.
  - **Nixie tubes**: one glass tube per digit, the lit digit glows in the text color; the *Unlit digits* stay faintly visible behind (0 to 40 %), and a *Panel* can sit behind the tubes.
  - **Scope**: the time in the middle, a ring of 60 ticks that fills with the seconds (with the minutes when the seconds are hidden), a cross and four corner brackets; *Unlit ticks* and a *Background* of your choice.
  - **Settings shown**: Only the settings of the chosen style are shown; clocks with hands and scopes take more room: the block follows by itself.
  - **Drawn clocks**: *Neon sign*, *Dot matrix*, *Split flaps*, *Cockpit watch*, *Rings*, *Solar system*, *Heading tape*, *Rollers*, *Poster*, *Day and night* and *Mission*, chosen with the orange *Model* button. Each has its own fonts (font, style and spacing are hidden); choosing one sets its color and its *2nd color*. They follow 12 h / 24 h and *Show seconds*; *Solar system*, *Poster* and *Mission* write the date (*Date in the clock*, in the date format of the *System* tab); *Day and night* moves the sun between the *Sunrise and sunset* hours, and the moon the rest of the time. They move by themselves (*Animations*, *System* tab).
- **Date**: font, size, color, bold, letter spacing, text glow, day of the week shown or not; in *Layout*, *Alignment* and *Vertical text* (turned a quarter turn, read from bottom to top, or from top to bottom with *Flip*: the block follows by itself).
  - **Formats**: The 24-hour or 12-hour AM/PM format and the date format (DD/MM/YYYY, MM/DD/YYYY or YYYY-MM-DD) are in the *System* tab, the same for all profiles (at first start, those of the regional format of Windows).
  - **One block of each**: Their settings belong to their block: deleted, then added again with *+ Add a block*, they start with the original style. One clock and one date at most per overlay; both can be hidden or deleted.
- **Fonts**: every font list starts with the *CEKOverlay fonts* (15 free fonts shipped with the program, each written in its own font: Audiowide, Orbitron, Rajdhani, Teko, VT323…), then the *Windows fonts*. A font that is not installed on this PC (a profile or an overlay made on another PC) stays chosen, at the top of the list, and Windows draws a similar one. *Letter spacing* (style of a sensor, clock, date, text block) adds space between the letters, in % of the text size (negative: tighter); it follows the zoom of the block. *Title font*, in *Content* of a sensor block, under its title: the font of its title (*Sensor font* by default), bold or not, and its letter spacing. The fonts are shipped with their licenses (SIL Open Font License, Apache License).

#### Sensor blocks

- **Sensor blocks**:
  - **Title**: shown or not; *Above*, *In the frame*, *As a tab* (on a tab the color of the frame, hanging under its top edge), *On a slanted tab* (the same, wider at the top, with slanted sides), *On a pill* (on a rounded pill the color of the frame, set on its top edge) or *On the side* (written from bottom to top along the left edge, a thin line separates it from the sensors; its *Alignment*: left = at the bottom, centered by default, right = at the top; with or without a frame; *Flip*, under *Alignment*, makes it read from top to bottom); *In the frame* and the tabs and pill need a frame, and without a color of its own the title is dark on a light tab or pill, light on a dark one.
  - **Title text and font**: right under the title, its *Title text*, then its *Title font* (*Sensor font* by default), bold or not, its letter spacing, an *Icon* in front of it, drawn in its color, and its *Alignment* (*Like the lines* by default).
  - **Sensors**: *+ Add a sensor…* (the *Choose a sensor* window; the same favorite can be placed in several blocks: hover over it to see where it already is), add blank lines, *Remove* (the chosen lines, also with Delete; they leave this block only and stay favorites), reorder. A sensor block grows by one line when you add a sensor, and the blocks placed under it move down (see *Place of a block*). Deleting a sensor block keeps your favorites.
  - **List and *Sensors in block* window**: In *Content*, under the title, a short list shows its sensors with their live value; *✎ Add / edit the sensors…* (the orange button, or a double-click on the list) opens the **Sensors in block** window, beside the settings: it stays open and follows the block chosen on the plan (*Close* or Esc closes it).
  - **Table**: in this window, a table lists its sensors, one column per setting: *Icon* (*+* without an icon) puts one of the 14 icons (processor, graphics card, memory, disk, network, fan, temperature, power, frames per second, frequency, motherboard, drop, clock, voltage) in front of the name, in its color, even when the name is hidden; *Name shown* shows or hides the name on the overlay; *Name in this block* (empty: the favorite's name, in gray; a name of this block only is in pale yellow), *Dec.* (*Auto*: one decimal, even above 1000, so that the values and units of a block line up; or 0 to 3) and *Unit* (the unit of the source, translated into your language, shown or not). Under the table, *+ Add a sensor…*, *+ Slot*, *+ Blank line* and *Remove*. **Drag a row** (by its *Sensor* column) to move it up or down in the block; several chosen rows move together. Choose several rows (Ctrl, Shift) to change their decimals or boxes at once.
  - **Alert**: under the table, *Alert of … in this block*, *Blinks past the thresholds* with its two thresholds (*Warning from*, *Critical from*): past the warning, the icon, the name and the value of the sensor blink in their colors (half a second on, half a second off); past the critical threshold, they blink in red. With several lines selected, it applies to all of them.
  - **Direction of the thresholds**: their order gives it, for the alert as for *Color by threshold* (gauges, linear gauges, graphs). Warning below critical (70, 90: temperature, load): orange, then red, when the value rises. Warning above critical (50, 30: life of an SSD, free space): when it falls. A line under the thresholds says which.
  - **Style**: The selected row also gets its style below (*Style of … in this block*).
- **Slots** (a place kept for a sensor, still empty): in a sensor block, *+ Slot* (next to *+ Add a sensor…*) adds one; type its label in the *Name in this block* column (30 characters at most, for example “GPU memory temperature”) and choose under the table what it is *Expected* (temperature, usage, frequency, power, voltage, fan, FPS, memory, rate or other: it gives the unit). A gauge, a linear gauge or a graph set to *⌖ to choose* is a slot too (label and expected kind under the sensor). A slot is a teal line in italics, *⌖ To choose (kind)*; the block has ⌖ in the list, and *⚠ N blocks to review ▾* in the *Overlay* card lists it (a click selects it). **To fill it**: double-click on it (or *Choose the sensor…* in its right-click menu): the *Choose a sensor* window starts with *⌖ Suggestions* (the sensors of the expected kind, those whose name looks like the label first); the chosen sensor becomes a favorite, and the label stays its name in the block. Right-click on a sensor line: *Empty (keep a slot)* turns it back into a slot with the same name and style. Unchecking a placed favorite (*Sensors* tab) also leaves a slot in each of its places, so the layout stays. On the overlay, an empty slot shows nothing.
- **Rows** (*Layout* part of a sensor block, at the end of *Content*): where the lines of sensors go in the width of the block. *On the left* (default), *In the center*, *On the right*: the values follow the longest name of the block, name, value and unit stay in aligned columns, and the whole group is placed on the left, in the center or on the right of the block; the title follows (above the block or in its frame). *Spread out*: the names on the left, the values against the right edge of the block, the title on the left. Everything is placed inside the block as it is drawn on the plan (the yellow corner marks), unit shown or not: a value can thus be lined up exactly with a background. **Vertical position** (under *Rows*): *Top* (default), *Middle*, *Bottom*, or *Evenly spaced* over the whole height (one line alone: in the middle). A value that becomes too wide for the block (1000 and more, for example) shrinks with its name and its unit just enough to fit, and takes back its size when the number gets shorter. A sensor block always shows one sensor per line; for a horizontal strip, put several one-sensor blocks side by side. A small gap is always kept on the right of a sensor block, so that its last unit never touches the next block.

#### Text and image

- **Text block**: any text of your own, on several lines, in a block like the others (frame and background in the *Frame and background* tab). In *Content*: the text, the font (*Sensor font* goes back to the font of the sensors), the size, the color, bold and italic, the letter spacing, *Wrap long lines*; in *Layout*, the horizontal and vertical alignment, and *Vertical text* (turned a quarter turn, read from bottom to top; each line stays whole; *Flip*: read from top to bottom; the alignment keeps its meaning on screen: *Right* puts the text against the right edge). The size follows the zoom of the block, like the sensors. Without *Wrap long lines*, it is a block with a zoom: it always takes the size of its text (see *On the plan*). With *Wrap long lines*, when it no longer fits (you changed its text or its font, the font of the sensors changed, or the profile was loaded), the block grows on its own (the blocks below move down); it never shrinks on its own. Made smaller by hand, it keeps that height, with the ⚠ in the list, until you change its text, its font, its size, bold, italic, *Wrap long lines*, *Vertical text* or the font of the sensors (changing its color or alignment keeps it as it is). 2000 characters at most per block (beyond that, the rest is cut and a note says so under the text). 24 text blocks at most per overlay.
- **Image block**: shows an image, yours or a built-in background, chosen in *Frame and background*, with its fit, zoom and position (*Choose an image…* in *Content* opens the window of backgrounds). Without an image it keeps a free area on the plan (invisible with the default style). With *Center (original size)*, the block takes the size of its image (its pixels).

#### Place, lock, copy, align

- **Place of a block**: a block goes exactly where you drop it, even over other blocks. With *Show grid* checked, dragging, the arrows and the yellow size square put it on the lines of the grid (its spacing in pixels is next to the box, 10 px at first; when the plan is zoomed far out, the lines shown and followed are every 2nd or 4th one); unchecked, they move it to the pixel. **Alt + drag** or **Alt + arrows** always place it to the pixel. *X* and *Y* under the plan set the place of the selected block in pixels, from the corner of the overlay like the background image (its size in pixels is in their tooltip; grayed out with several blocks selected or for a locked block); like dragging, they stop at the edge of the plan; typed values move no other block. Its size comes from its handles on the plan. *▲ Front* / *▼ Back* in the tool column: *Back* puts the block under the other blocks (a background, a decoration; an image block is in the background when it is added), *Front* over them (a logo, a label); between two blocks on the same level, the lower one in the list is in front (right-click: *Bring to front*, *Send to back*). **When a block grows** (a sensor added, *Fit*, a longer text), the blocks placed under it, across its width, move down as much; a block that gets shorter moves nobody, and a locked block is never pushed. Changing the zoom or the font of a block with a zoom pushes nobody. A hidden block leaves its place empty. To line blocks up, select them and use *Align ▾* or *Distribute ▾*. A click on the plan selects the block on top: a block hidden behind is reached through the list or Tab. Every block counts in the size of the overlay.
- **Locking a block**: *🔒 Lock* in the tool column, the padlock of its line in the list, its right-click menu or Ctrl + L (right-click in the list: *Lock all the blocks*, *Unlock all the blocks*). A locked block shows a sky-blue padlock in the list. It can no longer be dragged, resized, moved with the arrows, fitted to its content, aligned or deleted, and its *Place* is grayed out; dragging from it draws a selection rectangle. Its content and its style can still be changed, it can be hidden, duplicated (the copy is not locked) and moved in the list, and it can be the reference block of *Align*. With several blocks selected, the locked ones stay in place and the others move or are deleted; a message at the bottom of the plan says so. A locked block is never pushed either (a block above it that grows passes over it). Not to be confused with the padlock of the window (*Lock the overlay position and size*), which holds the whole overlay.
- **Copying a style**: *🎨 Style ▾* in the tool column, the right-click menu, or Ctrl + Shift + C to copy the style of the selected block, then on other blocks: *Paste the frame and background* (Ctrl + Shift + V, any block: frame, background, title placement and color, background image) or *Paste the whole look* (between blocks of the same type only: in addition, the fonts and colors of the sensors line by line — the first line takes the style of the first copied line, the extra lines that of the last one —, the display of a sensor block, the model, colors and options of a gauge, a graph or a linear gauge, the font of a text, the clock or the date). Never copied: the sensor, the title, the text, the place, the bounds and the thresholds values. The image of an image block is its content: it is neither copied nor replaced. The copied style stays until the program is closed, from one overlay or profile to another; with several blocks selected, it goes on all of them (one *Undo* removes it).
- **Align and distribute** (several blocks selected, tool column or right-click): *Align ▾* lines the selected blocks up on the **reference block**, drawn with thicker yellow corner marks (the main block: click one of the selected blocks, without Ctrl, to make it the reference): left edges, centers one above the other, right edges, top edges, middles side by side, bottom edges; under a line, *Same width*, *Same height*, *Same size* give them its size (a block with a zoom gets the zoom that gives it that width or height; it does not stretch, so *Same size* is grayed out for it). *Distribute ▾* (3 blocks or more) puts the same gap between them, from left to right or from top to bottom; the two end blocks stay in place. The blocks go exactly there; nothing else moves. A choice is grayed out when it would change nothing or when a block would leave the plan (the reason is in its tooltip). One *Undo* puts everything back. An enlarged block gets empty space; a shrunk one may show the ⚠ in the list.

---

### Gauges

*A gauge block shows one sensor (or two) as a dial, a ring or a drawing.*

- Up to 24 gauges, each one a block (*+ Add a block ▾ > Gauge*), refreshed 4 times per second.
- **Content**: sensor (click it: the *Choose a sensor* window), **model** (arc, half circle, ring, dial with needle, bar, number only, full dial, fan, brush, level or tape: *Brush*, an arc painted with a brush; *Level*, a circle that fills up with a wavy liquid, the value staying readable on it; *Tape*, a graduated scale that scrolls under a fixed mark). The *Model* lists are in alphabetical order, the two-sensor models at the end.
  - **Settings**: name in this block (empty: the favorite's name), unit shown or not, decimals (*Auto*: one decimal, none from 10), colors of the gauge, of the value and of the **units** (*Units*: also the scale marks, min / max; *Default*: the unit color of the default style of the sensors, or the drawn model's own color; a few models write the value and its unit as one text, in the value color), min and max (*Automatic*: from 0 to a round value above the highest value seen since start, 212 → 250), *Min / max* shown or not (written at the ends of the gauge, without “.0” for a whole number; number only: the lowest and highest values seen since start), *Color by threshold* (orange, then red).
  - **Size**: the zoom of its block (corner handle on the plan: 100 % = about 240 px across, up to 400 %).
  - *Ring* (arc, half circle, ring, bar): *Segments* (with *Color by threshold*, each segment takes the color of its own place; when the lower value is the worse, all take the color of the value), *Ticks* and *Thickness* (thin, normal or thick).
  - *Gradient*: along the gauge, from its color to a second color (also for the fan).
  - *Full dial*: a metal bezel, a *Face* of your color (dark or ivory), numbered ticks and a needle, with *Orange and red zones* taken from the thresholds.
  - *Fan*: a half disc of blades that light up from left to right.
- **Drawn models**: *Neon tube*, *Reactor*, *Altimeter*, *Glitch*, *Circular equalizer*, *Turbine*, *Armor*, *Power reserve*, *CRT screen* and *Circuit board*. Choosing one sets its color and its *2nd color* (you can change them afterwards); the thresholds still turn it orange, then red. *Neon tube*, *Reactor*, *Glitch*, *Circular equalizer*, *Turbine*, *CRT screen* and *Circuit board* move by themselves (*Animations*, *System* tab); the *Altimeter* and the *Power reserve* take the color of their face from the *Dial* row (*Face*).
- **Model** (an orange button with the name of the chosen model, also for graphs, linear gauges, clocks and frames): every model as a thumbnail, drawn with the block's settings; hover an animated model to see it move; a click chooses it. With the keyboard: the arrows move from one model to the next, Enter or Space chooses, Esc closes.
- **Two sensors** (models marked “2 sensors”, an orange “2” on their thumbnail: two needles, concentric rings, face to face, top and bottom, needle and counter, level and ring, crossed needles): one gauge shows two sensors; *Level and ring* moves by itself.
  - In *Content*, the *Sensor* part becomes *Sensor 1*, and a *Sensor 2* part comes last, with the same lines: *Sensor* (a favorite, chosen like the first; its place stays empty when it is no longer a favorite), *Name* (empty: the favorite's name), *Unit* and *Decimals*, *Colors* (each sensor keeps its color, the gauge color for the first, its numbers their *Value* color and its unit its *Units* color) and *Min / max* (the scale of sensor 1 by default; unchecked, sensor 2 has its own: automatic, or its Min / max). *Show* is in the *Model* part: it applies to the whole drawing. Graphs and linear gauges with two sensors draw the *Title text* above, like a one-sensor model.
  - With two sensors, *Title text* is only the title of the block (empty: no title), and the name of sensor 1 is on its own *Name* line; with one sensor, *Title text* is the name of the sensor. Going from one to two sensors, the title keeps what it showed; then the two texts are independent, and both are kept when you change the model.
  - The block's thresholds (orange, red) apply to sensor 1 only.
- **Several gauges side by side**: place their blocks next to each other on the plan; each gauge keeps its own size and style.

---

### Linear gauges

*A linear gauge shows one sensor (or two) as a bar.*

- Up to 24 linear gauges, each one a block (*+ Add a block ▾ > Linear gauge*), **horizontal or vertical**.
- **Models**: *Bar*, *Segments* (lit like LEDs), *Gradient* (your color, then orange, then red), *Thermometer*, *Ruler* (graduations and a cursor) and *Slim + marker*.
- **Content**: sensor, model, orientation, title, value and min / max shown or not, name in this block, unit shown or not, decimals, colors of the gauge, of the title, of the value and of the units (as for a gauge), min and max (*Automatic*, as for a gauge), *Color by threshold*. The colors you choose are always used: only *Color by threshold* (never checked by itself) turns the gauge orange, then red.
- After changing the orientation, give the block a matching shape on the plan (*⤢ Fit*).
- **Two sensors** (models marked “2 sensors”): *Twin bars*, *Mirrored bars* (from the center), *Bar and marker*, *Bar in a bar* and *Twin thermometers*, always drawn across; *Sensor 2* with its name, unit, decimals, colors (the color of its value too) and scale, as for a gauge (*Gauges*).

---

### Graphs

*A graph shows the curve of one sensor (or two) over time.*

- Up to 24 graphs, each one a block (*+ Add a block ▾ > Graph*): the curve of one sensor over the last 30 s, 1, 2, 5 or 10 minutes, drawn across the whole block.
- **Models**: *Line*, *Area* (filled, translucent), *Bars*, *Steps*, *Minimal* (no grid, current value on the right) and *Thresholds* (orange, then red, with the threshold lines).
- **Drawn models**: *Neon*, *Oscilloscope*, *Monitor*, *Polar radar*, *Equalizer*, *Mirror*, *Terminal*, *HUD tape*, *Tactical*, *Hologram*, *Constellation*, *Candles*, *Relief*, *Comet* and *Variometer*. Choosing one sets its color, and its *2nd color* for *Equalizer*, *Candles* and *Variometer* (you can change them afterwards). *Monitor*, *Polar radar*, *Terminal*, *Hologram*, *Constellation* and *Comet* move by themselves (*Animations*, *System* tab).
- **Content**: sensor, model, duration shown, title, current value, grid and min / max shown or not, name in this block, unit shown or not, decimals, colors of the curve, of the title, of the value and of the units (as for a gauge), min and max (*Automatic*: they follow the values shown) and *Color by threshold*. *Marker*: *Line at* draws a dashed line across the graph at the value of your choice, written at its end. A drawn model, *Minimal* and the 2-sensor models draw their own marks: *Min / max* and *Marker* (and *Grid* for a drawn model and *Minimal*) are grayed out.
- The sensor sources keep no history: the curve starts when the overlay is started. Up to 10 minutes are kept for your favorites and the sensors of the graphs, so a new graph of a favorite already has its curve.
- **Two sensors** (models marked “2 sensors”): *Two curves*, *Two scales* (one on each side), *Mirror* (one up, the other down), *Stacked areas* (the second on top of the first), *Gap* (the area between the curves, and the gap written) and *Scatter* (one sensor across, the other up); *Sensor 2* with its name, unit, decimals, colors (the color of its value too) and scale, as for a gauge (*Gauges*); *Stacked areas* and *Gap* draw both sensors on one scale (the scale of sensor 2 is grayed out).

---

### Schedule

Changes the overlay shown at set times, for example a gaming overlay at 20:00 and the everyday one at 08:00 on weekdays (at least 2 overlays in the profile). Each profile has its own alarms.

- **An alarm**: *On* (unchecked, it is kept but does nothing), the **time** (24 h; the arrows and the mouse wheel on the minutes go on to the next hour, 12:59 → 13:00), the **days** (click a letter to check or uncheck it; with no day, the line says *no day* and the alarm never plays) and the **overlay shown**. **+ Add an alarm** adds one at the next full hour, every day, to another overlay than the one shown (48 alarms at most per profile); **Delete** removes it.
- **What happens**: at the set time, the overlay is shown at its own place and size, on its own screen. An alarm missed while the PC was off or asleep, or CEKOverlay closed, is caught up at launch or on waking (the last one that has passed). An alarm that has already passed when you create or change the alarms is not played.
- **By hand**: if you show another overlay yourself, your choice stays until the next alarm. While the settings window is open, an alarm waits for it to close.
- **Next alarm**: shown at the top of the tab, and in the tooltip of the CEKOverlay icon in the notification area.
- Deleting an overlay deletes its alarms (the confirmation says how many).

---

### Profiles

Save several complete setups (sensors, and overlays: blocks, styles, clock, date, background, size and position) and switch between them. The table shows how many overlays each profile has. Each profile is a file `cekoverlay_profil_<name>.json` next to `cekoverlay_config.json`, with an optional note. Double-click a profile to activate it, edit its note or rename it. Language, formats of numbers, date and time, sensor sources, lock, overlay above other windows, the keyboard shortcuts and Windows startup are shared by all profiles. The first time, your current settings become the *Default* profile. Changes are saved into the active profile. A deleted profile goes to the Recycle Bin when its disk has one.

**Export…** saves the selected profile in one `.cekprofile` file, with all its overlays and their images (backgrounds and blocks) (for a backup, another PC, or to share a layout). **Import…** adds a profile from such a file, under a name you choose; your other profiles are not changed. Sensors that do not exist on the other PC show “—” until you choose yours.

---

### System

The tab is in parts: *Language and formats*, *Sensor sources*, *Startup*, *Performance*, *Shortcuts*.

Language (at first start, the language of Windows if CEKOverlay has it, otherwise English), **number format** (common to all profiles: *Decimal separator* point, the default in every language, or comma; *Thousands separator* space or none; the example line below shows the result), **time format** (24-hour or 12-hour AM/PM) and **date format** (DD/MM/YYYY, MM/DD/YYYY or YYYY-MM-DD), common to all profiles (at first start, those of the regional format of Windows: MM/DD/YYYY and 12-hour in the United States, for example), start with Windows and its delay (5 to 60 s, 5 s by default; CEKOverlay then appears in the *Startup* tab of the Task Manager, where it can also be disabled: the box is then unchecked; if it launches another copy of CEKOverlay, an orange line says so, and only the box can make it start this copy), and the **show / hide shortcut** (*Hide / show the overlay*): click the field, press the keys (Ctrl, Alt or Win with a letter, a digit or a function key; or F1 to F24 alone); the small cross removes it. The text below says whether it is active, or already used by Windows or another application. The **Next overlay** shortcut (*Next overlay*) works the same way: it shows the next overlay of the profile.

**Animations** (*Performance*, common to all profiles): checked, the animated models move; unchecked, each shows a still picture and costs nothing. The animations use at most about 10 % of one processor core: beyond that, they slow down on their own (from 15 down to 2 pictures per second), and nothing is drawn while the overlay is hidden.

**Sensor sources**: check the sources to read. At first start, only Windows is checked (it works on every PC, and a few of its sensors are already favorites, shown in the *Example* block) and the settings open on this tab: check the others you have (HWiNFO and LibreHardwareMonitor must be installed and running). Next to each one: its state, its number of sensors, how many of your favorites come from it and how many are shown on the overlay. **A source you uncheck** is one you do not use: its sensors leave the list, and those shown on the overlay show **OFF** in dim red (also in gauges, linear gauges and graphs), without any warning. **A checked source that does not answer** (HWiNFO or LibreHardwareMonitor closed…) shows a warning on the overlay, and its sensors show “—” in gray.

---

## Files

- `cekoverlay_config.json`: general settings, stored next to the program (or in `%APPDATA%\\CEKOverlay` if that folder is read-only: settings found next to the program are then copied there once).
- `cekoverlay_profil_<name>.json`: one file per profile.
- `%APPDATA%\\CEKOverlay\\images`: copies of your background images, shared by every copy of CEKOverlay on this PC. An image that no copy uses any more goes to the Recycle Bin after a day (one `installation_….json` file per copy lists the images it uses).
- `cekoverlay.log`: errors and diagnostics.

---

## Troubleshooting

- **“Windows protected your PC” when starting the program** (first launch, or a new version): CEKOverlay is not digitally signed, so Windows does not know its publisher. Click *More info*, then *Run anyway*; Windows does not ask again for this version. An antivirus may also put it in quarantine by mistake (a known false alarm with programs built this way): restore it from the antivirus and allow it.
- **“HWiNFO not detected”**: start HWiNFO and enable *Shared Memory Support*.
- **A line shows “—”**: the sensor is no longer available (its source does not answer, or the sensor is gone). If the source answers and the sensor has changed (other hardware, other version of the source), check the new sensor in the *Sensors* tab and choose it instead of the old one in its block.
- **A value shows OFF**: its source is unchecked (*System* tab). Check it again to read it.
- **Removing a favorite used by a gauge, a graph or a linear gauge**: after confirming, that block shows *⌖ to choose*; in the other overlays of the profile, when they are shown.
- **A checked sensor is not on the overlay**: checking only makes it a favorite; place it in a block with *+ Add a sensor…* (*Overlay* tab). Hover over it in the *Sensors* tab to see where it is placed.
- **The icon is not next to the Windows clock**: Windows 11 hides new icons. Open Windows *Settings > Personalization > Taskbar > Other system tray icons* and turn *CEKOverlay* on.
- **Overlay off-screen** (screen unplugged, profile from another PC): when it is mostly outside the screens, or larger than its screen, it is brought back at startup into the screen that shows most of it, without changing its size (the red line of *Window and background* says when it goes past the screen). Its chosen place is kept: when the screen comes back, the overlay returns there by itself. You can also use *Bring back to the main screen* from the icon next to the Windows clock.
- **“Profile could not be read” at startup**: another program (antivirus, backup, sync) was holding the profile file. The overlay starts with default settings and never writes them into a profile. It reads your profile again by itself as soon as it is released (for 30 seconds); otherwise, activate it again in the Profiles tab, or close CEKOverlay and start it again.
- **“Your profile … could not be read: its file is damaged” at startup**: the profile file can no longer be read (cut short, edited by hand). CEKOverlay opens another profile and leaves the damaged file as it is. Its name stays taken: no new, copied or imported profile can replace that file.
- **“General settings could not be read” at startup**: same cause for `cekoverlay_config.json` (language, sources, shortcut…). CEKOverlay uses default general settings and does not write this file until it is closed: start it again in a moment. A damaged file is copied aside (`.illisible-…`) and the settings open on the *System* tab, to check the sensor sources again.
- **Typing a decimal number**: in number fields (thresholds, positions), the point and the comma are both accepted, whatever the decimal separator chosen.
- **Cannot move the overlay**: make sure the padlock is open.
- **Settings window does not open**: check `cekoverlay.log`.
- **“CEKOverlay could not start”**: the details of the error are in `cekoverlay.log` (the message gives its path).
""",
    "fr": """
## De quoi s'agit-il ?

Un petit overlay au-dessus des autres fenêtres, qui affiche en direct les capteurs du PC (températures, charges, fréquences, FPS, réseau…) lus depuis **HWiNFO**, **LibreHardwareMonitor** ou **Windows** lui-même. Il est composé de blocs que vous placez sur un plan : boutons, horloge, date, jauges, jauges linéaires, graphiques, blocs de capteurs (GPU, CPU…), blocs de texte et blocs image.

---

## Prérequis

1. Pour les températures, vitesses des ventilateurs et tensions, **HWiNFO** (64 bits) doit être lancé, avec ses capteurs actifs (fenêtre Capteurs) ; LibreHardwareMonitor peut le remplacer (voir plus bas), et quelques capteurs sont lus dans Windows sans l'un ni l'autre.
2. Dans les réglages de HWiNFO, cocher **Shared Memory Support** (mémoire partagée). L'overlay lit les valeurs grâce à cette fonction.
3. Avec la version **gratuite** de HWiNFO, la mémoire partagée se désactive d'elle-même après **12 heures** et doit être réactivée à la main. HWiNFO Pro n'a pas cette limite.

**Alerte des sources** : si une source dont des capteurs sont affichés ne répond plus (HWiNFO fermé, LibreHardwareMonitor fermé…), un bandeau orange s'affiche par-dessus les blocs, avec une ligne par source absente : au bout d'environ 6 s pour HWiNFO (3 de ses intervalles de mise à jour, au moins 6 s), de 2 à 3 s pour LibreHardwareMonitor. Les valeurs de ses capteurs passent à « — » en gris. Le bandeau reste jusqu'au retour de la source ; *Système…* ouvre l'onglet *Système* (où chaque source montre son état). Cliquer sur **×**, ou ouvrir l'onglet *Système*, le réduit en un petit badge **⚠** dans le coin en bas à gauche (« ⚠ 2 » pour deux alertes) : survolez-le pour lire le détail, cliquez dessus pour ouvrir l'onglet *Système*. Si une autre source tombe à son tour, le bandeau complet revient ; tout disparaît de lui-même quand les sources répondent à nouveau. Sur un overlay étroit, le bandeau prend des textes courts (« ⚠ HWiNFO absent »), le texte complet étant dans l'infobulle. Le même bandeau dit quand les **réglages n'ont pas pu être enregistrés** (disque plein, dossier protégé…) : ce que vous changez alors serait perdu à la fermeture de CEKOverlay ; il s'en va au prochain enregistrement réussi.

**Capteurs de Windows** : même sans HWiNFO, l'overlay lit quelques capteurs dans Windows lui-même (compteurs de performance) : charge du processeur (totale et par cœur), mémoire, espace libre des lecteurs, débits des disques et du réseau, charge du GPU et mémoire vidéo. Windows ne donne ni températures, ni vitesses des ventilateurs, ni tensions : pour cela, il faut HWiNFO ou LibreHardwareMonitor. La colonne *Source* de l'onglet *Capteurs* montre d'où vient chaque capteur ; un même capteur lu par plusieurs sources apparaît sur plusieurs lignes.

**LibreHardwareMonitor** (gratuit, portable) peut être une troisième source : lancez-le en administrateur (il installe son pilote PawnIO la première fois), puis dans ses options activez *Remote Web Server → Run* (port 8085 ; adresse d'écoute 127.0.0.1 conseillée, pour que les capteurs ne soient pas visibles sur le réseau). Ses capteurs apparaissent avec la source *LHM* ; ses débits sont toujours donnés en Ko/s pour le réseau et en Mo/s pour les disques et le bus du GPU. L'onglet *Système* active ou désactive chaque source, règle le port de LibreHardwareMonitor et montre l'état de chaque source.

---

## Utilisation de l'overlay

- **Ouvrir les réglages**, de trois façons :
  - la **roue crantée** du bloc *Boutons* ;
  - un **clic droit sur l'overlay** : *Réglages…*, *Verrouiller la position et la taille de l'overlay* ; *Défaire* et *Refaire* (ceux des réglages quand ils sont ouverts ; sinon les déplacements, zooms et tailles faits à la souris sur l'overlay, 20 étapes) ; *Profil* (choisir un autre profil), *Overlay* (afficher un autre overlay du profil, ou *Overlay suivant*) ; *Ajuster la fenêtre au contenu*, *Masquer l'overlay* ; *Quitter* ;
  - l'**icône CEKOverlay près de l'horloge Windows** : le même menu, sans *Ajuster la fenêtre au contenu* et avec *Ramener sur l'écran principal*. Un double-clic sur l'icône ouvre les réglages.
- **Bouton Profils** : choisir un autre profil dans une liste. Il est désactivé tant que la fenêtre des réglages est ouverte (la ligne *Profil* des menus aussi ; survolez-la pour savoir pourquoi).
- **Cadenas** : verrouille ou déverrouille la position et la taille. Fermé et orange, l'overlay est verrouillé. C'est le même réglage que *Verrouiller la position et la taille de l'overlay* dans *Fenêtre et fond de l'overlay* (onglet *Overlay*) et dans le menu du clic droit.
- **Déplacer, agrandir** : glisser l'overlay avec le bouton gauche de la souris pour le déplacer. Son coin en bas à droite (trois petits traits au survol) zoome tout l'overlay, ses bords droit et bas lui donnent de la place : les mêmes poignées que son cadre sur le plan.
- Verrouillé, l'overlay ne peut plus être déplacé.
- **Overlay masqué** (*Masquer l'overlay*) : le réafficher avec l'icône près de l'horloge Windows, ou avec votre raccourci clavier (onglet *Système*). Il est de nouveau affiché au prochain démarrage.
- **Raccourcis clavier** (onglet *Système*) : une combinaison de touches, par exemple Ctrl + Alt + H, masque ou affiche l'overlay depuis n'importe quelle application, même dans un jeu ; une autre, *Overlay suivant* (par exemple Ctrl + Alt + O), affiche l'overlay suivant du profil.
- **Relancer CEKOverlay** pendant qu'il tourne réaffiche l'overlay au lieu d'en ouvrir un second. `CEKOverlay.exe --quit` ferme proprement l'overlay qui tourne (réglages enregistrés), par exemple depuis un script.

---

## La fenêtre des réglages

- Chaque changement est **appliqué et enregistré tout de suite** (texte et curseurs après une courte pause). **↶ Défaire** et **↷ Refaire** (Ctrl + Z, Ctrl + Y) reculent et avancent dans vos 50 derniers changements. Ils sont toujours en bas de la fenêtre, et en tête des menus du clic droit du plan, de la liste des blocs et de l'overlay. **Tout défaire** revient aux réglages qu'il y avait à l'ouverture de la fenêtre (on peut le défaire à son tour). **OK**, la croix de fermeture et Échap ferment la fenêtre en gardant les changements. Changer de profil ou d'overlay démarre un nouvel historique.
- Les fenêtres gardent toujours le thème sombre de CEKOverlay, quel que soit le thème de Windows (clair ou sombre).
- Onglet **Aide** : un *Sommaire* à gauche (un clic amène une partie en haut ; il suit la lecture) et un champ de recherche en haut : chaque endroit trouvé est surligné, le compteur dit où vous en êtes (*1 / 5*), **↑ / ↓** ou **Entrée / Maj + Entrée** passent au suivant ou au précédent ; ni les majuscules ni les accents ne comptent.
- La **molette** de la souris ne change une liste, un nombre ou un curseur qu'après un clic dessus ; sinon elle fait défiler la page, pour qu'un réglage ne change pas par mégarde.
- L'onglet et le bloc actifs sont en **jaune pâle**.
- Sur un petit écran, la fenêtre des réglages s'ouvre sur votre plus grand écran.
- La fenêtre des réglages s'ouvre d'abord à côté de l'overlay ; si vous la déplacez, elle se rouvre là où vous l'avez laissée, jusqu'au redémarrage de CEKOverlay.
- Comme toute fenêtre Windows, elle peut être **réduite** ou **agrandie** (boutons en haut à droite) ; elle apparaît dans la barre des tâches avec le logo de CEKOverlay.

---

### Capteurs

*Tous les capteurs que lisent vos sources, à cocher comme favoris : seuls les favoris se placent dans les blocs.*

- **Favoris** : cochez vos capteurs **favoris** : ils viennent en tête quand vous choisissez un capteur pour un bloc (un capteur choisi dans *Tous les capteurs* devient un favori). Cocher un capteur ne l'affiche pas encore : placez-le dans un ou plusieurs blocs, dans l'onglet *Overlay*. Décocher un favori placé dans des blocs demande une confirmation, puis laisse à sa place un emplacement vide (⌖) dans ces blocs. Un capteur que vous décochez reste dans la liste jusqu'au prochain changement de filtre : vous pouvez donc le recocher.
- **Sources** : les sources de capteurs s'activent ou se coupent dans l'onglet *Système* (les favoris d'une source décochée affichent OFF ; sans aucune source cochée, une ligne au-dessus de la liste y mène).
- **La liste** : les colonnes *Favori*, *Capteur*, *Source*, *Nom personnalisé* et *Valeur en direct* (avec l'unité de la source, traduite dans votre langue ; elle suit l'overlay chaque seconde). Tirez la barre entre la liste et l'explication pour élargir la liste (la largeur en plus va aux colonnes *Capteur* et *Nom personnalisé*, et elle est retenue) ; un double-clic dessus revient à la largeur automatique. **Glissez une ligne** vers le haut ou le bas pour changer l'ordre de vos favoris : ils gardent cet ordre dans le profil.
- **Trouver un capteur** : cliquez sur le titre de la colonne *Favori*, *Capteur*, *Source* ou *Nom personnalisé* (entonnoir) : favoris ou non favoris uniquement, une partie du nom (ou tapez-le simplement dans la liste), sources à montrer, noms personnalisés ou noms d'origine uniquement. Une colonne filtrée a un entonnoir sarcelle, et une ligne à droite de la liste, sous l'explication, dit combien de capteurs sont affichés, avec le bouton **✕ Effacer les filtres**. Les filtres *Favori*, *Source* et *Nom personnalisé* sont gardés quand vous rouvrez les réglages.
- **Renommer** : 30 caractères au plus ; un nom personnalisé, différent du nom de la source, s'affiche en jaune pâle ; retapez le nom de la source, ou videz le champ, pour y revenir : un nom n'est jamais vide, un champ vidé reprend le nom de la source quand vous le quittez.
- **Où il est placé** : **survolez un capteur** pour le voir (blocs, jauge, graphique, jauge linéaire). Le nom, les décimales et l'unité affichés dans chaque bloc se règlent dans le bloc lui-même (onglet *Overlay*, *Contenu*). Leur police, leur taille et leurs couleurs se règlent aussi dans l'onglet *Overlay* : le style d'un capteur dans chaque bloc où il est placé, et le style par défaut (tous les capteurs sans style propre) par *Style par défaut ▾* dans un bloc.

---

### Overlay

*Tout ce que montre l'overlay : ses blocs, posés sur le plan, sa fenêtre et son fond.*

#### Les overlays du profil

- **Plusieurs overlays par profil** : un profil peut avoir plusieurs **overlays** (24 au plus), par exemple un pour les jeux et un pour le bureau ; un seul est affiché à la fois. Chacun a ses blocs, son fond, ses styles, sa place et sa taille ; les favoris (onglet *Capteurs*) sont communs à tous les overlays du profil.
  - **La carte Overlay** : l'overlay affiché (choisissez-en un autre pour l'afficher aussitôt, ses réglages remplacent ceux de l'onglet), le nombre d'overlays.
  - **Gérer ▾** : *Nouvel overlay…* (les boutons, l'horloge et la date, au style d'origine), *Dupliquer…* (une copie de l'overlay affiché), *Renommer…* (30 caractères au plus, comme le nom d'un profil).
  - *Exporter cet overlay…* (l'overlay affiché dans un fichier `.cekoverlay`, dans Documents par défaut : ses blocs, son fond, ses styles, ses images et les capteurs qu'il utilise, pour le garder ou le partager).
  - *Importer un overlay…* (ajoute au profil l'overlay d'un fichier `.cekoverlay` et l'affiche ; une fenêtre donne d'abord son nom, que vous pouvez changer, et ce que deviennent ses capteurs sur ce PC : lus ici, retrouvés sous le même nom et la même unité (repris d'office), ou introuvables, qui deviennent des emplacements à remplir sauf si vous décochez la case ; un fichier fait par une version plus récente de CEKOverlay est refusé, un profil entier s'importe dans l'onglet *Profils*).
  - *Supprimer* (après une confirmation ; une copie de l'overlay, un fichier `.cekoverlay`, part à la Corbeille ; le dernier overlay d'un profil ne se supprime pas).
  - **Changer d'overlay** : Afficher un autre overlay fait repartir l'historique (*Défaire* ne revient pas à l'autre overlay). Vous pouvez aussi en changer par le menu du clic droit (*Overlay*) et par le raccourci *Overlay suivant* (onglet *Système*), dans l'ordre de la liste.

#### L'onglet d'un coup d'œil

- De gauche à droite :
  - **Colonne de gauche (en deux parties)** : en haut, la carte *Overlay* porte ce qui agit sur l'overlay lui-même (son titre avec le nombre d'overlays, par exemple *2 / 24*, l'overlay affiché et *Gérer ▾*) ; sous *Blocs*, la liste des blocs (l'œil devant un bloc l'affiche ou le masque sur l'overlay d'un clic, un bloc masqué est en gris ; le cadenas après lui le verrouille ou le déverrouille ; un clic sur une ligne la choisit, le clic droit ouvre son menu ; l'œil et le cadenas ont chacun leur infobulle ; un nom trop long finit par « … », le nom entier est dans son infobulle), avec *+ Ajouter un bloc ▾* dessous.
  - **Colonne d'outils (ce que peuvent faire les blocs choisis)** : *Affiché* / *Masqué*, *⤢ Ajuster* (*↺ Zoom 100 %* pour un bloc à zoom), *🔒 Verrouiller*, *🎨 Style ▾*, *⧉ Dupliquer*, *🗑 Supprimer*, puis *▲ Premier plan* et *▼ Arrière-plan* (le niveau des blocs choisis, en bleu ; voir *Place d'un bloc*) (grisés quand aucun bloc n'est choisi ; avec plusieurs blocs choisis, aussi *Aligner ▾* et *Espacer ▾* ; le nom complet de chaque bouton est dans son infobulle).
  - **Plan de l'overlay** : avec le zoom, *X* / *Y* du bloc choisi, *▦ Afficher la grille*, *💬 Bulles d'aide* et *?* (ce qu'on peut faire sur le plan) dessous. Un overlay sans aucun bloc montre *+ Ajouter un bloc* au milieu du plan.
  - **À droite** : les réglages de ce qui est choisi, sous *🖥 Overlay ›* quand un bloc est choisi (un clic dessus revient à *Fenêtre et fond*).
  - **Poignées** : Une poignée entre la liste et le plan règle la largeur de la liste (double-clic : largeur habituelle), une autre entre le plan et les réglages partage la place entre eux (double-clic : réglages au plus étroit, comme à la première ouverture) ; les deux largeurs sont retenues.
  - *Défaire* / *Refaire* (Ctrl + Z / Ctrl + Y) sont communs avec les réglages.

#### Le plan

{{PLAN_KEYS}}

- **La vue du plan** : le plan s'ouvre cadré sur tout l'overlay (sa fenêtre et tous les blocs affichés, même ceux qui en dépassent), centré, et le reste quand sa taille change, jusqu'à ce que vous zoomiez ou fassiez défiler vous-même. Le zoom est en taille réelle : 100 % = les blocs aussi grands que sur l'overlay (de 25 % à 400 %) ; un clic sur le pourcentage revient à 100 %. Ctrl + molette zoome sur le plan (la molette, les ascenseurs ou le bouton du milieu de la souris déplacent alors la vue) ; *Cadrer l'overlay*, dans le menu du clic droit d'une zone vide du plan, le remontre en entier. *💬 Bulles d'aide* (sous le plan, à côté du *?*) : décochée, l'onglet Overlay ne montre aucune infobulle ; la recocher les fait toutes revenir. La zone plus claire au trait fin, marquée *overlay*, est la partie du plan que l'overlay affiche. *▦ Afficher la grille* (à droite du zoom, décochée par défaut) : décochée, le plan ne montre ni la grille ni le cadre de l'overlay, et ressemble à l'overlay à l'écran ; le choix est retenu. Le plan se modifie toujours de la même façon.
- **Sur le plan** : les blocs sont dessinés tels qu'ils sont sur l'overlay, en direct (valeurs et horloge suivent), sur une grille dont le pas, en pixels de l'overlay, se règle à côté de la case *Afficher la grille* (1 case = 1 ligne de capteur). Les places se comptent en cases : changer la police des capteurs déplace les blocs avec elle ; réglez-la avant de caler les blocs sur une image de fond.
  - **Choisir un bloc** : cliquez dessus pour le régler (Tab / Maj + Tab : bloc suivant / précédent). Un clic dans une zone vide choisit *Fenêtre et fond* ; un clic droit y ouvre un menu : *Fenêtre et fond…*, *Ajouter un bloc*, *Cadrer l'overlay* et, pour un overlay de taille fixe, *Voir tout le plan*. Un bloc montre quatre équerres autour de lui, à l'extérieur (rien n'est posé dessus : le plan est un vrai aperçu), quand la souris passe dessus, en jaune quand il est choisi.
  - **Déplacer, redimensionner** : glissez un bloc pour le déplacer ; il reste là où on le lâche, même par-dessus d'autres blocs (Échap pendant le glisser annule). Ses poignées sont juste à l'extérieur : le carré jaune de son coin en bas à droite, un petit trait au milieu de son bord droit pour un bloc qui a une largeur, et un au milieu de son bord du bas pour un bloc de capteurs (sa hauteur). Les flèches déplacent le bloc choisi jusqu'à la ligne suivante de la grille, ou d'un pixel quand la grille est cachée (Alt + flèches : toujours d'un pixel ; Maj + flèches : sa taille ou son zoom).
  - **Zoom d'un bloc** : l'horloge, la date, les boutons, une jauge, les blocs de capteurs et les blocs de texte grandissent ou rapetissent sans se déformer : la **poignée du coin** règle leur **zoom**, de 25 à 400 % (Maj + flèches : ± 5 % ; ± 1 % avec Alt). L'horloge, la date, les boutons, une jauge et un texte sans *Revenir à la ligne* prennent toujours la taille de leur contenu, et *↺ Zoom 100 %* (colonne d'outils ou clic droit) les remet à 100 %. Un bloc de capteurs et un texte avec *Revenir à la ligne* ont aussi une **largeur** : le trait au milieu de leur bord droit la change. Un bloc de capteurs garde la taille que vous lui donnez (le trait de son bord du bas règle sa hauteur) : *Lignes* et *Position verticale* ne font que placer ses lignes dedans, et *Ajuster* lui donne la taille de son contenu. Un graphique, une jauge linéaire et un bloc image n'ont pas de zoom : la poignée du coin change leur largeur et leur hauteur. **Plusieurs blocs** choisis (Ctrl + clic, un rectangle ou Ctrl + A) : une poignée jaune au coin du groupe les fait tous grandir ou rapetisser ensemble, leurs places aussi. Changer un zoom ne déplace aucun autre bloc : si le bloc recouvre alors un voisin, déplacez l'un des deux. À ne pas confondre avec le zoom de la vue du plan ou le *Zoom de l'image* d'une image de fond.
  - **Plusieurs blocs à la fois** : Ctrl + clic ajoute ou retire un bloc, un rectangle tracé depuis une zone vide du plan choisit les blocs qu'il touche, Ctrl + A les choisit tous ; glisser l'un d'eux les déplace tous ensemble, les flèches aussi.
  - **Clic droit** sur un bloc (ou sur la sélection) : masquer ou afficher sur l'overlay, ajuster à son contenu, dupliquer, verrouiller ou déverrouiller, copier et coller le style, mettre au premier plan ou à l'arrière-plan, supprimer (la touche Suppr supprime aussi) ; avec plusieurs blocs choisis, *Aligner ▸* et *Espacer ▸* aussi.
  - **Taille du contenu, alertes** : un double-clic (ou *⤢ Ajuster*, dans la colonne d'outils) donne à un bloc sans zoom la taille dont son contenu a besoin. Un ⚠ après son nom dans la liste signale un bloc trop petit pour son contenu ou qui dépasse le bord d'un overlay de taille fixe, et *⚠ N blocs à revoir ▾* (sous *Gérer ▾*) les liste, avec les blocs qui attendent un capteur : un clic sur l'un d'eux le choisit.
- **Blocs masqués** : en pointillés sur le plan, avec *(masqué)*. Sur l'overlay, leur place reste vide : aucun autre bloc ne bouge.

#### Le cadre de l'overlay

- **Le cadre de l'overlay** : la taille de l'overlay, la même sur le plan et sur le bureau. Quand aucun bloc n'est choisi, le plan dessine son bord en tirets avec trois poignées grises.
  - **Coin du cadre** : zoome tout l'overlay : tous les blocs (verrouillés et masqués compris), l'image de fond et la taille de la fenêtre grandissent ou rapetissent ensemble. Rien n'est gardé à part : le zoom passe aussitôt dans les blocs, donc le plan montre toujours exactement l'overlay. *Défaire* revient en arrière d'un coup.
  - **Bords droit et bas** : donnent de la place à l'overlay ; rien d'autre ne bouge ni ne grandit. L'overlay garde alors cette taille : un bloc qui dépasse le bord est coupé et reçoit le ⚠ dans la liste, et *Ajuster la fenêtre au contenu* est grisé dans le menu.
  - **L × H** (partie *Fenêtre* de *Fenêtre et fond de l'overlay*) : toujours la vraie taille de l'overlay ; y écrire une taille la fixe. *Cadre aux blocs* : l'overlay suit de nouveau ses blocs, avec la même marge (une demi-case) aux quatre côtés. *Cadre à l'image de fond* : il prend la taille de son image, posée dans le coin. Plus grand que son écran, une ligne rouge le dit : rien ne réduit l'overlay à son écran.
  - **Image de fond** : à sa copie, une image de plus de 2000 px est ramenée à 2000 px ; ensuite, elle n'est jamais réduite. Elle garde sa propre taille en pixels (multipliée par son *Zoom de l'image*), posée depuis le coin en haut à gauche de l'overlay. Quand *Fenêtre et fond de l'overlay* est affiché, cliquez sur l'image dans le plan, là où il n'y a pas de bloc : glissez-la pour la déplacer, tirez sa poignée jaune pour la zoomer. Pour choisir les blocs posés dessus sans l'attraper, clic droit sur le plan là où il n'y a pas de bloc : *Verrouiller l'image de fond*.
  - **Sous le plan** : *−* / *+* (zoom par petits pas, l'overlay restant au milieu de la vue ; maintenir le bouton pour continuer ; aussi Ctrl + molette, qui zoome autour de la souris et remet l'overlay au milieu dès qu'il tient dans la vue).
  - **Clic droit dans le vide** : *Cadrer l'overlay* (zoom sur les blocs : la vue à l'ouverture ; la toute première fois, le plan s'ouvre en taille réelle, 100 %, s'il y tient) et, avec un cadre, *Voir tout le plan* (le cadre et tous les blocs) ; avec une image de fond, *Verrouiller l'image de fond*.
  - **Gestes du plan** : Le *?* sous le plan liste ce qu'on peut faire sur le plan, une ligne par geste.

#### Fenêtre et fond

- **Fenêtre et fond de l'overlay** (affiché quand aucun bloc n'est choisi : un clic dans une zone vide du plan, *Fenêtre et fond…* dans son clic droit, ou *🖥 Overlay ›* au-dessus des réglages d'un bloc), sur une seule page en deux parties séparées par une ligne.
  - **Fenêtre** : *Overlay au-dessus des autres fenêtres*, *Verrouiller la position et la taille de l'overlay* et *Taille de l'overlay* (L × H). *Overlay au-dessus des autres fenêtres* et *Verrouiller la position et la taille de l'overlay* sont communs à tous les profils et à tous les overlays ; le reste appartient à cet overlay.
  - **Fond** : opacité du fond (de 0 à 100 % ; à 0 % le fond et la bordure sont invisibles), couleur du fond et image de fond. Le plan montre ce fond (couleur et image) derrière les blocs.
  - **Image de fond** : *🖼 Choisir une image…* ouvre la fenêtre *Image de fond* : *Mes images* — aucune image, l'image actuelle, ou *Parcourir…* pour une image à vous — et les 15 *fonds intégrés*, dessinés à leur taille native de 1920 × 1080, la même image que leur vignette ; *Aperçu :* montre le fond choisi ; *OK*, Échap ou la fermeture de la fenêtre l'appliquent, *Annuler* ne change rien, un double-clic choisit un fond et ferme la fenêtre ; l'image est copiée dans `%APPDATA%\\CEKOverlay\\images`.
  - **GIF animé** : un GIF animé (20 Mo et 2000 px au plus) reste animé, en fond de l'overlay ou d'un bloc : il se joue à son rythme, 15 images par seconde au plus, ralentit avec les modèles animés quand le programme prend trop de processeur, s'arrête quand l'overlay est masqué, et montre sa première image quand *Animations* est décochée (onglet Système) et sur l'écran USB sans ses animations. Les vignettes montrent sa première image. Un grand GIF coûte plus de processeur qu'un petit : quand les animations ralentissent pour rester sous 10 % d'un cœur, le GIF lui-même se joue plus lentement.
  - **Cadrage de l'image** : *Zoom de l'image* (25 à 400 %), *Position horizontale* et *Position verticale* pour le cadrer comme vous voulez (*↺ Remettre au coin* : 100 %, dans le coin de l'overlay), opacité et assombrissement ; enregistrés par overlay ; la taille d'image conseillée est affichée et mise à jour en direct.

#### La liste des blocs et les réglages communs

- **Choisir dans la liste** : comme sur le plan, un clic choisit un bloc, **Ctrl + clic** en ajoute ou en retire un, **Maj + clic** choisit une suite de blocs ; **Suppr** supprime les blocs choisis et **Ctrl + D** les duplique ; un clic droit sous les lignes ouvre le menu du vide du plan.
- **Ordre des blocs** : clic droit sur un bloc (plan ou liste) : *Mettre au premier plan* le pose devant tous les autres blocs, *Mettre à l'arrière-plan* derrière tous. L'ordre de la liste est l'ordre de Tab, et entre deux blocs du même niveau le plus bas dans la liste passe devant : glissez une ligne de la liste pour la déplacer. Un nouveau bloc va en fin de liste (il est posé sous les autres), un bloc dupliqué juste après l'original (il passe devant lui). *Défaire* remet l'ordre d'avant.
- **+ Ajouter un bloc ▾** (sous la liste des blocs) : bloc de capteurs, bloc image, bloc de texte, jauge, jauge linéaire ou graphique (24 blocs de chaque type au plus par overlay : au-delà, le choix est grisé), puis horloge, date et boutons (un de chaque par overlay : grisé quand l'overlay l'a déjà). Il est posé sous les autres à la taille de son contenu, sans rien déplacer, puis choisi (un éclair sarcelle le montre) avec son onglet *Contenu* ouvert. Une jauge, une jauge linéaire ou un graphique sans capteur est dessiné sur le plan avec *choisissez un capteur →*. **Ce qu'il faut choisir s'ouvre tout seul** : pour une jauge, une jauge linéaire ou un graphique, la fenêtre des modèles, puis *Choisir un capteur* (*Capteur 1*, puis *Capteur 2* pour un modèle à deux capteurs) ; pour un bloc de capteurs, *Choisir un capteur* (plusieurs d'un coup) ; pour un bloc image, la fenêtre des images. Fermer une fenêtre sans choisir s'arrête là : tout reste réglable dans le panneau.
- **Couleurs** : un bouton de couleur montre la couleur à gauche et son code à droite. Couleur d'une surface (cadre, fond, arc d'une jauge) : une pastille. Couleur d'un texte (titre, nom, valeur, unité, horloge, date, bloc de texte) : *Abc* écrit dans cette couleur sur le vrai fond du bloc (son fond s'il est affiché, sinon le fond de l'overlay), pour voir tout de suite s'il se lira. Quand ce qu'il colore est éteint (cadre ou fond décoché), le bouton est estompé mais ouvre quand même le choix de la couleur.
- **Dupliquer** (clic droit sur un bloc du plan, ou **Ctrl + D**) : recopie un bloc de capteurs, une jauge, une jauge linéaire, un graphique, un bloc de texte ou un bloc image, avec tout son contenu et son style, une case plus à droite et plus bas. Plusieurs blocs choisis sont dupliqués ensemble. Un titre reçoit « (copie) », puis « (copie 2) »… ; une jauge, un graphique ou une jauge linéaire dont le titre vient de son capteur le garde, pour qu'il suive le capteur que vous choisirez. Les boutons, l'horloge et la date n'existent qu'en un exemplaire : ils ne se dupliquent pas. *Défaire* retire les copies.
- **Tailles** : toutes les tailles viennent des blocs, de leur zoom et de leurs poignées sur le plan. À ne pas confondre avec le zoom du plan (Ctrl + molette, *−* / *+*), qui n'agrandit que le dessin du plan. La fenêtre de l'overlay suit ses blocs toute seule dès que le plan change ; *Ajuster la fenêtre au contenu* (clic droit sur l'overlay) la recolle au contenu.

#### Le panneau d'un bloc

- **À droite, le bloc choisi** (la barre entre le plan et le panneau règle sa largeur ; quand la fenêtre est trop étroite pour la liste, les outils, le plan et le panneau côte à côte, le panneau passe sous le plan) : son nom (un nom trop long finit par « … »), un bandeau orange quand le bloc est masqué sur l'overlay (un bloc masqué garde son contenu), puis deux onglets (le dernier choisi est retenu d'un bloc à l'autre) : *Contenu* et *Cadre et fond*. Dans la colonne d'outils, *⤢ Ajuster* donne au bloc la taille dont son contenu a besoin (un double-clic sur le bloc fait la même chose ; le bouton devient orange, *⚠ Ajuster*, quand le contenu ne tient plus dans le bloc) et *Affiché* (vert) / *Masqué* (gris) affiche ou masque les blocs choisis sur l'overlay. Avec plusieurs blocs choisis, le panneau et la colonne d'outils portent ce qu'ils peuvent faire ensemble : *Aligner ▾*, *Espacer ▾*, *Dupliquer*, *Affiché* / *Masqué* et *Supprimer*. Pour supprimer un bloc (n'importe lequel, les boutons, l'horloge et la date aussi) : clic droit dessus, ou la touche Suppr ; *Défaire* le remet. Les réglages se rouvrent sur le dernier onglet et le dernier bloc.
- **Onglet Contenu** : le titre (*Afficher le titre*, sa place et sa couleur, puis *Texte du titre*), puis ce qui est propre au bloc (capteurs, ou capteur et modèle pour une jauge…).
  - **Titres** : chaque bloc qui en a un (capteurs, jauge, jauge linéaire, graphique) le règle de la même façon, dans la partie *Titre* en tête de *Contenu* : *Texte du titre*, puis *Afficher le titre* (et *Gras* pour un bloc de capteurs), sa *Place* (*Au-dessus*, *En dessous* pour une jauge, ou *Dans le cadre*, qui demande un cadre dans *Cadre et fond* ; sans cadre, le titre est dessiné normalement et le choix est gardé), sa *Couleur* (*Par défaut* : la couleur habituelle) et une *Icône* devant lui, de la couleur du titre.
  - **Style d'un capteur dans un bloc** : choisissez un capteur dans la fenêtre *Capteurs du bloc* ; dans sa partie STYLE, *Style propre à ce bloc* lui donne sa propre police, sa taille (et la *Taille des unités*, en % de la valeur ; la *Place des unités* : à droite ou à gauche de la valeur, au-dessus ou en dessous, la ligne prenant alors deux hauteurs et le bloc s'allongeant) et ses couleurs dans ce bloc seulement ; avec plusieurs lignes choisies (Ctrl + clic), un changement vaut pour toutes, chacune gardant le reste de son style (un capteur placé dans deux blocs peut avoir un aspect différent dans chacun ; un point orange le signale dans la liste) ; décochée, il suit le **style par défaut** des capteurs (celui de tous les capteurs sans style propre).
  - **Style par défaut ▾** : *Reprendre le style par défaut* (ce capteur le suit de nouveau), *Faire de ce style le style par défaut* (une confirmation dit combien de capteurs changent, dans tous les blocs ; sa case *Aussi dans mes autres overlays de ce profil* l'étend aux autres overlays, sans *Défaire* possible pour eux), *Rétablir le style par défaut d'origine* (celui de CEKOverlay).
  - *Appliquer à tout le bloc* donne ce style à tous les capteurs du bloc ; *Copier dans ses autres blocs* le donne à ce capteur dans les autres blocs où il est placé.
- **Mise en page** (dernière partie de *Contenu*, pour les blocs qui en ont) : comment le contenu se range dans le bloc. *Lignes* pour un bloc de capteurs (voir *Blocs de capteurs*), *Alignement* pour l'horloge, la date et un bloc de texte (avec sa *Position verticale*), *Sens* pour les boutons (*Vertical (empilé)* : roue crantée en haut, puis cadenas, puis bouton Profils), *Texte vertical* pour un bloc de texte et la date. La place d'un bloc est sous le plan (*X*, *Y*), son niveau dans la colonne d'outils (voir *Place d'un bloc*).
- **Onglet Cadre et fond** : le style du bloc (chaque bloc a le sien ; un nouveau bloc part des couleurs par défaut), en trois parties comme *Contenu* : **Cadre** (*Afficher le cadre*, couleur, forme, épaisseur, taille des coins…), **Fond** (*Afficher le fond*, couleur, opacité) et **Image**, comme pour l'overlay : son aperçu et *🖼 Choisir une image…*, qui ouvre la même fenêtre que le fond de l'overlay (*Image du bloc : …*, son aperçu aux proportions du bloc ; un fond intégré est dessiné à la taille du bloc), et *Retirer* ; puis son *Ajustement* (remplir, ajuster, étirer, centrer), son *Zoom* (25 à 400 %), *Position horizontale* et *Position verticale* (*↺ Recentrer* : 100 %, au centre ; une nouvelle image commence au centre, à 100 %), son *Opacité* et son *Assombrissement*. Le zoom de l'image ne change que l'image : le bloc garde sa taille. Chaque bloc peut en avoir une, sous son contenu ; le plan la montre.
- **Forme et effets du cadre** (*Cadre et fond*) :
  - *Forme* *Arrondie*, *Coins coupés* ou *Coins en gradins* (deux marches ; les petits boutons choisissent les coins), *Crochets* (seuls les coins sont dessinés) ou *Filets* (les petits boutons choisissent les côtés : haut, droite, bas, gauche) ; *Taille des coins* (jusqu'à 24 px) est l'arrondi, la taille des coins coupés ou en gradins, ou la longueur des crochets.
  - **Cadres dessinés** (le bouton orange *Forme* ouvre tous les cadres en vignettes) : *Enseigne néon*, *Circuit imprimé*, *HUD de chasseur*, *Zone de danger*, *Plaque blindée*, *Encoches*, *Hexagonal*, *Balayage*, *Glitch*, *Hologramme*, *Coursive*, *Art déco*, *Volutes*, *Verre*, *Tactique*, *Aurore*, *Fenêtre de console*, *Tableau de bord*, *Sas* et *Carbone*. En choisir un allume le cadre et pose sa couleur et sa *2e couleur* ; ils gardent de la place autour du contenu (les pistes du *Circuit imprimé* sortent du cadre). *Encoches*, *Tactique*, *Fenêtre de console* et *Tableau de bord* placent eux-mêmes le titre (languette, bandeau, barre de titre, étiquette) ; les autres le gardent au-dessus du contenu. *Enseigne néon*, *Circuit imprimé*, *Balayage*, *Glitch*, *Hologramme*, *Aurore*, *Fenêtre de console*, *Coursive* et *Sas* bougent d'eux-mêmes. Le dessin du cadre remplace le trait : *Épaisseur*, *Trait*, *Double trait*, *Lueur*, *Renforts de coin* et *Rivets* n'ont pas d'effet et sont grisés. Le fond, l'image et l'ombre du bloc prennent la forme du cadre (hexagone, coins coupés ou arrondis).
  - *Trait* : *Plein*, *Tirets* ou *Pointillés*.
  - *Dégradé* donne une seconde couleur au cadre (du coin en haut à gauche au coin en bas à droite) ou au fond (de haut en bas).
  - *Effets* : *Double trait* (un second trait, plus fin, à l'intérieur du premier) et *Ombre portée*.
  - *Lueur* (0 à 100 %) fait briller le cadre, de sa couleur ou de celle choisie à côté. La lueur et l'ombre se dessinent autour du cadre, dans le bloc : un bloc qui en reçoit une peut demander un peu plus de place (*⤢ Ajuster* ; un bloc à zoom suit tout seul).
  - *Détails* : *Renforts de coin* (une équerre plus épaisse et plus claire sur chaque coin du cadre), *Rivets* (un point dans chaque coin, à l'intérieur du cadre ; le contenu s'en écarte) et *Barre d'accent* (une barre de la couleur choisie à côté, à gauche dans le bloc ; le contenu commence après elle).
  - **Lueur du texte** : dans le style d'un capteur (chaque partie brille de sa couleur), de l'horloge et de la date ; *Halo sombre* en fait un halo sombre, qui garde un texte clair lisible sur un fond clair (cochée avec une lueur à 0 %, la lueur passe à 50 %). *Ombre dure* (*Ombre du texte*) remplace la lueur : un double plus foncé du texte, décalé en bas à droite, sans flou.

#### Boutons, horloge et date

- **Boutons** (roue crantée, cadenas, profil) : peut être masqué (*Affiché* / *Masqué*, ou *Afficher sur l'overlay* dans son *Contenu*), ou supprimé, puisque les réglages restent accessibles par le clic droit sur l'overlay (même verrouillé) et l'icône près de l'horloge Windows. Masqué, ses icônes peuvent apparaître **au survol de la souris**, dans le coin de votre choix (*Survol*, *Coin* : grisés tant que le bloc est affiché). Si Windows ne peut pas afficher l'icône, ce bloc ne se masque pas (supprimé, le clic droit sur l'overlay donne toujours les réglages).
- **Horloge** : secondes, police, taille, couleur, gras, espacement des lettres, lueur du texte, avec un aperçu.
  - **Style de l'horloge** : *Texte* (dans la police choisie), *Afficheur à 7 segments* (dessiné comme une horloge numérique, quelle que soit la police), *À aiguilles*, *Tubes Nixie* ou *Viseur*. *Italique* penche le texte ou les segments.
  - **Texte** : *Minutes et secondes plus fines* (*Chiffres* ; les heures restent comme choisi, en gras ou non), un *Dégradé* du haut vers le bas vers une seconde couleur, et un *Contour* (0 à 4 px, de la couleur de votre choix).
  - **Afficheur à 7 segments** : les *Segments éteints* restent à peine visibles (0 à 40 %, 0 = cachés), et une *Plaque* derrière les chiffres en fait un écran LCD (choisissez des chiffres sombres).
  - **À aiguilles** : la couleur du *Cadran* (facultative), les *Chiffres du cadran* (aucun, 12, 3, 6, 9, ou tous), un *Guichet de date à 3 h* et la couleur de la *Trotteuse*, affichée avec les secondes ; la police est celle des chiffres.
  - **Tubes Nixie** : un tube de verre par chiffre, le chiffre allumé brille dans la couleur du texte ; les *Chiffres éteints* restent à peine visibles derrière (0 à 40 %), et un *Socle* peut se placer derrière les tubes.
  - **Viseur** : l'heure au centre, un anneau de 60 graduations qui se remplit avec les secondes (avec les minutes quand les secondes sont masquées), une croix et quatre crochets aux coins ; *Graduations éteintes* et *Fond du viseur* au choix.
  - **Réglages affichés** : Seuls les réglages du style choisi sont affichés ; l'horloge à aiguilles et le viseur prennent plus de place : le bloc suit tout seul.
  - **Horloges dessinées** : *Enseigne néon*, *Matrice de points*, *Volets*, *Montre de bord*, *Anneaux*, *Système solaire*, *Ruban de cap*, *Rouleaux*, *Affiche*, *Jour et nuit* et *Mission*, choisies par le bouton orange *Modèle*. Chacune a ses polices (police, style et espacement sont masqués) ; en choisir une pose sa couleur et sa *2e couleur*. Elles suivent le 12 h / 24 h et *Afficher les secondes* ; *Système solaire*, *Affiche* et *Mission* écrivent la date (*Date dans l'horloge*, au format de la date de l'onglet *Système*) ; *Jour et nuit* fait passer le soleil entre les heures de *Lever et coucher*, et la lune le reste du temps. Elles bougent d'elles-mêmes (*Animations*, onglet *Système*).
- **Date** : police, taille, couleur, gras, espacement des lettres, lueur du texte, jour de la semaine affiché ou non ; dans *Mise en page*, *Alignement* et *Texte vertical* (tourné d'un quart de tour, lu de bas en haut, ou de haut en bas avec *Retourner* : le bloc suit tout seul).
  - **Formats** : Le format 24 h ou 12 h AM/PM et le format de la date (JJ/MM/AAAA, MM/JJ/AAAA ou AAAA-MM-JJ) sont dans l'onglet *Système*, les mêmes pour tous les profils (au premier lancement, ceux du format régional de Windows).
  - **Un bloc de chaque** : Leurs réglages appartiennent à leur bloc : supprimées puis remises par *+ Ajouter un bloc*, elles repartent du style d'origine. Une horloge et une date au plus par overlay ; les deux peuvent être masquées ou supprimées.
- **Polices** : chaque liste de polices commence par les *Polices de CEKOverlay* (15 polices libres jointes au programme, chacune écrite dans sa police : Audiowide, Orbitron, Rajdhani, Teko, VT323…), puis viennent les *Polices de Windows*. Une police qui n'est pas installée sur ce PC (un profil ou un overlay fait sur un autre PC) reste choisie, en tête de liste, et Windows en dessine une proche. *Espacement des lettres* (style d'un capteur, horloge, date, bloc de texte) ajoute de l'espace entre les lettres, en % de la taille du texte (négatif : plus serré) ; il suit le zoom du bloc. *Police du titre*, dans *Contenu* d'un bloc de capteurs, sous son titre : la police de son titre (*Police des capteurs* par défaut), en gras ou non, et l'espacement de ses lettres. Les polices sont jointes avec leurs licences (SIL Open Font License, Apache License).

#### Blocs de capteurs

- **Blocs de capteurs** :
  - **Titre** : affiché ou non ; *Au-dessus*, *Dans le cadre*, *En onglet* (sur une languette de la couleur du cadre, accrochée sous son bord du haut), *Sur un onglet en biais* (le même, plus large en haut, aux côtés penchés), *Sur une pastille* (sur une pastille arrondie de la couleur du cadre, posée sur son bord du haut) ou *Sur le côté* (écrit de bas en haut le long du bord gauche, un trait fin le sépare des capteurs ; son *Alignement* : à gauche = en bas, au centre d'office, à droite = en haut ; avec ou sans cadre ; *Retourner*, sous *Alignement*, le fait lire de haut en bas) ; *Dans le cadre*, les onglets et la pastille demandent un cadre, et sans couleur propre le titre est sombre sur un onglet ou une pastille clairs, clair sur un sombre.
  - **Texte et police du titre** : juste sous le titre, son *Texte du titre*, puis sa *Police du titre* (*Police des capteurs* par défaut), en gras ou non, l'espacement de ses lettres, une *Icône* devant lui, de sa couleur, et son *Alignement* (*Comme les lignes* par défaut).
  - **Capteurs** : *+ Ajouter un capteur…* (la fenêtre *Choisir un capteur* ; un même favori peut être placé dans plusieurs blocs : survolez-le pour voir où il est déjà), ajouter des lignes vides, *Retirer* (les lignes choisies, aussi avec Suppr ; elles quittent ce bloc seulement et restent des favoris), ordonner. Un bloc de capteurs s'allonge d'une ligne quand vous ajoutez un capteur, et les blocs posés sous lui descendent (voir *Place d'un bloc*). Supprimer un bloc de capteurs garde vos favoris.
  - **Liste et fenêtre *Capteurs du bloc*** : Dans *Contenu*, sous le titre, une liste simple montre ses capteurs avec leur valeur en direct ; *✎ Ajouter / modifier les capteurs…* (le bouton orange, ou un double-clic sur la liste) ouvre la fenêtre **Capteurs du bloc**, à côté des réglages : elle reste ouverte et suit le bloc choisi sur le plan (*Fermer* ou Échap la ferme).
  - **Tableau** : dans cette fenêtre, un tableau liste ses capteurs, une colonne par réglage : *Icône* (*+* sans icône) pose une des 14 icônes (processeur, carte graphique, mémoire, disque, réseau, ventilateur, température, puissance, images/s, fréquence, carte mère, goutte, horloge, tension) devant le nom, de sa couleur, même quand le nom est caché ; *Nom affiché* affiche ou cache le nom sur l'overlay ; *Nom dans ce bloc* (vide : le nom du favori, en gris ; un nom propre à ce bloc s'affiche en jaune pâle), *Déc.* (*Auto* : une décimale, même au-delà de 1000, pour que les valeurs et les unités d'un bloc s'alignent ; ou 0 à 3) et *Unité* (l'unité de la source, traduite dans votre langue, affichée ou non). Sous le tableau, *+ Ajouter un capteur…*, *+ Emplacement*, *+ Ligne vide* et *Retirer*. **Glissez une ligne** (par sa colonne *Capteur*) pour la monter ou la descendre dans le bloc ; plusieurs lignes choisies se déplacent ensemble. Choisissez plusieurs lignes (Ctrl, Maj) pour changer leurs décimales ou leurs cases d'un coup.
  - **Alerte** : sous le tableau, *Alerte de … dans ce bloc*, *Clignote au-delà des seuils* avec ses deux seuils (*Avertissement dès*, *Critique dès*) : au-delà de l'avertissement, l'icône, le nom et la valeur du capteur clignotent dans leurs couleurs (une demi-seconde allumés, une demi-seconde éteints) ; au-delà du critique, ils clignotent en rouge. Avec plusieurs lignes choisies, vaut pour toutes.
  - **Sens des seuils** : leur ordre le donne, pour l'alerte comme pour *Couleur selon seuil* (jauges, jauges linéaires, graphiques). Avertissement sous le critique (70, 90 : température, charge) : orange, puis rouge, quand la valeur monte. Avertissement au-dessus du critique (50, 30 : durée de vie d'un SSD, espace libre) : quand elle descend. Une ligne sous les seuils dit lequel.
  - **Style** : La ligne choisie reçoit aussi son style en dessous (*Style de … dans ce bloc*).
- **Emplacements** (une place prévue pour un capteur, encore vide) : dans un bloc de capteurs, *+ Emplacement* (à côté de *+ Ajouter un capteur…*) en ajoute un ; tapez son étiquette dans la colonne *Nom dans ce bloc* (30 caractères au plus, par exemple « Température mémoire GPU ») et choisissez sous le tableau ce qu'il est *Attendu* (température, utilisation, fréquence, puissance, tension, ventilateur, images/s, mémoire, débit ou autre : cela donne l'unité). Une jauge, une jauge linéaire ou un graphique mis sur *⌖ à choisir* en est un aussi (étiquette et genre attendu sous le capteur). Un emplacement est une ligne vert d'eau en italique, *⌖ À choisir (genre)* ; le bloc porte ⌖ dans la liste, et *⚠ N blocs à revoir ▾* de la carte *Overlay* le liste (un clic le choisit). **Pour le remplir** : double-cliquez dessus (ou *Choisir le capteur…* dans son clic droit) : la fenêtre *Choisir un capteur* commence par *⌖ Suggestions* (les capteurs du genre attendu, ceux dont le nom ressemble à l'étiquette en premier) ; le capteur choisi devient favori, et l'étiquette reste son nom dans le bloc. Clic droit sur une ligne de capteur : *Vider (garder un emplacement)* la remet en emplacement, avec le même nom et le même style. Décocher un favori placé (onglet *Capteurs*) laisse aussi un emplacement à chacune de ses places : la mise en page reste. Sur l'overlay, un emplacement vide n'affiche rien.
- **Lignes** (partie *Mise en page* d'un bloc de capteurs, à la fin de *Contenu*) : où se placent les lignes de capteurs dans la largeur du bloc. *À gauche* (par défaut), *Au centre*, *À droite* : les valeurs suivent le nom le plus long du bloc, nom, valeur et unité restent en colonnes alignées, et tout le groupe se place à gauche, au centre ou à droite du bloc ; le titre suit (au-dessus du bloc ou dans son cadre). *Étalées* : les noms à gauche, les valeurs contre le bord droit du bloc, le titre à gauche. Tout se place dans le bloc tel qu'il est dessiné sur le plan (les équerres jaunes), unité affichée ou non : une valeur s'aligne ainsi exactement sur une image de fond. **Position verticale** (sous *Lignes*) : *En haut* (par défaut), *Au milieu*, *En bas*, ou *Réparties* sur toute la hauteur (une seule ligne : au milieu). Une valeur qui devient trop large pour le bloc (1000 et plus, par exemple) se réduit avec son nom et son unité, juste assez pour tenir, et reprend sa taille quand le nombre raccourcit. Un bloc de capteurs montre toujours un capteur par ligne ; pour un bandeau horizontal, posez côte à côte plusieurs blocs d'un seul capteur. Un petit écart est toujours gardé à droite d'un bloc de capteurs, pour que sa dernière unité ne touche jamais le bloc voisin.

#### Texte et image

- **Bloc de texte** : un texte libre, sur plusieurs lignes, dans un bloc comme les autres (cadre et fond dans l'onglet *Cadre et fond*). Dans *Contenu* : le texte, la police (*Police des capteurs* revient à celle des capteurs), la taille, la couleur, gras et italique, l'espacement des lettres, *Revenir à la ligne* ; dans *Mise en page*, l'alignement horizontal et vertical, et *Texte vertical* (tourné d'un quart de tour, lu de bas en haut ; chaque ligne reste entière ; *Retourner* : lu de haut en bas ; l'alignement garde son sens à l'écran : *À droite* met le texte contre le bord droit). La taille suit le zoom du bloc, comme les capteurs. Sans *Revenir à la ligne*, c'est un bloc à zoom : il prend toujours la taille de son texte (voir *Sur le plan*). Avec *Revenir à la ligne*, quand il ne tient plus (vous avez changé son texte ou sa police, la police des capteurs a changé, ou le profil vient d'être chargé), le bloc s'allonge tout seul (les blocs du dessous descendent) ; il ne rapetisse jamais tout seul. Réduit à la main, il garde cette hauteur, avec le ⚠ dans la liste, jusqu'à ce que vous changiez son texte, sa police, sa taille, gras, italique, *Revenir à la ligne*, *Texte vertical* ou la police des capteurs (changer sa couleur ou son alignement le laisse tel quel). 2000 caractères au plus par bloc (au-delà, la suite est coupée et une note le dit sous le texte). 24 blocs de texte au plus par overlay.
- **Bloc image** : affiche une image, la vôtre ou un fond intégré, choisie dans *Cadre et fond*, avec son ajustement, son zoom et sa position (*Choisir une image…* dans *Contenu* ouvre la fenêtre des fonds). Sans image, il garde une zone libre sur le plan (invisible avec le style par défaut). Avec *Centrer (taille d'origine)*, le bloc prend la taille de son image (ses pixels).

#### Placer, verrouiller, copier, aligner

- **Place d'un bloc** : un bloc se pose exactement là où on le lâche, même par-dessus d'autres blocs. Avec *Afficher la grille* cochée, le glisser, les flèches et le carré jaune de taille le posent sur les lignes de la grille (son pas en pixels est à côté de la case, 10 px au départ ; plan très réduit : les lignes montrées et suivies sont une sur deux ou sur quatre) ; décochée, ils le déplacent au pixel. **Alt + glisser** ou **Alt + flèches** le placent toujours au pixel près. *X* et *Y* sous le plan règlent la place du bloc choisi en pixels, depuis le coin de l'overlay comme l'image de fond (sa taille en pixels est dans leur infobulle ; grisés avec plusieurs blocs choisis ou pour un bloc verrouillé) ; comme le glisser, elles s'arrêtent au bord du plan ; les valeurs tapées ne déplacent aucun autre bloc. Sa taille vient de ses poignées sur le plan. *▲ Premier plan* / *▼ Arrière-plan* dans la colonne d'outils : *Arrière-plan* met le bloc sous les autres blocs (un fond, un décor ; un bloc image est à l'arrière-plan quand on l'ajoute), *Premier plan* par-dessus (un logo, une étiquette) ; entre deux blocs du même niveau, le plus bas dans la liste passe devant (clic droit : *Mettre au premier plan*, *Mettre à l'arrière-plan*). **Quand un bloc s'allonge** (un capteur ajouté, *Ajuster*, un texte plus long), les blocs posés sous lui, dans sa largeur, descendent d'autant ; un bloc qui raccourcit ne fait bouger personne, et un bloc verrouillé n'est jamais poussé. Changer le zoom ou la police d'un bloc à zoom ne pousse personne. Un bloc masqué laisse sa place vide. Pour aligner des blocs, choisissez-les et utilisez *Aligner ▾* ou *Espacer ▾*. Un clic sur le plan choisit le bloc du dessus : un bloc caché derrière s'atteint par la liste ou par Tab. Tous les blocs comptent dans la taille de l'overlay.
- **Verrouiller un bloc** : *🔒 Verrouiller* dans la colonne d'outils, le cadenas de sa ligne dans la liste, son clic droit ou Ctrl + L (clic droit dans la liste : *Tout verrouiller*, *Tout déverrouiller*). Un bloc verrouillé porte un cadenas bleu ciel dans la liste. Il ne peut plus être glissé, redimensionné, déplacé aux flèches, ajusté à son contenu, aligné ni supprimé, et sa *Place* est grisée ; glisser depuis lui trace un rectangle de sélection. Son contenu et son style restent réglables, on peut le masquer, le dupliquer (la copie n'est pas verrouillée) et le déplacer dans la liste, et il peut servir de bloc de référence à *Aligner*. Avec plusieurs blocs choisis, les blocs verrouillés restent en place et les autres bougent ou sont supprimés ; un message en bas du plan le dit. Un bloc verrouillé n'est jamais poussé non plus (un bloc du dessus qui s'allonge passe par-dessus lui). À ne pas confondre avec le cadenas de la fenêtre (*Verrouiller la position et la taille de l'overlay*), qui tient tout l'overlay.
- **Copier un style** : *🎨 Style ▾* dans la colonne d'outils, le clic droit, ou Ctrl + Maj + C pour copier le style du bloc choisi, puis sur d'autres blocs : *Coller le cadre et le fond* (Ctrl + Maj + V, tout bloc : cadre, fond, place et couleur du titre, image de fond) ou *Coller tout l'aspect* (entre blocs du même type seulement : en plus, les polices et couleurs des capteurs ligne par ligne — la première ligne prend le style de la première ligne copiée, les lignes en plus celui de la dernière —, l'affichage d'un bloc de capteurs, le modèle, les couleurs et les options d'une jauge, d'un graphique ou d'une jauge linéaire, la police d'un texte, de l'horloge ou de la date). Jamais copiés : le capteur, le titre, le texte, la place, les bornes et les valeurs des seuils. L'image d'un bloc image est son contenu : elle n'est ni copiée ni remplacée. Le style copié reste jusqu'à la fermeture du programme, d'un overlay ou d'un profil à l'autre ; avec plusieurs blocs choisis, il va sur tous (un seul *Défaire* le retire).
- **Aligner et espacer** (plusieurs blocs choisis, colonne d'outils ou clic droit) : *Aligner ▾* aligne les blocs choisis sur le **bloc de référence**, dessiné avec des équerres jaunes plus épaisses (le bloc principal : cliquez sur un des blocs choisis, sans Ctrl, pour en faire la référence) : bords gauches, centres l'un sous l'autre, bords droits, bords du haut, milieux côte à côte, bords du bas ; sous une ligne, *Même largeur*, *Même hauteur*, *Même taille* leur donnent sa taille (un bloc à zoom reçoit le zoom qui lui donne cette largeur ou cette hauteur ; il ne se déforme pas, *Même taille* est donc grisé pour lui). *Espacer ▾* (3 blocs ou plus) met le même écart entre eux, de gauche à droite ou de haut en bas ; les deux blocs des bouts restent en place. Les blocs vont exactement là ; rien d'autre ne bouge. Un choix est grisé quand il ne changerait rien ou quand un bloc sortirait du plan (la raison est dans son infobulle). Un seul *Défaire* remet tout. Un bloc agrandi a de la place vide ; un bloc rétréci peut montrer le ⚠ dans la liste.

---

### Jauges

*Un bloc jauge montre un capteur (ou deux) en cadran, en anneau ou en dessin.*

- Jusqu'à 24 jauges, chacune dans un bloc (*+ Ajouter un bloc ▾ > Jauge*), rafraîchies 4 fois par seconde.
- **Contenu** : capteur (cliquez dessus : la fenêtre *Choisir un capteur*), **modèle** (arc, demi-cercle, anneau, compteur à aiguille, barre, chiffre seul, cadran plein, éventail, pinceau, niveau ou ruban : *Pinceau*, un arc peint au pinceau ; *Niveau*, un cercle qui se remplit d'un liquide à la surface en vague, la valeur restant lisible dessus ; *Ruban*, une échelle graduée qui défile sous un repère fixe). Les listes *Modèle* sont rangées par ordre alphabétique, les modèles à deux capteurs à la fin.
  - **Réglages** : nom dans ce bloc (vide : le nom du favori), unité affichée ou non, décimales (*Auto* : une décimale, aucune dès 10), couleurs de la jauge, de la valeur et des **unités** (*Unités* : aussi les repères de l'échelle, min / max ; *Par défaut* : la couleur des unités du style par défaut des capteurs, ou celle du modèle dessiné ; quelques modèles écrivent la valeur et son unité en un seul texte, de la couleur de la valeur), min et max (*Automatique* : de 0 à une valeur ronde au-dessus de la plus haute vue depuis le lancement, 212 → 250), *Min / max* affichés ou non (écrits aux bouts de la jauge, sans « .0 » pour un nombre entier ; chiffre seul : la valeur la plus basse et la plus haute vues depuis le lancement), *Couleur selon seuil* (orange, puis rouge).
  - **Taille** : le zoom de son bloc (poignée du coin sur le plan : 100 % = environ 240 px de large, jusqu'à 400 %).
  - *Anneau* (arc, demi-cercle, anneau, barre) : *Segments* (avec *Couleur selon seuil*, chaque segment prend la couleur de sa propre place ; quand plus bas = pire, tous prennent la couleur de la valeur), *Graduations* et *Épaisseur* (fine, normale ou épaisse).
  - *Dégradé* : le long de la jauge, de sa couleur vers une seconde couleur (aussi pour l'éventail).
  - *Cadran plein* : une lunette de métal, un *Fond* de la couleur de votre choix (sombre ou ivoire), des graduations chiffrées et une aiguille, avec des *Zones orange et rouge* tirées des seuils.
  - *Éventail* : un demi-disque de lames qui s'allument de gauche à droite.
- **Modèles dessinés** : *Tube néon*, *Réacteur*, *Altimètre*, *Glitch*, *Égaliseur circulaire*, *Turbine*, *Blindage*, *Réserve de marche*, *Écran cathodique* et *Circuit imprimé*. En choisir un pose sa couleur et sa *2e couleur* (modifiables ensuite) ; les seuils la font toujours passer à l'orange, puis au rouge. *Tube néon*, *Réacteur*, *Glitch*, *Égaliseur circulaire*, *Turbine*, *Écran cathodique* et *Circuit imprimé* bougent d'eux-mêmes (*Animations*, onglet *Système*) ; l'*Altimètre* et la *Réserve de marche* prennent la couleur de leur cadran sur la ligne *Cadran* (*Fond*).
- **Modèle** (un bouton orange au nom du modèle choisi, aussi pour les graphiques, les jauges linéaires, les horloges et les cadres) : tous les modèles en vignettes, dessinés avec les réglages du bloc ; survolez un modèle animé pour le voir bouger ; un clic le choisit. Au clavier : les flèches passent d'un modèle à l'autre, Entrée ou Espace choisit, Échap ferme.
- **Deux capteurs** (modèles marqués « 2 capteurs », un « 2 » orange sur leur vignette : deux aiguilles, anneaux concentriques, face à face, haut et bas, aiguille et compteur, niveau et anneau, aiguilles croisées) : une jauge montre deux capteurs ; *Niveau et anneau* bouge de lui-même.
  - Dans *Contenu*, la partie *Capteur* devient *Capteur 1*, et une partie *Capteur 2* vient en dernier, avec les mêmes lignes : *Capteur* (un favori, choisi comme le premier ; sa place reste vide quand il n'est plus un favori), *Nom* (vide : le nom du favori), *Unité* et *Décimales*, *Couleurs* (chaque capteur garde sa couleur, celle de la jauge pour le premier, ses chiffres leur couleur *Valeur* et son unité sa couleur *Unités*) et *Min / max* (l'échelle du capteur 1 par défaut ; décochée, le capteur 2 a la sienne : automatique, ou son Min / max). *Afficher* est dans la partie *Modèle* : il vaut pour tout le dessin. Les graphiques et jauges linéaires à deux capteurs dessinent le *Texte du titre* au-dessus, comme un modèle à un capteur.
  - Avec deux capteurs, le *Texte du titre* n'est que le titre du bloc (vide : pas de titre), et le nom du capteur 1 est sur sa ligne *Nom* ; avec un capteur, le *Texte du titre* est le nom du capteur. En passant d'un à deux capteurs, le titre garde ce qu'il montrait ; ensuite, les deux textes sont indépendants, et tous deux gardés quand on change de modèle.
  - Les seuils du bloc (orange, rouge) valent pour le capteur 1 seulement.
- **Plusieurs jauges côte à côte** : placez leurs blocs l'un à côté de l'autre sur le plan ; chaque jauge garde sa taille et son style.

---

### Jauges linéaires

*Une jauge linéaire montre un capteur (ou deux) en barre.*

- Jusqu'à 24 jauges linéaires, chacune dans un bloc (*+ Ajouter un bloc ▾ > Jauge linéaire*), **horizontales ou verticales**.
- **Modèles** : *Barre*, *Segments* (allumés comme des LED), *Dégradé* (votre couleur, puis orange, puis rouge), *Thermomètre*, *Règle* (graduations et curseur) et *Fine + repère*.
- **Contenu** : capteur, modèle, orientation, titre, valeur et min / max affichés ou non, nom dans ce bloc, unité affichée ou non, décimales, couleurs de la jauge, du titre, de la valeur et des unités (comme pour une jauge), min et max (*Automatique*, comme pour une jauge), *Couleur selon seuil*. Les couleurs choisies sont toujours utilisées : seule la case *Couleur selon seuil* (jamais cochée d'elle-même) fait passer la jauge à l'orange, puis au rouge.
- Après un changement d'orientation, donnez au bloc une forme adaptée sur le plan (*⤢ Ajuster*).
- **Deux capteurs** (modèles marqués « 2 capteurs ») : *Barres jumelles*, *Barres en miroir* (depuis le centre), *Barre et repère*, *Barre dans la barre* et *Thermomètres jumeaux*, toujours dessinés en largeur ; *Capteur 2* avec son nom, son unité, ses décimales, ses couleurs (celle de son chiffre aussi) et son échelle, comme pour une jauge (*Jauges*).

---

### Graphiques

*Un graphique montre la courbe d'un capteur (ou deux) dans le temps.*

- Jusqu'à 24 graphiques, chacun dans un bloc (*+ Ajouter un bloc ▾ > Graphique*) : la courbe d'un capteur sur les 30 dernières secondes, 1, 2, 5 ou 10 minutes, dessinée sur tout le bloc.
- **Modèles** : *Ligne*, *Aire* (remplie, translucide), *Barres*, *Escalier*, *Minimal* (sans grille, valeur actuelle à droite) et *Seuils* (orange, puis rouge, avec les lignes des seuils).
- **Modèles dessinés** : *Néon*, *Oscilloscope*, *Moniteur*, *Radar polaire*, *Égaliseur*, *Miroir*, *Terminal*, *Ruban HUD*, *Tactique*, *Hologramme*, *Constellation*, *Bougies*, *Relief*, *Comète* et *Variomètre*. En choisir un pose sa couleur, et sa *2e couleur* pour *Égaliseur*, *Bougies* et *Variomètre* (modifiables ensuite). *Moniteur*, *Radar polaire*, *Terminal*, *Hologramme*, *Constellation* et *Comète* bougent d'eux-mêmes (*Animations*, onglet *Système*).
- **Contenu** : capteur, modèle, durée affichée, titre, valeur actuelle, grille et min / max affichés ou non, nom dans ce bloc, unité affichée ou non, décimales, couleurs de la courbe, du titre, de la valeur et des unités (comme pour une jauge), min et max (*Automatique* : ils suivent les valeurs affichées) et *Couleur selon seuil*. *Repère* : *Trait à* tire un trait tireté en travers du graphique à la valeur de votre choix, écrite au bout. Un modèle dessiné, *Minimal* et les modèles à deux capteurs dessinent leurs propres repères : *Min / max* et *Repère* (et *Grille* pour un modèle dessiné et *Minimal*) sont grisés.
- Les sources de capteurs ne gardent pas d'historique : la courbe commence au lancement de l'overlay. Jusqu'à 10 minutes sont gardées pour vos favoris et les capteurs des graphiques : un nouveau graphique d'un favori a donc déjà sa courbe.
- **Deux capteurs** (modèles marqués « 2 capteurs ») : *Deux courbes*, *Deux échelles* (une de chaque côté), *Miroir* (l'un vers le haut, l'autre vers le bas), *Aires empilées* (le second sur le premier), *Écart* (la zone entre les courbes, et l'écart écrit) et *Nuage de points* (un capteur en largeur, l'autre en hauteur) ; *Capteur 2* avec son nom, son unité, ses décimales, ses couleurs (celle de son chiffre aussi) et son échelle, comme pour une jauge (*Jauges*) ; *Aires empilées* et *Écart* dessinent les deux capteurs sur une seule échelle (celle du capteur 2 est grisée).

---

### Programmation

Change l'overlay affiché à heure fixe, par exemple un overlay de jeu à 20:00 et celui de tous les jours à 08:00 en semaine (au moins 2 overlays dans le profil). Chaque profil a ses alarmes.

- **Une alarme** : *Active* (décochée, elle est gardée mais ne fait rien), l'**heure** (24 h ; sur les minutes, les flèches et la molette passent à l'heure suivante, 12:59 → 13:00), les **jours** (un clic sur une lettre la coche ou la décoche ; sans aucun jour, la ligne dit *aucun jour* et l'alarme ne joue jamais) et l'**overlay affiché**. **+ Ajouter une alarme** en ajoute une à l'heure ronde qui suit, tous les jours, vers un autre overlay que celui affiché (48 alarmes au plus par profil) ; **Supprimer** la retire.
- **Ce qui se passe** : à l'heure dite, l'overlay s'affiche à sa place et à sa taille, sur son écran. Une alarme manquée, PC éteint ou en veille, ou CEKOverlay fermé, est rattrapée au lancement ou au réveil (la dernière passée). Une alarme déjà passée quand vous créez ou changez les alarmes n'est pas jouée.
- **À la main** : si vous affichez vous-même un autre overlay, votre choix reste jusqu'à l'alarme suivante. Tant que la fenêtre des réglages est ouverte, une alarme attend sa fermeture.
- **Prochaine alarme** : en haut de l'onglet, et dans la bulle de l'icône de CEKOverlay dans la zone de notification.
- Supprimer un overlay supprime ses alarmes (la confirmation dit combien).

---

### Profils

Enregistrer plusieurs configurations complètes (capteurs, et overlays : blocs, styles, horloge, date, fond, taille et position) et passer de l'une à l'autre. Le tableau montre combien d'overlays a chaque profil. Chaque profil est un fichier `cekoverlay_profil_<nom>.json` à côté de `cekoverlay_config.json`, avec une remarque facultative. Un double-clic sur un profil permet de l'activer, de modifier sa remarque ou de le renommer. La langue, les formats des nombres, de la date et de l'heure, les sources de capteurs, le verrouillage, l'overlay au-dessus des autres fenêtres, les raccourcis clavier et le démarrage Windows sont communs à tous les profils. La première fois, vos réglages actuels deviennent le profil *Défaut*. Les changements sont enregistrés dans le profil actif. Un profil supprimé est mis à la Corbeille quand son disque en a une.

**Exporter…** enregistre le profil choisi dans un seul fichier `.cekprofile`, avec tous ses overlays et leurs images (fonds et blocs) (pour une sauvegarde, un autre PC, ou partager une disposition). **Importer…** ajoute un profil depuis un tel fichier, sous le nom que vous choisissez ; vos autres profils ne changent pas. Les capteurs qui n'existent pas sur l'autre PC affichent « — » jusqu'à ce que vous choisissiez les vôtres.

---

### Système

L'onglet est en parties : *Langue et formats*, *Sources des capteurs*, *Démarrage*, *Performances*, *Raccourcis*.

Langue (au premier lancement, celle de Windows si CEKOverlay la connaît, sinon l'anglais), **format des nombres** (commun à tous les profils : *Séparateur décimal* point, par défaut dans toutes les langues, ou virgule ; *Séparateur des milliers* espace ou aucun ; la ligne d'exemple en dessous montre le résultat), **format de l'heure** (24 h ou 12 h AM/PM) et **format de la date** (JJ/MM/AAAA, MM/JJ/AAAA ou AAAA-MM-JJ), communs à tous les profils (au premier lancement, ceux du format régional de Windows : MM/JJ/AAAA et 12 h aux États-Unis, par exemple), démarrage avec Windows et son délai (5 à 60 s, 5 s par défaut ; CEKOverlay paraît alors dans l'onglet *Démarrage* du Gestionnaire des tâches, où on peut aussi le désactiver : la case est alors décochée ; s'il lance une autre copie de CEKOverlay, une ligne orange le dit, et seule la case peut lui faire démarrer celle-ci), et le **raccourci masquer / afficher** (*Masquer / afficher l'overlay*) : cliquez dans le champ, appuyez sur les touches (Ctrl, Alt ou Win avec une lettre, un chiffre ou une touche de fonction ; ou F1 à F24 seule) ; la petite croix le supprime. Le texte en dessous dit s'il est actif, ou déjà pris par Windows ou une autre application. Le raccourci **Overlay suivant** (*Overlay suivant*) fonctionne de même : il affiche l'overlay suivant du profil.

**Animations** (*Performances*, commun à tous les profils) : cochée, les modèles animés bougent ; décochée, chacun montre une image fixe et ne coûte rien. Les animations prennent au plus environ 10 % d'un cœur du processeur : au-delà, elles ralentissent d'elles-mêmes (de 15 à 2 images par seconde), et rien n'est dessiné tant que l'overlay est caché.

**Sources des capteurs** : cochez les sources à lire. Au premier lancement, seule Windows est cochée (elle fonctionne sur tous les PC, et quelques-uns de ses capteurs sont déjà en favoris, montrés dans le bloc *Exemple*) et les réglages s'ouvrent sur cet onglet : cochez les autres que vous avez (HWiNFO et LibreHardwareMonitor doivent être installés et lancés). À côté de chacune : son état, son nombre de capteurs, combien de vos favoris en viennent et combien sont affichés sur l'overlay. **Une source décochée** est une source dont vous ne vous servez pas : ses capteurs quittent la liste, et ceux affichés sur l'overlay montrent **OFF** en rouge éteint (aussi dans les jauges, jauges linéaires et graphiques), sans aucun message. **Une source cochée qui ne répond pas** (HWiNFO ou LibreHardwareMonitor fermé…) affiche une alerte sur l'overlay, et ses capteurs montrent « — » en gris.

---

## Fichiers

- `cekoverlay_config.json` : réglages généraux, à côté du programme (ou dans `%APPDATA%\\CEKOverlay` si ce dossier est protégé en écriture : les réglages trouvés à côté du programme y sont alors recopiés une fois).
- `cekoverlay_profil_<nom>.json` : un fichier par profil.
- `%APPDATA%\\CEKOverlay\\images` : copies de vos images de fond, communes à toutes les copies de CEKOverlay de ce PC. Une image dont plus aucune copie ne se sert part à la Corbeille après un jour (un fichier `installation_….json` par copie liste les images qu'elle utilise).
- `cekoverlay.log` : erreurs et diagnostics.

---

## Dépannage

- **« Windows a protégé votre ordinateur » au lancement** (premier lancement ou nouvelle version) : CEKOverlay n'est pas signé numériquement, Windows ne connaît donc pas son éditeur. Cliquer sur *Informations complémentaires*, puis sur *Exécuter quand même* ; Windows ne le redemande plus pour cette version. Un antivirus peut aussi le mettre en quarantaine par erreur (fausse alerte connue avec les programmes faits de cette façon) : le restaurer depuis l'antivirus et l'autoriser.
- **« HWiNFO non détecté »** : lancer HWiNFO et activer *Shared Memory Support*.
- **Une ligne affiche « — »** : le capteur n'est plus disponible (sa source ne répond pas, ou le capteur a disparu). Si la source répond et que le capteur a changé (autre matériel, autre version de la source), cochez le nouveau capteur dans l'onglet *Capteurs* et choisissez-le à la place de l'ancien dans son bloc.
- **Une valeur affiche OFF** : sa source est décochée (onglet *Système*). La recocher pour la lire.
- **Retirer un favori utilisé par une jauge, un graphique ou une jauge linéaire** : après confirmation, ce bloc affiche *⌖ à choisir* ; dans les autres overlays du profil, quand ils sont affichés.
- **Un capteur coché n'apparaît pas sur l'overlay** : cocher en fait seulement un favori ; placez-le dans un bloc avec *+ Ajouter un capteur…* (onglet *Overlay*). Survolez-le dans l'onglet *Capteurs* pour voir où il est placé.
- **L'icône n'est pas près de l'horloge Windows** : Windows 11 cache les nouvelles icônes. Ouvrir *Paramètres > Personnalisation > Barre des tâches > Autres icônes de la barre d'état système* et activer *CEKOverlay*.
- **Overlay hors écran** (écran débranché, profil venu d'un autre PC) : s'il est en grande partie hors des écrans, ou plus grand que son écran, il est ramené au démarrage dans l'écran qui en montre le plus, sans changer sa taille (la ligne rouge de *Fenêtre et fond* dit s'il dépasse de l'écran). Sa place choisie est gardée : quand l'écran revient, l'overlay y retourne tout seul. Vous pouvez aussi utiliser *Ramener sur l'écran principal* depuis l'icône près de l'horloge Windows.
- **Profil qui n'a pas pu être lu au lancement** : un autre programme (antivirus, sauvegarde, synchronisation) tenait le fichier du profil. L'overlay démarre avec les réglages par défaut et ne les écrit jamais dans un profil. Il relit votre profil tout seul dès qu'il est libéré (pendant 30 secondes) ; sinon, activez-le de nouveau dans l'onglet Profils, ou fermez CEKOverlay et relancez-le.
- **« Votre profil … est illisible : son fichier est abîmé » au démarrage** : le fichier du profil ne peut plus être lu (coupé, modifié à la main). CEKOverlay ouvre un autre profil et laisse le fichier abîmé tel quel. Son nom reste pris : aucun profil nouveau, copié ou importé ne peut remplacer ce fichier.
- **Réglages généraux qui n'ont pas pu être lus au lancement** : même cause pour `cekoverlay_config.json` (langue, sources, raccourci…). CEKOverlay utilise des réglages généraux par défaut et n'écrit pas ce fichier avant sa fermeture : relancez-le dans un instant. Un fichier abîmé est mis de côté (`.illisible-…`) et les réglages s'ouvrent sur l'onglet *Système*, pour cocher de nouveau les sources de capteurs.
- **Taper un nombre à virgule** : dans les champs de nombres (seuils, places), le point et la virgule sont acceptés tous les deux, quel que soit le séparateur décimal choisi.
- **Impossible de déplacer l'overlay** : vérifier que le cadenas est ouvert.
- **La fenêtre des réglages ne s'ouvre pas** : consulter `cekoverlay.log`.
- **« CEKOverlay n'a pas pu démarrer »** : le détail de l'erreur est dans `cekoverlay.log` (le message donne son chemin).
""",
}

# ---------------------------------------------------------------------------
# Langues (anglais par défaut) et formats de date / heure
# ---------------------------------------------------------------------------

SUPPORTED_LANGS = ("en", "fr")
LANGUAGE_NAMES = {"en": "English", "fr": "Français"}
_LANG = "en"

# clé : (anglais, français)
_T = {
    "tip_settings": ("Overlay settings", "Réglages de l'overlay"),
    "tip_profile": ("Profile: {name} (click to switch)", "Profil : {name} (cliquer pour changer)"),
    "drag_row": ("Row {n}", "Ligne {n}"),
    "tip_profile_disabled": ("Close the settings to switch profile", "Fermez les réglages pour changer de profil"),
    "tip_lock": ("Lock position and size", "Verrouiller la position et la taille"),
    "tip_unlock": ("Unlock position and size", "Déverrouiller la position et la taille"),
    "tip_drag_row": ("Hold and drag to move the row", "Maintenir et glisser pour déplacer la ligne"),
    "no_sensor": ("No sensor yet: right-click → Settings…", "Aucun capteur pour l'instant : clic droit → Réglages…"),
    "status_source_down": ("⚠ {name} sensors unavailable", "⚠ Capteurs {name} indisponibles"),
    "status_lhm_down": ("⚠ LibreHardwareMonitor not detected: start it and turn on its web server (Options → Remote Web Server)",
                        "⚠ LibreHardwareMonitor non détecté : lancez-le et activez son serveur web (Options → Remote Web Server)"),
    "status_no_source": ("⚠ No sensor source available (System tab)", "⚠ Aucune source de capteurs disponible (onglet Système)"),
    "status_short_no_hwinfo": ("⚠ HWiNFO missing", "⚠ HWiNFO absent"),
    "status_short_lhm_down": ("⚠ LHM missing", "⚠ LHM absent"),
    "status_short_source_down": ("⚠ {name} missing", "⚠ {name} absent"),
    "status_short_no_source": ("⚠ No source", "⚠ Aucune source"),
    "status_short_no_data": ("⚠ No data", "⚠ Aucune donnée"),
    "status_short_save_failed": ("⚠ Settings not saved", "⚠ Réglages non enregistrés"),
    "status_save_failed": ("⚠ The settings could not be saved ({err}): what you change now will be lost when CEKOverlay closes",
                           "⚠ Les réglages n'ont pas pu être enregistrés ({err}) : ce que vous changez maintenant sera perdu à la fermeture de CEKOverlay"),
    "btn_alert_system": ("System…", "Système…"),
    "tip_alert_system": ("Open the System tab: state of each sensor source", "Ouvrir l'onglet Système : état de chaque source de capteurs"),
    "tip_alert_close": ("Hide this banner (a small ⚠ badge stays while the source is missing)",
                        "Masquer ce bandeau (un petit badge ⚠ reste tant que la source est absente)"),
    "tip_alert_badge": ("Click: System tab", "Clic : onglet Système"),
    "row_animations": ("Animations:", "Animations :"),
    "cb_animations": ("Animated models move", "Les modèles animés bougent"),
    "tip_animations": ("Unchecked: every animated model (gauge, graph, clock, frame, GIF background) shows a still picture and costs nothing. Checked: the animations use at most 10 % of one processor core; beyond that they slow down on their own.", "Décochée : chaque modèle animé (jauge, graphique, horloge, cadre, fond GIF) montre une image fixe et ne coûte rien. Cochée : les animations prennent au plus 10 % d'un cœur du processeur ; au-delà, elles ralentissent toutes seules."),
    "tip_model_btn": ("Every model as a thumbnail, drawn with this block's settings", "Tous les modèles en vignettes, dessinés avec les réglages de ce bloc"),
    "sec_title": ("Title", "Titre"),
    "sec_model": ("Model", "Modèle"),
    "sec_sensor": ("Sensor", "Capteur"),
    "sec_sensor1": ("Sensor 1", "Capteur 1"),
    "sec_sensor2": ("Sensor 2", "Capteur 2"),
    "sec_sensors": ("Sensors", "Capteurs"),
    "sec_frame": ("Frame", "Cadre"),
    "sec_fill": ("Background", "Fond"),
    "sec_image": ("Image", "Image"),
    "row_glow_short": ("Glow:", "Lueur :"),
    "row_details_short": ("Details:", "Détails :"),
    "row_opacity_short": ("Opacity:", "Opacité :"),
    "row_fit_short": ("Fit:", "Ajustement :"),
    "row_zoom_short": ("Zoom:", "Zoom :"),
    "row_dim_short": ("Darkening:", "Assombrissement :"),
    "row_title_place": ("Position:", "Place :"),
    "row_one_color": ("Color:", "Couleur :"),
    "models_window_title": ("Choose a model", "Choisir un modèle"),
    "models_window_hint": ("Each model as a still thumbnail; hover an animated one to see it move; click to choose it.", "Chaque modèle en vignette figée ; survolez un modèle animé pour le voir bouger ; un clic le choisit."),
    "source_full_hwinfo": ("HWiNFO", "HWiNFO"),
    "source_full_win": ("Windows", "Windows"),
    "source_full_lhm": ("LibreHardwareMonitor", "LibreHardwareMonitor"),
    "lbl_lhm_port": ("Port:", "Port :"),
    "tip_lhm_port": ("Port of the LibreHardwareMonitor web server (8085 by default)",
                     "Port du serveur web de LibreHardwareMonitor (8085 par défaut)"),
    "source_state_ok": ("✓ {n} sensors", "✓ {n} capteurs"),
    "source_state_ok_one": ("✓ 1 sensor", "✓ 1 capteur"),
    "source_state_favs": (" · {n} favorite(s)", " · {n} favori(s)"),
    "source_state_empty": ("✓ connected, no sensor yet", "✓ connectée, pas encore de capteur"),
    "source_state_down": ("✕ not detected", "✕ non détectée"),
    "source_state_off": ("— unchecked", "— décochée"),
    "source_state_shown": (" · {n} shown", " · {n} affiché(s)"),
    "source_state_shown_off": (" · {n} shown: OFF on the overlay", " · {n} affiché(s) : OFF sur l'overlay"),
    "value_off": ("OFF", "OFF"),
    "tip_value_off": ("The {name} source is unchecked: this sensor shows OFF on the overlay",
                      "La source {name} est décochée : ce capteur affiche OFF sur l'overlay"),
    "source_state_wait": ("…", "…"),
    "hint_no_source": (
        "No source checked: check at least one source to read sensors. Windows works on every PC; HWiNFO and LibreHardwareMonitor must be installed and running.",
        "Aucune source cochée : cochez au moins une source pour lire des capteurs. Windows fonctionne sur tous les PC ; HWiNFO et LibreHardwareMonitor doivent être installés et lancés.",
    ),
    "hint_sources": (
        "LibreHardwareMonitor: start it as administrator, then in its options turn on Remote Web Server → Run "
        "(same port as here; listen address 127.0.0.1 recommended).\nA source you uncheck is no longer read: "
        "its sensors leave the list, and your favorites from it show OFF on the overlay, without any warning.\nA checked "
        "source that does not answer shows a warning on the overlay.",
        "LibreHardwareMonitor : lancez-le en administrateur, puis dans ses options activez Remote Web Server → Run "
        "(même port qu'ici ; adresse d'écoute 127.0.0.1 conseillée).\nUne source décochée n'est plus lue : "
        "ses capteurs quittent la liste, et vos favoris qui en viennent affichent OFF sur l'overlay, sans message.\nUne "
        "source cochée qui ne répond pas affiche une alerte sur l'overlay.",
    ),
    "status_no_hwinfo": ("⚠ HWiNFO not detected: start HWiNFO and check “Shared Memory Support”", "⚠ HWiNFO non détecté : lancez HWiNFO et cochez « Shared Memory Support »"),
    "status_no_data": ("⚠ HWiNFO connected, but no data received", "⚠ HWiNFO connecté, mais aucune donnée reçue"),
    "dlg_title": ("{name} — Settings", "{name} — Réglages"),
    "tab_sensors": ("Sensors", "Capteurs"),
    "tab_blocks": ("Overlay", "Overlay"),
    # Onglet Overlay : liste à gauche du plan, onglets de l'inspecteur
    "ws_window_item": ("Overlay window and background", "Fenêtre et fond de l'overlay"),
    # « Fenêtre et fond » : clic droit dans le vide du plan
    "btn_window": ("Window and background",
                  "Fenêtre et fond"),
    "ws_crumb": ("Overlay", "Overlay"),
    "tip_ws_crumb": ("Back to the window and background of the overlay", "Revenir à la fenêtre et au fond de l'overlay"),
    "ws_section_overlay": ("Overlay", "Overlay"),
    "ws_section_blocks": ("Blocks", "Blocs"),
    "btn_overlay_manage": ("Manage", "Gérer"),
    "tip_overlay_combo": ("Overlay shown on the screen: choose another one to show it at once.\nShortcut “Next overlay”: System tab.",
                          "Overlay affiché sur l'écran : choisissez-en un autre pour l'afficher aussitôt.\nRaccourci « Overlay suivant » : onglet Système."),
    "tip_overlay_count": ("Overlays of this profile ({n} at most)", "Overlays de ce profil ({n} au plus)"),
    "btn_overlay_new": ("New overlay…", "Nouvel overlay…"),
    "tip_overlay_new": ("New overlay with the buttons, the clock and the date, in the original style, shown at once",
                        "Nouvel overlay avec les boutons, l'horloge et la date, au style d'origine, affiché aussitôt"),
    "btn_dup_more": ("Duplicate…", "Dupliquer…"),
    "tip_overlay_dup": ("Copy of the overlay shown (blocks, background, styles, place), shown at once",
                        "Copie de l'overlay affiché (blocs, fond, styles, place), affichée aussitôt"),
    "btn_rename_more": ("Rename…", "Renommer…"),
    "tip_overlay_rename": ("Rename the overlay shown", "Renommer l'overlay affiché"),
    "tip_overlay_delete": ("Delete the overlay shown (a copy goes to the Recycle Bin)",
                           "Supprimer l'overlay affiché (une copie part à la Corbeille)"),
    "tip_overlay_delete_last": ("The last overlay of a profile cannot be deleted.", "Le dernier overlay d'un profil ne peut pas être supprimé."),
    "tip_overlay_blocked": ("This profile could not be read at startup: its overlays cannot be added, renamed or deleted.",
                            "Ce profil n'a pas pu être lu au lancement : ses overlays ne peuvent être ni ajoutés, ni renommés, ni supprimés."),
    "lbl_overlay_name": ("Overlay name:", "Nom de l'overlay :"),
    "dlg_overlay_new": ("New overlay", "Nouvel overlay"),
    "dlg_overlay_dup": ("Duplicate the overlay", "Dupliquer l'overlay"),
    "dlg_overlay_rename": ("Rename the overlay", "Renommer l'overlay"),
    "dlg_overlay_delete": ("Delete the overlay", "Supprimer l'overlay"),
    "btn_overlay_export": ("Export this overlay…", "Exporter cet overlay…"),
    "btn_overlay_import": ("Import an overlay…", "Importer un overlay…"),
    "tip_overlay_export": ("Saves the overlay shown in a .cekoverlay file (blocks, background, styles, images, the sensors it uses): to keep it or to share it.",
                           "Enregistre l'overlay affiché dans un fichier .cekoverlay (blocs, fond, styles, images, capteurs utilisés) : pour le garder ou le partager."),
    "tip_overlay_import": ("Adds to this profile an overlay from a .cekoverlay file, then shows it.",
                           "Ajoute à ce profil un overlay venu d'un fichier .cekoverlay, puis l'affiche."),
    "dlg_overlay_export": ("Export the overlay", "Exporter l'overlay"),
    "dlg_overlay_import": ("Import an overlay", "Importer un overlay"),
    "filter_cekoverlay": ("CEKOverlay overlay (*.cekoverlay)", "Overlay CEKOverlay (*.cekoverlay)"),
    "msg_overlay_exported": ("Overlay “{name}” exported to:\n{path}", "Overlay « {name} » exporté dans :\n{path}"),
    "msg_overlay_export_failed": ("The overlay could not be exported (details in cekoverlay.log).",
                                  "L'overlay n'a pas pu être exporté (détails dans cekoverlay.log)."),
    "msg_overlay_import_bad": ("This file is not a CEKOverlay overlay, or it cannot be read.",
                               "Ce fichier n'est pas un overlay CEKOverlay, ou il est illisible."),
    "msg_overlay_import_newer": ("This overlay was made by a newer version of CEKOverlay: update CEKOverlay to import it.",
                                 "Cet overlay a été fait par une version plus récente de CEKOverlay : mettez CEKOverlay à jour pour l'importer."),
    "msg_overlay_import_old": ("This overlay was made by an older version of CEKOverlay, whose format is no longer read.",
                               "Cet overlay a été fait par une ancienne version de CEKOverlay, dont le format ne se lit plus."),
    "msg_overlay_import_profile": ("This file is a whole profile: import it from the Profiles tab (Import…).",
                                   "Ce fichier est un profil entier : importez-le depuis l'onglet Profils (Importer…)."),
    "lbl_import_file": ("File: {file}", "Fichier : {file}"),
    "lbl_import_made": ("Made with CEKOverlay {version} · {blocks} block(s) · {images} image(s)",
                        "Fait avec CEKOverlay {version} · {blocks} bloc(s) · {images} image(s)"),
    "lbl_import_sensors": ("Sensors used: {n}", "Capteurs utilisés : {n}"),
    "import_found": ("✔ {n} read on this PC", "✔ {n} lu(s) sur ce PC"),
    "import_matched": ("↻ {n} found under the same name on this PC: {names}",
                       "↻ {n} retrouvé(s) sous le même nom sur ce PC : {names}"),
    "import_missing": ("⌖ {n} not found on this PC: {names}", "⌖ {n} introuvable(s) sur ce PC : {names}"),
    "import_silent": ("{n} from a source that is not answering ({names}): kept as they are",
                      "{n} d'une source qui ne répond pas ({names}) : gardé(s) tel(s) quel(s)"),
    "chk_import_slots": ("Turn the sensors not found into slots to fill (⌖)",
                         "Les capteurs introuvables deviennent des emplacements à remplir (⌖)"),
    "tip_import_slots": ("Checked: each one keeps its place, with its name as label; you choose a sensor of this PC later. Unchecked: they stay placed as they are.",
                         "Coché : chacun garde sa place, avec son nom pour étiquette ; vous choisirez plus tard un capteur de ce PC. Décoché : ils restent placés tels quels."),
    "btn_import": ("Import", "Importer"),
    "overlay_new_name": ("Overlay {n}", "Overlay {n}"),
    "overlay_usb_name": ("USB screen {n}", "Écran USB {n}"),
    "usb_mark": ("▭ USB", "▭ USB"),
    "usb_plan_note": ("Overlay of the USB screen (EXPERIMENTAL): the size of the screen, fixed (one pixel of the overlay is one pixel of the screen). Its background is drawn on black: the screen has no transparency.", "Overlay de l'écran USB (EXPÉRIMENTAL) : la taille de l'écran, fixe (un pixel de l'overlay est un pixel de l'écran). Son fond est dessiné sur du noir : l'écran n'a pas de transparence."),
    "tip_usb_overlay_mark": ("▭ USB: overlay of the USB screen (EXPERIMENTAL), not shown on the PC.", "▭ USB : overlay de l'écran USB (EXPÉRIMENTAL), pas montré sur le PC."),
    "overlay_copy_name": ("{name} (copy)", "{name} (copie)"),
    "msg_overlay_name_empty": ("Give the overlay a name.", "Donnez un nom à l'overlay."),
    "msg_overlay_name_taken": ("An overlay of this profile is already called “{name}”.", "Un overlay de ce profil s'appelle déjà « {name} »."),
    "msg_overlay_max": ("A profile can have at most {n} overlays.", "Un profil a {n} overlays au plus."),
    "msg_overlay_switch_failed": ("The overlay could not be shown (details in cekoverlay.log).",
                                  "L'overlay n'a pas pu être affiché (détails dans cekoverlay.log)."),
    "msg_overlay_delete": ("Delete the overlay “{name}”?\n\nA copy (file “{file}”) goes to the Recycle Bin, just in case.\nThe overlay “{other}” will be shown in its place.",
                           "Supprimer l'overlay « {name} » ?\n\nUne copie (fichier « {file} ») est mise à la Corbeille, au cas où.\nL'overlay « {other} » sera affiché à sa place."),
    "msg_overlay_delete_alarms": ("Its alarms in the Schedule tab ({n}) are deleted too.",
                                  "Ses alarmes de l'onglet Programmation ({n}) sont supprimées aussi."),
    "msg_overlay_copy_failed": ("The copy of the overlay “{name}” could not be written: it is not deleted.",
                                "La copie de l'overlay « {name} » n'a pas pu être écrite : il n'est pas supprimé."),
    "msg_overlay_copy_kept": ("The overlay is deleted. Its copy could not go to the Recycle Bin: it is kept here:\n{path}",
                              "L'overlay est supprimé. Sa copie n'a pas pu aller à la Corbeille : elle est gardée ici :\n{path}"),
    "tip_ws_item_hidden": ("Hidden on the overlay (click the eye to show it).", "Masqué sur l'overlay (cliquez sur l'œil pour l'afficher)."),
    "tip_ws_item_shown": ("Shown on the overlay (click the eye to hide it).", "Affiché sur l'overlay (cliquez sur l'œil pour le masquer)."),
    "shown_on": ("Shown", "Affiché"),
    "shown_off": ("Hidden", "Masqué"),
    "block_hidden_banner": ("This block is hidden on the overlay (its content is kept).", "Ce bloc est masqué sur l'overlay (son contenu est gardé)."),
    "sec_content": ("Content", "Contenu"),
    "sec_layout": ("Layout", "Mise en page"),
    "sec_look": ("Appearance", "Apparence"),
    "sec_display": ("Display", "Affichage"),
    "sec_text": ("Text", "Texte"),
    "sec_style": ("Frame and background", "Cadre et fond"),
    "sec_window": ("Window", "Fenêtre"),
    "sec_background": ("Background", "Fond"),
    "cb_block_border": ("Show the frame", "Afficher le cadre"),
    "row_block_border_width": ("Thickness:", "Épaisseur :"),
    "row_block_radius": ("Corner size:", "Taille des coins :"),
    "row_block_shape": ("Shape:", "Forme :"),
    "shape_round": ("Rounded", "Arrondie"),
    "shape_cut": ("Cut corners", "Coins coupés"),
    "shape_steps": ("Stepped corners", "Coins en gradins"),
    "row_block_line": ("Line:", "Trait :"),
    "line_solid": ("Solid", "Plein"),
    "line_dash": ("Dashes", "Tirets"),
    "line_dot": ("Dotted", "Pointillés"),
    "shape_brackets": ("Corner brackets", "Crochets"),
    "shape_lines": ("Lines", "Filets"),
    "shape_neon_sign": ("Neon sign", "Enseigne néon"),
    "shape_circuit": ("Circuit board", "Circuit imprimé"),
    "shape_fighter_hud": ("Fighter HUD", "HUD de chasseur"),
    "shape_hazard": ("Hazard zone", "Zone de danger"),
    "shape_armor_plate": ("Armor plate", "Plaque blindée"),
    "shape_notches": ("Notches", "Encoches"),
    "shape_hexagonal": ("Hexagonal", "Hexagonal"),
    "shape_sweep": ("Sweep", "Balayage"),
    "shape_glitch": ("Glitch", "Glitch"),
    "shape_hologram": ("Hologram", "Hologramme"),
    "shape_gangway": ("Gangway", "Coursive"),
    "shape_art_deco": ("Art deco", "Art déco"),
    "shape_scrolls": ("Scrolls", "Volutes"),
    "shape_glass": ("Glass", "Verre"),
    "shape_tactical": ("Tactical", "Tactique"),
    "shape_aurora": ("Aurora", "Aurore"),
    "shape_console": ("Console window", "Fenêtre de console"),
    "shape_dashboard": ("Dashboard", "Tableau de bord"),
    "shape_airlock": ("Airlock", "Sas"),
    "shape_carbon": ("Carbon", "Carbone"),
    "tip_corner_tl": ("Cut the top left corner", "Couper le coin en haut à gauche"),
    "tip_corner_tr": ("Cut the top right corner", "Couper le coin en haut à droite"),
    "tip_corner_br": ("Cut the bottom right corner", "Couper le coin en bas à droite"),
    "tip_corner_bl": ("Cut the bottom left corner", "Couper le coin en bas à gauche"),
    "tip_side_top": ("Line at the top", "Filet en haut"),
    "tip_side_right": ("Line on the right", "Filet à droite"),
    "tip_side_bottom": ("Line at the bottom", "Filet en bas"),
    "tip_side_left": ("Line on the left", "Filet à gauche"),
    "cb_gradient": ("Gradient", "Dégradé"),
    "row_block_effects": ("Effects:", "Effets :"),
    "cb_double_border": ("Double line", "Double trait"),
    "cb_shadow": ("Drop shadow", "Ombre portée"),
    "cb_reinforce": ("Corner braces", "Renforts de coin"),
    "tip_reinforce": ("A thicker, lighter bracket on each corner of the frame", "Une équerre plus épaisse et plus claire sur chaque coin du cadre"),
    "cb_rivets": ("Rivets", "Rivets"),
    "tip_rivets": ("A dot in each corner, inside the frame (the content moves away from them)", "Un point dans chaque coin, à l'intérieur du cadre (le contenu s'en écarte)"),
    "cb_accent": ("Accent bar", "Barre d'accent"),
    "tip_accent": ("A bar of this color on the left, inside the block (the content starts after it)", "Une barre de cette couleur à gauche, dans le bloc (le contenu commence après elle)"),
    "tip_glow_color": ("Glow color (the frame color until you choose one)",
                       "Couleur de la lueur (celle du cadre tant qu'on n'en choisit pas)"),
    "row_text_glow": ("Text glow:", "Lueur du texte :"),
    "cb_text_halo": ("Dark halo", "Halo sombre"),
    "row_text_shadow": ("Text shadow:", "Ombre du texte :"),
    "cb_text_hard_shadow": ("Hard shadow", "Ombre dure"),
    "tip_text_hard_shadow": ("A darker copy of the text, shifted down and to the right, without blur (replaces the glow)", "Un double plus foncé du texte, décalé en bas à droite, sans flou (remplace la lueur)"),
    "tip_text_halo": ("A dark halo instead of a glow of the text color: keeps a light text readable on a light background", "Un halo sombre au lieu d'une lueur de la couleur du texte : garde un texte clair lisible sur un fond clair"),
    "clock_style_text": ("Text", "Texte"),
    "clock_style_seg7": ("7-segment display", "Afficheur à 7 segments"),
    "clock_style_analog": ("Hands (analog)", "À aiguilles"),
    "clock_style_nixie": ("Nixie tubes", "Tubes Nixie"),
    "clock_style_scope": ("Scope", "Viseur"),
    "clock_style_neon_sign": ("Neon sign", "Enseigne néon"),
    "clock_style_dot_matrix": ("Dot matrix", "Matrice de points"),
    "clock_style_flaps": ("Split flaps", "Volets"),
    "clock_style_cockpit_watch": ("Cockpit watch", "Montre de bord"),
    "clock_style_rings": ("Rings", "Anneaux"),
    "clock_style_solar_system": ("Solar system", "Système solaire"),
    "clock_style_heading_tape": ("Heading tape", "Ruban de cap"),
    "clock_style_rollers": ("Rollers", "Rouleaux"),
    "clock_style_poster": ("Poster", "Affiche"),
    "clock_style_day_night": ("Day and night", "Jour et nuit"),
    "clock_style_mission": ("Mission", "Mission"),
    "clock_local": ("LOCAL TIME", "HEURE LOCALE"),
    "clock_day": ("DAY", "JOUR"),
    "clock_week": ("WK", "SEM"),
    "row_clock_in_date": ("Date:", "Date :"),
    "cb_clock_in_date": ("Date in the clock", "Date dans l'horloge"),
    "tip_clock_in_date": ("This model writes the date, in the date format of the System tab.", "Ce modèle écrit la date, au format de la date de l'onglet Système."),
    "row_clock_daylight": ("Sunrise and sunset:", "Lever et coucher :"),
    "tip_clock_daylight": ("Hours when the sun rises and sets on the dial; the moon crosses the sky the rest of the time.", "Heures du lever et du coucher du soleil sur le cadran ; la lune traverse le ciel le reste du temps."),
    "row_clock_numerals": ("Dial numbers:", "Chiffres du cadran :"),
    "clock_num_none": ("None", "Aucun"),
    "clock_num_4": ("12, 3, 6, 9", "12, 3, 6, 9"),
    "clock_num_12": ("All", "Tous"),
    "row_clock_date_window": ("Date:", "Date :"),
    "cb_clock_date_window": ("Date window at 3 o'clock", "Guichet de date à 3 h"),
    "row_clock_second": ("Second hand:", "Trotteuse :"),
    "lbl_clock_second": ("shown with the seconds", "affichée avec les secondes"),
    "row_clock_face": ("Dial:", "Cadran :"),
    "row_clock_base": ("Panel:", "Socle :"),
    "row_clock_scope_bg": ("Scope background:", "Fond du viseur :"),
    "row_clock_ghost": ("Unlit digits:", "Chiffres éteints :"),
    "row_clock_ticks_off": ("Unlit ticks:", "Graduations éteintes :"),
    "cb_clock_show_color": ("Show, color", "Afficher, couleur"),
    "tip_clock_italic": ("Slanted text; the 7-segment display leans like a real one", "Texte penché ; l'afficheur à 7 segments s'incline comme un vrai"),
    "row_clock_weights": ("Digits:", "Chiffres :"),
    "cb_clock_light_minutes": ("Thinner minutes and seconds", "Minutes et secondes plus fines"),
    "tip_clock_light_minutes": ("The hours stay as chosen (bold or not), the minutes and seconds are thinner", "Les heures restent comme choisi (gras ou non), les minutes et les secondes sont plus fines"),
    "cb_clock_gradient": ("From top to bottom, to", "Du haut vers le bas, vers"),
    "row_clock_outline": ("Outline:", "Contour :"),
    "row_clock_seg_off": ("Unlit segments:", "Segments éteints :"),
    "tip_clock_seg_off": ("Unlit segments stay faintly visible, like a real display (0 % = hidden)", "Les segments éteints restent à peine visibles, comme sur un vrai afficheur (0 % = cachés)"),
    "row_clock_plate": ("Plate:", "Plaque :"),
    "cb_clock_plate": ("Plate behind the digits (LCD)", "Plaque derrière les chiffres (LCD)"),
    "tip_clock_plate": ("A colored plate behind the digits, like a liquid crystal display: choose dark digits", "Une plaque de couleur derrière les chiffres, comme un écran à cristaux liquides : choisissez des chiffres sombres"),
    "cb_block_fill": ("Show the background", "Afficher le fond"),
    # Place du titre, la même pour tous les types de blocs (onglet Contenu)
    "title_pos_above": ("Above", "Au-dessus"),
    "title_pos_below": ("Below", "En dessous"),
    "title_pos_inset": ("In the frame", "Dans le cadre"),
    "title_pos_tab": ("As a tab", "En onglet"),
    "title_pos_slant": ("On a slanted tab", "Sur un onglet en biais"),
    "title_pos_pill": ("On a pill", "Sur une pastille"),
    "title_pos_side": ("On the side", "Sur le côté"),
    "title_align_auto": ("Like the lines", "Comme les lignes"),
    "icon_none": ("No icon", "Aucune"),
    "icon_cpu": ("Processor", "Processeur"),
    "icon_gpu": ("Graphics card", "Carte graphique"),
    "icon_ram": ("Memory", "Mémoire"),
    "icon_disk": ("Disk", "Disque"),
    "icon_network": ("Network", "Réseau"),
    "icon_fan": ("Fan", "Ventilateur"),
    "icon_temp": ("Temperature", "Température"),
    "icon_power": ("Power", "Puissance"),
    "icon_fps": ("Frames per second", "Images/s"),
    "icon_freq": ("Frequency", "Fréquence"),
    "icon_board": ("Motherboard", "Carte mère"),
    "icon_drop": ("Drop (liquid cooling)", "Goutte (watercooling)"),
    "icon_clock": ("Clock", "Horloge"),
    "icon_volt": ("Voltage", "Tension"),
    "tip_item_icon": ("Icon in front of the name, in this block", "Icône devant le nom, dans ce bloc"),
    "hint_inset_needs_border": ("To show the title in the frame, turn on the frame in “Frame and background”.", "Pour afficher le titre dans le cadre, activez le cadre dans « Cadre et fond »."),
    "hint_tab_needs_border": ("In the frame, on a tab or on a pill: turn on the frame in “Frame and background”", "Dans le cadre, sur un onglet ou sur une pastille : activez le cadre dans « Cadre et fond »"),
    "tip_title_color": ("Title color", "Couleur du titre"),
    "btn_title_color_default": ("Default", "Par défaut"),
    "tip_title_color_default": ("Back to the default title color", "Revenir à la couleur du titre par défaut"),

    "btn_ws_add": ("Add a block", "Ajouter un bloc"),
    "tip_ws_add": (
        "Sensor block, image block, text block, gauge, linear gauge, graph, clock, date or buttons: placed below the others, at the size of its content.",
        "Bloc de capteurs, bloc image, bloc de texte, jauge, jauge linéaire, graphique, horloge, date ou boutons : posé sous les autres, à la taille de son contenu.",
    ),
    "btn_fit_view": ("Show the whole plan", "Voir tout le plan"),
    "chk_plan_grid": ("Show grid", "Afficher la grille"),
    "tip_plan_grid": ("Show the grid of the plan and the frame of the overlay: dragged blocks and arrows go onto its lines (Alt: to the pixel). Unchecked: blocks move to the pixel, and the plan looks like the overlay on the screen.", "Montrer la grille du plan et le cadre de l'overlay : glisser et flèches posent les blocs sur ses lignes (Alt : au pixel). Décochée : les blocs bougent au pixel, et le plan ressemble à l'overlay à l'écran."),
    "tip_ws_list_grip": (
        "Drag to widen or narrow the list (the width is remembered).\nDouble-click: back to the usual width.",
        "Tirez pour élargir ou rétrécir la liste (la largeur est retenue).\nDouble-clic : retour à la largeur habituelle.",
    ),
    "tip_ws_insp_grip": (
        "Drag to share the room between the plan and the settings (remembered).\nDouble-click: narrowest settings.",
        "Tirez pour partager la place entre le plan et les réglages (retenu).\nDouble-clic : réglages au plus étroit.",
    ),
    "ws_multi_hint": (
        "Drag one of them on the plan to move them together (arrows too). Their content and style are set one block at a time.",
        "Glissez l'un d'eux sur le plan pour les déplacer ensemble (les flèches aussi). Leur contenu et leur style se règlent un bloc à la fois.",
    ),
    "tip_plan_help": ("What you can do on the plan", "Ce qu'on peut faire sur le plan"),
    "plan_help_title": ("On the plan", "Sur le plan"),
    "help_col_gesture": ("Gesture", "Geste"),
    "help_col_effect": ("Effect", "Effet"),
    "plan_help_drag": ("Drag|Move a block (it stays where you drop it, even over other blocks)", "Glisser|Déplacer un bloc (il reste où on le lâche, même sur d'autres blocs)"),
    "plan_help_frame": ("Corner of the overlay frame|Zoom the whole overlay (also on the desktop); right and bottom edges: room", "Coin du cadre de l'overlay|Zoomer tout l'overlay (aussi sur le bureau) ; bords droit et bas : de la place"),
    "plan_help_corner": ("Yellow corner|Change the size of a block", "Coin jaune|Changer la taille d'un bloc"),
    "plan_help_dblclick": ("Double-click|Fit the block to its content (not a block with a zoom)", "Double-clic|Ajuster le bloc à son contenu (sauf un bloc à zoom)"),
    "plan_help_multi": ("Ctrl + click, rectangle, Ctrl + A|Select several blocks", "Ctrl + clic, rectangle, Ctrl + A|Choisir plusieurs blocs"),
    "plan_help_arrows": ("Arrows|Move to the next grid line (grid hidden: by one pixel)", "Flèches|Aller à la ligne suivante de la grille (grille cachée : d'un pixel)"),
    "plan_help_shift_arrows": ("Shift + arrows|Change the size (a block with a zoom: ± 5 % of zoom, ± 1 % with Alt)", "Maj + flèches|Changer la taille (un bloc à zoom : ± 5 % de zoom, ± 1 % avec Alt)"),
    "plan_help_alt": ("Alt + drag, Alt + arrows|To the pixel, even with the grid shown", "Alt + glisser, Alt + flèches|Au pixel près, même grille montrée"),
    "plan_ctx_bg_lock": ("Lock the background image", "Verrouiller l'image de fond"),
    "tip_plan_bg_lock": ("A click on the background image no longer selects it: blocks are easier to select over it.", "Un clic sur l'image de fond ne la choisit plus : les blocs posés dessus se choisissent plus facilement."),
    "tip_plan_grid_step": ("Grid spacing, in pixels of the overlay: blocks snap to its lines.", "Pas de la grille, en pixels de l'overlay : les blocs s'aimantent à ses lignes."),
    "plan_help_align": ("Align ▾, Distribute ▾|Several blocks selected: line them up on the thick-outlined block, equal gaps", "Aligner ▾, Espacer ▾|Plusieurs blocs choisis : les aligner sur le bloc au trait épais, écarts égaux"),
    "plan_help_tab": ("Tab, Shift + Tab|Next / previous block", "Tab, Maj + Tab|Bloc suivant / précédent"),
    "plan_help_delete": ("Delete|Delete the selected blocks", "Suppr|Supprimer les blocs choisis"),
    "plan_help_dup": ("Ctrl + D|Duplicate", "Ctrl + D|Dupliquer"),
    "plan_help_lock": ("Ctrl + L|Lock / unlock the selected blocks", "Ctrl + L|Verrouiller / déverrouiller les blocs choisis"),
    "plan_help_style": ("Ctrl + Shift + C, Ctrl + Shift + V|Copy the style, paste the frame and background", "Ctrl + Maj + C, Ctrl + Maj + V|Copier le style, coller le cadre et le fond"),
    "plan_help_zoom": ("Ctrl + wheel, − / +|Zoom", "Ctrl + molette, − / +|Zoom"),
    "plan_help_pan": ("Middle button, wheel|Move the view (zoomed plan)", "Bouton du milieu, molette|Déplacer la vue (plan zoomé)"),
    "plan_help_menu": ("Right-click|Menu of the block (hide, fit, duplicate, lock, style, delete); outside the blocks: window and background, add a block, frame the overlay, see the whole plan", "Clic droit|Menu du bloc (masquer, ajuster, dupliquer, verrouiller, style, supprimer) ; hors des blocs : fenêtre et fond, ajouter un bloc, cadrer l'overlay, voir tout le plan"),
    "tip_zoom_in": ("Zoom in (hold to keep zooming; the overlay stays in the middle; also Ctrl + wheel)", "Zoomer (maintenir pour continuer ; l'overlay reste au milieu ; aussi Ctrl + molette)"),
    "tip_zoom_out": ("Zoom out (hold to keep zooming; the overlay stays in the middle)", "Dézoomer (maintenir pour continuer ; l'overlay reste au milieu)"),
    "tip_zoom_pct": ("Zoom of the plan, in real size: 100 % = the blocks as big as on the overlay (from 25 % to 400 %). Click: back to 100 %.", "Zoom du plan, en taille réelle : 100 % = les blocs aussi grands que sur l'overlay (de 25 % à 400 %). Un clic : retour à 100 %."),
    "btn_fit_overlay": ("Frame the overlay", "Cadrer l'overlay"),
    "chk_ws_tips": ("Tooltips", "Bulles d'aide"),
    "tip_ws_tips": ("Tooltips of the Overlay tab (unchecked: none)",
                    "Bulles d'aide de l'onglet Overlay (décochée : aucune)"),
    "plan_screen_target": ("Overlay {w} × {h}", "Overlay {w} × {h}"),
    "plan_tag_hidden": ("(hidden)", "(masqué)"),
    "plan_tag_nosensor": ("choose a sensor →", "choisissez un capteur →"),
    "plan_tag_empty": ("(empty)", "(vide)"),
    "cb_block_show_title": ("Show the title", "Afficher le titre"),
    "row_block_rows": ("Rows:", "Lignes :"),
    "rows_left": ("On the left", "À gauche"),
    "rows_center": ("In the center", "Au centre"),
    "rows_right": ("On the right", "À droite"),
    "rows_spread": ("Spread out", "Étalées"),
    "tip_block_rows": ("Where the lines of sensors go in the width of the block. On the left, in the center, on the right: name, value and unit stay in aligned columns, and the whole group is placed there (the title follows). Spread out: the names on the left, the values against the right edge.", "Où se placent les lignes de capteurs dans la largeur du bloc. À gauche, au centre, à droite : nom, valeur et unité restent en colonnes alignées, et tout le groupe se place là (le titre suit). Étalées : les noms à gauche, les valeurs contre le bord droit."),
    "block_size_short": ("{w} × {h}", "{w} × {h}"),
    "block_to_place": ("to place", "à placer"),
    "plan_target": ('Overlay size:', "Taille de l'overlay :"),
    "plan_size_w": ("W", "L"),
    "btn_frame_blocks": ("Fit frame to blocks", "Cadre aux blocs"),
    "tip_frame_blocks": ("The overlay follows its blocks again", "L'overlay suit de nouveau ses blocs"),
    "btn_frame_image": ("Fit frame to background image", "Cadre à l'image de fond"),
    "tip_frame_image": ("The overlay takes the size of its background image (placed in the corner)",
                        "L'overlay prend la taille de son image de fond (posée dans le coin)"),
    "plan_free_too_big": ('⚠ The overlay is larger than its screen ({w} × {h} px usable): what goes past the screen cannot be seen. Make it smaller with the corner of its frame.', "⚠ L'overlay est plus grand que son écran ({w} × {h} px utiles) : ce qui dépasse de l'écran ne se voit pas. Rapetissez-le avec le coin de son cadre."),
    "plan_size_h": ("H", "H"),
    "tip_plan_size": ('The real size of the overlay in pixels (32 to 7680). Typing a size fixes it; the corner of its frame zooms everything, its right and bottom edges give room.', "La vraie taille de l'overlay en pixels (de 32 à 7680). Y écrire une taille la fixe ; le coin de son cadre zoome tout, ses bords droit et bas donnent de la place."),
    "plan_overlay_zone": ("overlay", "overlay"),
    "btn_fit_block": ("⤢  Fit", "⤢  Ajuster"),
    "btn_fit_block_over": ("⚠  Fit", "⚠  Ajuster"),
    "tip_fit_block_none": ("Select one block, on the plan or in the list, to fit it to its content (several blocks: in the panel on the right).",
                           "Choisissez un bloc, sur le plan ou dans la liste, pour l'ajuster à son contenu (plusieurs blocs : dans le panneau de droite)."),
    "tip_fit_block": (
        "Gives the block the size its content needs (double-click on the block does the same).",
        "Donne au bloc la taille dont son contenu a besoin (un double-clic sur le bloc fait la même chose).",
    ),
    "tip_fit_block_over": (
        "The content of this block no longer fits in it (⚠ in the list). Click to give the block the size "
        "its content needs (double-click on the block does the same).",
        "Le contenu de ce bloc n'y tient plus (⚠ dans la liste). Cliquez pour donner au bloc la taille dont son "
        "contenu a besoin (un double-clic sur le bloc fait la même chose).",
    ),
    "plan_n_selected": ("{n} blocks selected", "{n} blocs choisis"),
    "plan_ctx_hide": ("Hide on the overlay", "Masquer sur l'overlay"),
    "plan_ctx_hide_n": ("Hide these {n} blocks on the overlay", "Masquer ces {n} blocs sur l'overlay"),
    "plan_ctx_show": ("Show on the overlay", "Afficher sur l'overlay"),
    "plan_ctx_show_n": ("Show these {n} blocks on the overlay", "Afficher ces {n} blocs sur l'overlay"),
    "plan_ctx_fit": ("Fit to its content", "Ajuster à son contenu"),
    "plan_ctx_default_n": ("↺  Zoom 100 % for these {n} blocks", "↺  Zoom 100 % pour ces {n} blocs"),
    "btn_fit_default": ("↺  Zoom 100 %", "↺  Zoom 100 %"),
    "tip_fit_default": ("Block zoom back to 100 %: the size of its content.", "Zoom du bloc remis à 100 % : la taille de son contenu."),
    "plan_ctx_fit_n": ("Fit these {n} blocks to their content", "Ajuster ces {n} blocs à leur contenu"),
    "bb_lock": ("Lock",
               "Verrouiller"),
    "bb_unlock": ("Unlock",
                 "Déverrouiller"),
    "tip_bb_lock": ("Lock this block: it can no longer be moved, resized or deleted; its content and style can still be changed, and it can be hidden (Ctrl + L).",
                   "Verrouiller ce bloc : il ne peut plus être déplacé, redimensionné ni supprimé ; son contenu et son style restent réglables, et on peut le masquer (Ctrl + L)."),
    "tip_bb_unlock": ("Unlock this block: it can be moved, resized and deleted again (Ctrl + L).",
                     "Déverrouiller ce bloc : il peut de nouveau être déplacé, redimensionné et supprimé (Ctrl + L)."),
    "bb_style": ("Style",
                "Style"),
    "tip_bb_style": ("Copy the style of this block, or paste a copied style onto it.",
                    "Copier le style de ce bloc, ou y coller un style copié."),
    "plan_ctx_lock": ("Lock this block",
                     "Verrouiller ce bloc"),
    "plan_ctx_lock_n": ("Lock these {n} blocks",
                       "Verrouiller ces {n} blocs"),
    "plan_ctx_unlock": ("Unlock this block",
                       "Déverrouiller ce bloc"),
    "plan_ctx_unlock_n": ("Unlock these {n} blocks",
                         "Déverrouiller ces {n} blocs"),
    "ws_lock_all": ("Lock all the blocks",
                   "Tout verrouiller"),
    "ws_unlock_all": ("Unlock all the blocks",
                     "Tout déverrouiller"),
    "tip_ws_item_locked": ("Locked block (click the padlock to unlock it).",
                          "Bloc verrouillé (un clic sur le cadenas le déverrouille)."),
    "tip_ws_item_unlocked": ("Click the padlock to lock this block.",
                            "Un clic sur le cadenas verrouille ce bloc."),
    "tip_locked_no_delete": ("Locked block: unlock it to delete it.",
                            "Bloc verrouillé : le déverrouiller pour le supprimer."),
    "tip_locked_no_fit": ("Locked block: its size does not change.",
                         "Bloc verrouillé : sa taille ne change pas."),
    "hint_locked_place": ("Locked block: its place and size are held. Its content and style can still be changed.",
                         "Bloc verrouillé : sa place et sa taille sont tenues. Son contenu et son style restent réglables."),
    "tip_arrange_locked": ("The blocks that would move are locked.",
                          "Les blocs qui bougeraient sont verrouillés."),
    "tip_arrange_zoom": ("A block with a zoom keeps its proportions: use “Same width” or “Same height”.",
                        "Un bloc à zoom garde ses proportions : prenez « Même largeur » ou « Même hauteur »."),
    "toast_locked_n": ("{n} locked block(s) stayed in place.",
                      "{n} bloc(s) verrouillé(s) resté(s) en place."),
    "toast_locked_none": ("Locked block: it stays in place. Unlock it to move, resize or delete it (Ctrl + L).",
                         "Bloc verrouillé : il reste en place. Le déverrouiller pour le déplacer, le redimensionner ou le supprimer (Ctrl + L)."),
    "style_head": ("Copied style: “{name}”",
                  "Style copié : « {name} »"),
    "style_head_none": ("No style copied yet",
                       "Aucun style copié"),
    "style_copy": ("Copy the style",
                  "Copier le style"),
    "style_paste_frame": ("Paste the frame and background",
                         "Coller le cadre et le fond"),
    "style_paste_all": ("Paste the whole look",
                       "Coller tout l'aspect"),
    "tip_style_nothing": ("Copy the style of a block first.",
                         "Copier d'abord le style d'un bloc."),
    "tip_style_other_type": ("The whole look is pasted only between blocks of the same type as “{name}”.",
                            "Tout l'aspect ne se colle qu'entre blocs du même type que « {name} »."),
    "plan_ctx_delete_n": ("Delete these {n} blocks", "Supprimer ces {n} blocs"),
    "tip_bb_duplicate": ("Adds a copy of the selected blocks (Ctrl + D)", "Ajoute une copie des blocs choisis (Ctrl + D)"),
    "tip_bb_no_duplicate": ("Only one block of this type per overlay", "Un seul bloc de ce type par overlay"),
    "bb_align": ("Align", "Aligner"),
    "tip_bb_align": (
        "Lines up the selected blocks on the reference block (thick outline: the last one clicked), or gives them its width, height or size. One Undo puts everything back.",
        "Aligne les blocs choisis sur le bloc de référence (trait épais : le dernier cliqué), ou leur donne sa "
        "largeur, sa hauteur ou sa taille. Un seul Défaire remet tout."),
    "bb_space": ("Distribute", "Espacer"),
    "tip_bb_space": (
        "Puts the same gap between the selected blocks; the two end blocks stay in place. One Undo puts everything back.",
        "Met le même écart entre les blocs choisis ; les deux blocs des bouts restent en place. Un seul Défaire "
        "remet tout."),
    "arrange_head": ("On “{name}” (thick outline)", "Sur « {name} » (trait épais)"),
    "arrange_left": ("Left edges", "Bords gauches"),
    "arrange_hcenter": ("Centers, one above the other", "Centres, l'un sous l'autre"),
    "arrange_right": ("Right edges", "Bords droits"),
    "arrange_top": ("Top edges", "Bords du haut"),
    "arrange_vcenter": ("Middles, side by side", "Milieux, côte à côte"),
    "arrange_bottom": ("Bottom edges", "Bords du bas"),
    "arrange_width": ("Same width", "Même largeur"),
    "arrange_height": ("Same height", "Même hauteur"),
    "arrange_size": ("Same size", "Même taille"),
    "space_head": ("The two end blocks stay in place", "Les deux blocs des bouts restent en place"),
    "space_h": ("Same gap from left to right", "Même écart de gauche à droite"),
    "space_v": ("Same gap from top to bottom", "Même écart de haut en bas"),
    "tip_arrange_same": ("Already done", "Déjà fait"),
    "tip_arrange_out": ("Not possible: a block would go off the plan", "Impossible : un bloc sortirait du plan"),
    "tip_bb_delete": ("Deletes the selected blocks (Delete key; Undo brings them back)",
                      "Supprime les blocs choisis (touche Suppr ; Défaire les remet)"),
    "plan_empty_hint": ("This overlay has no block yet.", "Cet overlay n'a encore aucun bloc."),
    "tip_overlay_more": ("New, duplicate, rename, delete, export or import an overlay", "Nouvel overlay, dupliquer, renommer, supprimer, exporter ou importer"),
    "plan_ctx_duplicate": ("Duplicate", "Dupliquer"),
    "plan_ctx_duplicate_n": ("Duplicate these {n} blocks", "Dupliquer ces {n} blocs"),
    "block_copy_word": ("copy", "copie"),
    "tip_dup_full_gauge": ("Limit reached: {n} gauges at most per overlay. Delete one to duplicate this one.", "Limite atteinte : {n} jauges au plus par overlay. Supprimez-en une pour dupliquer celle-ci."),
    "tip_dup_full_graph": ("Limit reached: {n} graphs at most per overlay. Delete one to duplicate this one.", "Limite atteinte : {n} graphiques au plus par overlay. Supprimez-en un pour dupliquer celui-ci."),
    "tip_dup_full_linear": ("Limit reached: {n} linear gauges at most per overlay. Delete one to duplicate this one.", "Limite atteinte : {n} jauges linéaires au plus par overlay. Supprimez-en une pour dupliquer celle-ci."),
    "row_block_sensors": ("Sensors:", "Capteurs :"),
    "btn_block_item_remove": ("Remove", "Retirer"),
    "block_buttons": ("Buttons", "Boutons"),
    "block_clock": ("Clock", "Horloge"),
    "block_date": ("Date", "Date"),
    "block_kind_name": ("{kind}: {name}", "{kind} : {name}"),
    "key_duplicate": ("Ctrl+D", "Ctrl+D"),
    "key_lock": ("Ctrl+L", "Ctrl+L"),
    "key_copy_style": ("Ctrl+Shift+C", "Ctrl+Maj+C"),
    "key_paste_frame": ("Ctrl+Shift+V", "Ctrl+Maj+V"),
    "block_untitled": ("Untitled block", "Bloc sans titre"),
    "block_new_title": ("New block", "Nouveau bloc"),
    "block_item_hidden": ("(hidden)", "(masqué)"),
    "block_hint_buttons": (
        "The settings button (gear), the padlock and the profile button. You can hide this block (“Shown” / “Hidden”): the settings stay available with a right-click on the overlay and with the CEKOverlay icon next to the Windows clock. Hidden, the icons can appear when the mouse is over the overlay.",
        "La roue crantée des réglages, le cadenas et le bouton des profils. Vous pouvez masquer ce bloc (« Affiché » / « Masqué ») : les réglages restent accessibles par un clic droit sur l'overlay et par l'icône CEKOverlay près de l'horloge Windows. Masqué, ses icônes peuvent apparaître au survol de la souris.",
    ),
    "block_hint_single": (
        "One block of this type per overlay. Hide it (“Shown” / “Hidden”), or delete it (right-click, Delete key): “+ Add a block” brings it back.",
        "Un seul bloc de ce type par overlay. Masquez-le (« Affiché » / « Masqué »), ou supprimez-le (clic droit, "
        "touche Suppr) : « + Ajouter un bloc » le remet.",
    ),
    "row_block_align": ("Alignment:", "Alignement :"),
    "row_block_direction": ("Direction:", "Sens :"),
    # Place d'un bloc
    "free_px": ("≈ {w} × {h} px", "≈ {w} × {h} px"),
    "layer_back": ("Back", "Arrière-plan"),
    "layer_front": ("Front", "Premier plan"),
    "plan_ctx_front": ("Bring to front", "Mettre au premier plan"),
    "plan_ctx_back": ("Send to back", "Mettre à l'arrière-plan"),
    "tip_layer_back": ("Under the other blocks (a background, a decoration).", "Sous les autres blocs (un fond, un décor)."),
    "tip_layer_front": ("Over the other blocks (a logo, a label).", "Par-dessus les autres blocs (un logo, une étiquette)."),
    "lbl_free_x": ("X", "X"),
    "lbl_free_y": ("Y", "Y"),
    "tip_free_x": ("Distance from the left edge of the overlay, in pixels.", "Distance depuis le bord gauche de l'overlay, en pixels."),
    "tip_free_y": ("Distance from the top edge of the overlay, in pixels.", "Distance depuis le bord du haut de l'overlay, en pixels."),
    "dir_horizontal": ("Horizontal", "Horizontal"),
    "dir_vertical": ("Vertical (stacked)", "Vertical (empilé)"),
    "tip_block_vertical": ("Vertical: the buttons are stacked (gear on top, then padlock, then Profiles button).", "Vertical : les boutons sont empilés (roue crantée en haut, puis cadenas, puis bouton Profils)."),
    "align_left": ("Left", "À gauche"),
    "align_center": ("Centered", "Centré"),
    "align_right": ("Right", "À droite"),
    "row_preview": ("Preview:", "Aperçu :"),
    "row_date_weekday": ("Day of the week:", "Jour de la semaine :"),
    "cb_date_weekday": ("Show the day before the date", "Afficher le jour devant la date"),
    "row_date_format": ("Date format:", "Format de la date :"),
    "date_fmt_dmy": ("DD/MM/YYYY", "JJ/MM/AAAA"),
    "date_fmt_mdy": ("MM/DD/YYYY", "MM/JJ/AAAA"),
    "date_fmt_ymd": ("YYYY-MM-DD", "AAAA-MM-JJ"),
    "block_gauge": ("Gauge", "Jauge"),
    "menu_add_sensors_block": ("Sensor block", "Bloc de capteurs"),
    "menu_add_gauge_block": ("Gauge", "Jauge"),
    "menu_add_graph_block": ("Graph", "Graphique"),
    "menu_add_clock_block": ("Clock", "Horloge"),
    "menu_add_date_block": ("Date", "Date"),
    "menu_add_buttons_block": ("Buttons (settings, padlock, profile)", "Boutons (réglages, cadenas, profil)"),
    "menu_add_linear_block": ("Linear gauge", "Jauge linéaire"),
    "block_linear": ("Linear gauge", "Jauge linéaire"),
    "placed_linear": ("linear gauge", "jauge linéaire"),
    "linear_style_bar": ("Bar", "Barre"),
    "linear_style_segments": ("Segments", "Segments"),
    "linear_style_gradient": ("Gradient", "Dégradé"),
    "linear_style_thermo": ("Thermometer", "Thermomètre"),
    "linear_style_ruler": ("Ruler", "Règle"),
    "linear_style_slim": ("Slim + marker", "Fine + repère"),
    "row_linear_orientation": ("Orientation:", "Orientation :"),
    "linear_ori_horizontal": ("Horizontal", "Horizontale"),
    "linear_ori_vertical": ("Vertical", "Verticale"),
    "cb_linear_bounds": ("Min / max", "Min / max"),
    "hint_linear": (
        "The colors you choose are always used; only “Color by threshold” turns the gauge orange, then red, past its "
        "values. After changing the orientation, give the block a matching shape on the plan (⤢ Fit).",
        "Les couleurs choisies sont toujours utilisées ; seule la case Couleur selon seuil fait passer la jauge à "
        "l'orange, puis au rouge, au-delà de ses valeurs. Après un changement d'orientation, donnez au bloc une forme "
        "adaptée sur le plan (⤢ Ajuster).",
    ),
    "block_graph": ("Graph", "Graphique"),
    "placed_graph": ("graph", "graphique"),
    "graph_style_line": ("Line", "Ligne"),
    "graph_style_area": ("Area", "Aire"),
    "graph_style_bars": ("Bars", "Barres"),
    "graph_style_step": ("Steps", "Escalier"),
    "graph_style_minimal": ("Minimal (value on the right)", "Minimal (valeur à droite)"),
    "graph_style_thresholds": ("Thresholds", "Seuils"),
    "graph_style_neon": ("Neon", "Néon"),
    "graph_style_oscilloscope": ("Oscilloscope", "Oscilloscope"),
    "graph_style_monitor": ("Monitor", "Moniteur"),
    "graph_style_polar_radar": ("Polar radar", "Radar polaire"),
    "graph_style_equalizer": ("Equalizer", "Égaliseur"),
    "graph_style_mirror": ("Mirror", "Miroir"),
    "graph_style_terminal": ("Terminal", "Terminal"),
    "graph_style_hud_tape": ("HUD tape", "Ruban HUD"),
    "graph_style_tactical": ("Tactical", "Tactique"),
    "graph_style_hologram": ("Hologram", "Hologramme"),
    "graph_style_constellation": ("Constellation", "Constellation"),
    "graph_style_candles": ("Candles", "Bougies"),
    "graph_style_relief": ("Relief", "Relief"),
    "graph_style_comet": ("Comet", "Comète"),
    "graph_style_variometer": ("Variometer", "Variomètre"),
    "row_graph_duration": ("Duration shown:", "Durée affichée :"),
    "dur_seconds": ("{n} s", "{n} s"),
    "dur_minutes": ("{n} min", "{n} min"),
    "row_graph_show": ("Show:", "Afficher :"),
    "cb_graph_value": ("Current value", "Valeur actuelle"),
    "cb_graph_grid": ("Grid", "Grille"),
    "lbl_graph_color": ("Curve", "Courbe"),
    "cb_graph_auto": ("Automatic", "Automatique"),
    "tip_auto_range": ("Automatic: a gauge goes from 0 to a round value above the highest value seen since the overlay was started (212 → 250); a graph follows the values it shows.", "Automatique : une jauge va de 0 à une valeur ronde au-dessus de la plus haute vue depuis le lancement de l'overlay (212 → 250) ; un graphique suit les valeurs qu'il affiche."),
    "tip_gauge_bounds": ("Writes the bottom and top of the scale at the ends of the gauge. “Number only”: the lowest and highest values seen since start.", "Écrit le bas et le haut de l'échelle aux bouts de la jauge. « Chiffre seul » : la valeur la plus basse et la plus haute vues depuis le lancement."),
    "graph_waiting": ("Waiting for values…", "En attente de valeurs…"),
    "hint_graph_history": (
        "The sensor sources keep no history: the curve starts when the overlay is started (up to 10 minutes are kept, for "
        "your favorites and the sensors of the graphs). Automatic min / max follow the values shown.",
        "Les sources de capteurs ne gardent pas d'historique : la courbe commence au lancement de l'overlay (jusqu'à 10 minutes "
        "gardées, pour vos favoris et les capteurs des graphiques). Le min / max automatique suit les valeurs affichées.",
    ),
    "tip_block_enabled": ("Shown or hidden on the overlay: the selected blocks (their content is kept)", "Affiché ou masqué sur l'overlay : les blocs choisis (leur contenu est gardé)"),
    "tip_buttons_always": (
        'Always shown here: the CEKOverlay icon next to the Windows clock is not available, so these buttons are the only way to the settings.',
        "Toujours affiché ici : l'icône CEKOverlay près de l'horloge Windows n'est pas disponible, ces boutons sont donc le seul accès aux réglages.",
    ),
    "hint_sensors_blocks": (
        "Check your favorite sensors here. They are the ones you can place in the blocks of the Overlay tab. Give them a name here if you like: blocks show it by default. How a sensor is shown (name in a block, decimals, unit, style) is set in each block. Hover over a sensor to see where it is placed.",
        "Cochez ici vos capteurs favoris. Ce sont eux que vous pourrez placer dans les blocs de l'onglet Overlay. Donnez-leur ici un nom si vous voulez : les blocs le montrent par défaut. L'affichage d'un capteur (nom dans un bloc, décimales, unité, style) se règle dans chaque bloc. Survolez un capteur pour voir où il est placé.",
    ),
    "hint_no_source_sensors": ("No source checked: the list is empty. Check at least one source in the System tab.",
                               "Aucune source cochée : la liste est vide. Cochez au moins une source dans l'onglet Système."),
    "link_system_tab": ("Go to the System tab", "Aller à l'onglet Système"),
    "tip_placed_in": ("Placed in: {where}", "Placé dans : {where}"),
    "tip_placed_nowhere": ("Not placed anywhere", "Placé nulle part"),
    "tip_placed_other_overlays": ("Other overlays: {where}", "Autres overlays : {where}"),
    "tab_system": ("System", "Système"),
    "row_model": ("Model:", "Modèle :"),
    "row_gradient": ("Gradient:", "Dégradé :"),
    "placed_gauge": ("gauge", "jauge"),
    "also_in": ("also in {where}", "aussi dans {where}"),
    "dlg_unfav_title": ("Remove from favorites?", "Retirer des favoris ?"),
    "dlg_unfav_text": (
        "“{name}” is shown in {where}: removing it from your favorites leaves an empty slot (⌖) in its place, keeping its name, to fill with another sensor.",
        "« {name} » est affiché dans {where} : le retirer des favoris laisse à sa place un emplacement vide (⌖), avec son nom, à remplir par un autre capteur.",
    ),
    "dlg_unfav_other_overlays": (
        "“{name}” is also placed in other overlays of this profile ({where}): it will leave an empty slot there too, when they are shown.",
        "« {name} » est aussi placé dans d'autres overlays de ce profil ({where}) : il y laissera aussi un emplacement vide, quand ils seront affichés.",
    ),
    "btn_unfav": ("Remove", "Retirer"),
    "picker_title": ("Choose a sensor", "Choisir un capteur"),
    "picker_search_ph": ("Search: name, device, unit, source…", "Rechercher : nom, appareil, unité, source…"),
    "picker_group_favs": ("★ My favorites ({n})", "★ Mes favoris ({n})"),
    "picker_group_all": ("All sensors ({n})", "Tous les capteurs ({n})"),
    "picker_taken": ("already in this block", "déjà dans ce bloc"),
    "picker_nothing": ("No sensor matches this search", "Aucun capteur ne correspond à cette recherche"),
    "picker_hint": ("Double-click or Enter to choose · Esc to close", "Double-clic ou Entrée pour choisir · Échap pour fermer"),
    "picker_hint_multi": ("Ctrl / Shift + click: several sensors · Double-click or Enter to choose · Esc to close", "Ctrl / Maj + clic : plusieurs capteurs · Double-clic ou Entrée pour choisir · Échap pour fermer"),
    "picker_btn": ("Choose", "Choisir"),
    "picker_will_fav": ("★ “{name}” will become a favorite.", "★ « {name} » deviendra un favori."),
    "picker_will_fav_n": ("★ {n} sensors will become favorites.", "★ {n} capteurs deviendront des favoris."),
    "btn_block_pick": ("+  Add a sensor…", "+  Ajouter un capteur…"),
    "btn_block_slot": ("+  Slot", "+  Emplacement"),
    "tip_block_slot": ("An empty place for a sensor, chosen later: type its label in “Name in this block”. It shows nothing on the overlay until it is filled.", "Une place vide pour un capteur, choisi plus tard : tapez son étiquette dans « Nom dans ce bloc ». Elle n'affiche rien sur l'overlay tant qu'elle n'est pas remplie."),
    "slot_cell": ("⌖ To choose ({kind})", "⌖ À choisir ({kind})"),
    "tip_slot_cell": ("Slot to fill: double-click (or right-click) to choose its sensor.", "Emplacement à remplir : double-clic (ou clic droit) pour choisir son capteur."),
    "ph_slot_label": ("Label (e.g. GPU temperature)", "Étiquette (ex. Température GPU)"),
    "slot_unnamed": ("unnamed slot", "emplacement sans nom"),
    "slot_box_title": ("Slot to fill", "Emplacement à remplir"),
    "row_slot_kind": ("Expected:", "Attendu :"),
    "tip_slot_kind": ("What kind of sensor this place expects: its unit, and the sensors suggested first when you choose it.", "Le genre de capteur attendu à cette place : son unité, et les capteurs proposés en tête quand on le choisit."),
    "btn_slot_pick": ("Choose the sensor…", "Choisir le capteur…"),
    "hint_slot_box": ("Its name in this block is its label: it keeps it once filled. Nothing is shown on the overlay until then.", "Son nom dans ce bloc est son étiquette : il la garde une fois rempli. Rien ne s'affiche sur l'overlay d'ici là."),
    "hint_panel_slot": ("No sensor yet: this is a slot to fill. “Title text” is its label.", "Pas encore de capteur : c'est un emplacement à remplir. « Texte du titre » est son étiquette."),
    "act_item_to_slot": ("Empty (keep a slot)", "Vider (garder un emplacement)"),
    "slot_kind_temp": ("Temperature", "Température"),
    "slot_kind_usage": ("Usage", "Utilisation"),
    "slot_kind_clock": ("Frequency", "Fréquence"),
    "slot_kind_power": ("Power", "Puissance"),
    "slot_kind_volt": ("Voltage", "Tension"),
    "slot_kind_fan": ("Fan", "Ventilateur"),
    "slot_kind_fps": ("Frames per second", "Images par seconde"),
    "slot_kind_memory": ("Memory", "Mémoire"),
    "slot_kind_rate": ("Throughput", "Débit"),
    "slot_kind_other": ("Any sensor", "Tout capteur"),
    "picker_title_slot": ("Choose a sensor for “{name}”", "Choisir un capteur pour « {name} »"),
    "picker_group_suggest": ("⌖ Suggestions ({n})", "⌖ Suggestions ({n})"),
    "ws_review_one": ("1 block to review", "1 bloc à revoir"),
    "ws_review_n": ("{n} blocks to review", "{n} blocs à revoir"),
    "ws_review_small": ("too small for its content", "trop petit pour son contenu"),
    "ws_review_outside": ("goes past the edge of the overlay", "dépasse le bord de l'overlay"),
    "ws_review_slots": ("sensor to choose", "capteur à choisir"),
    "tip_ws_review": ("Blocks too small for their content or past the edge of a fixed-size overlay (⚠ in the list), or waiting for a sensor (⌖): click a line to select the block.", "Blocs trop petits pour leur contenu ou qui dépassent le bord d'un overlay de taille fixe (⚠ dans la liste), ou qui attendent un capteur (⌖) : un clic sur une ligne choisit le bloc."),
    "plan_tag_slots": ("⌖ to fill →", "⌖ à remplir →"),
    "menu_add_image_block": ("Image block", "Bloc image"),
    "menu_add_text_block": ("Text block", "Bloc de texte"),
    "block_text": ("Text", "Texte"),
    "text_block_default": ("Your text", "Votre texte"),
    "ph_text_block": ("Type your text here…", "Tapez votre texte ici…"),
    "row_text_text": ("Text:", "Texte :"),
    "tip_text_font_default": ("Use the same font as the sensors (it follows the font of the sensors' default style).", "Prendre la même police que les capteurs (elle suit celle du style par défaut des capteurs)."),
    "row_text_size": ("Size:", "Taille :"),
    "tip_text_size": ("Size at 100 % zoom; the text grows and shrinks with the zoom of the block.", "Taille au zoom 100 % ; le texte grandit et rapetisse avec le zoom du bloc."),
    "cb_text_bold": ("Bold", "Gras"),
    "cb_text_italic": ("Italic", "Italique"),
    "row_text_valign": ("Vertical position:", "Position verticale :"),
    "sensor_valign_top": ("Top", "En haut"),
    "sensor_valign_middle": ("Middle", "Au milieu"),
    "sensor_valign_bottom": ("Bottom", "En bas"),
    "sensor_valign_spread": ("Evenly spaced", "Réparties"),
    "tip_sensor_valign": ("Where the lines go in the height of the block: at the top, in the middle, at the bottom, or spread out over the whole height. The height of the block is set with the stroke on its bottom edge.", "Où vont les lignes dans la hauteur du bloc : en haut, au milieu, en bas, ou réparties sur toute la hauteur. La hauteur du bloc se règle au trait de son bord du bas."),
    "row_unit_size": ("Unit size:", "Taille des unités :"),
    "lbl_gauge_unit_color": ("Units:", "Unités :"),
    "tip_unit_color": ("Color of the unit, and of the scale marks (min / max). By default: the unit color of the default style of the sensors (a drawn model: its own color).", "Couleur de l'unité, et des repères de l'échelle (min / max). Par défaut : la couleur des unités du style par défaut des capteurs (un modèle dessiné : sa propre couleur)."),
    "tip_unit_color_default": ("Back to the default color of the units.", "Revenir à la couleur des unités par défaut."),
    "row_unit_pos": ("Unit position:", "Place des unités :"),
    "tip_unit_pos": ("Where the unit goes: right or left of the value, above it or below it.", "Où se place l'unité : à droite ou à gauche de la valeur, au-dessus ou en dessous."),
    "unit_pos_right": ("Right of the value", "À droite de la valeur"),
    "unit_pos_left": ("Left of the value", "À gauche de la valeur"),
    "unit_pos_above": ("Above the value", "Au-dessus de la valeur"),
    "unit_pos_below": ("Below the value", "En dessous de la valeur"),
    "tip_unit_size": ("Size of the unit, as a percentage of the size of the value.", "Taille de l'unité, en pourcentage de celle de la valeur."),
    "valign_top": ("Top", "En haut"),
    "valign_middle": ("Middle", "Au milieu"),
    "valign_bottom": ("Bottom", "En bas"),
    "row_text_wrap": ("Long lines:", "Lignes longues :"),
    "cb_text_wrap": ("Wrap long lines", "Revenir à la ligne"),
    "row_text_rotate": ("Direction:", "Sens :"),
    "cb_text_rotate": ("Vertical text", "Texte vertical"),
    "tip_text_rotate": ("Turns the text a quarter turn, read from bottom to top", "Tourne le texte d'un quart de tour, lu de bas en haut"),
    "cb_text_flip": ("Flip (read from top to bottom)", "Retourner (lu de haut en bas)"),
    "tip_text_flip": ("Turns the vertical text the other way: read from top to bottom, the top of the letters to the right", "Tourne le texte vertical dans l'autre sens : lu de haut en bas, le haut des lettres vers la droite"),
    "tip_title_flip": ("The title on the side reads from top to bottom (for “On the side” only)", "Le titre sur le côté se lit de haut en bas (seulement pour « Sur le côté »)"),
    "tip_text_wrap": ("Checked: a line longer than the block goes on to the next line. Unchecked: each line of the text stays on one line.", "Cochée : une ligne plus longue que le bloc continue à la ligne suivante. Décochée : chaque ligne du texte reste sur une seule ligne."),
    "hint_text_scale": ("The size of the text follows the zoom of the block (corner handle on the plan). Frame and background: “Frame and background” tab.", "La taille du texte suit le zoom du bloc (poignée du coin sur le plan). Cadre et fond : onglet « Cadre et fond »."),
    "tip_dup_full_sensors": ("Limit reached: {n} sensor blocks at most per overlay. Delete one to duplicate this one.", "Limite atteinte : {n} blocs de capteurs au plus par overlay. Supprimez-en un pour dupliquer celui-ci."),
    "tip_dup_full_image": ("Limit reached: {n} image blocks at most per overlay. Delete one to duplicate this one.", "Limite atteinte : {n} blocs image au plus par overlay. Supprimez-en un pour dupliquer celui-ci."),
    "tip_dup_full_text": ("Limit reached: {n} text blocks at most per overlay. Delete one to duplicate this one.", "Limite atteinte : {n} blocs de texte au plus par overlay. Supprimez-en un pour dupliquer celui-ci."),
    "block_image": ("Image", "Image"),
    "block_hint_image": (
        "An image block shows a picture (yours or a built-in background), set in the Frame and background tab: fit, zoom, position, opacity, darkening. Without an image it keeps a free area on the plan.",
        "Un bloc image affiche une image (la vôtre ou un fond intégré), réglée dans l'onglet Cadre et fond : ajustement, zoom, position, opacité, assombrissement. Sans image, il garde une zone libre sur le plan.",
    ),
    "btn_block_image_choose": ("Choose an image…", "Choisir une image…"),
    "block_image_current": ("Image: {name}", "Image : {name}"),
    "block_image_named": ("chosen image", "image choisie"),
    "block_image_none": ("No image", "Aucune image"),
    "menu_settings": ("Settings…", "Réglages…"),
    "menu_lock": ("Lock the overlay position and size", "Verrouiller la position et la taille de l'overlay"),
    "menu_profile_sub": ("Profile: {name}", "Profil : {name}"),
    "menu_overlay_sub": ("Overlay: {name}", "Overlay : {name}"),
    "menu_next_overlay": ("Next overlay", "Overlay suivant"),
    "prof_overlays_one": ("1 overlay", "1 overlay"),
    "prof_overlays_n": ("{n} overlays", "{n} overlays"),
    "menu_fit": ("Fit window to content", "Ajuster la fenêtre au contenu"),
    "menu_hide": ("Hide the overlay", "Masquer l'overlay"),
    "menu_show": ("Show the overlay", "Afficher l'overlay"),
    "menu_bring_back": ("Bring back to the main screen", "Ramener sur l'écran principal"),
    "row_buttons_hover": ("On hover:", "Survol :"),
    "cb_buttons_hover": ("Show the icons (block hidden)", "Afficher les icônes (bloc masqué)"),
    "row_buttons_shown": ("Overlay:", "Overlay :"),
    "cb_buttons_shown": ("Show on the overlay", "Afficher sur l'overlay"),
    "tip_buttons_shown": ("Unchecked: the block is hidden; the settings stay reachable by a right-click on the overlay and the CEKOverlay icon near the Windows clock.", "Décochée : le bloc est masqué ; les réglages restent accessibles par un clic droit sur l'overlay et l'icône CEKOverlay près de l'horloge Windows."),
    "tip_buttons_corner": ("Corner of the overlay where the icons appear while the mouse is over it (block hidden, “On hover” checked).", "Coin de l'overlay où les icônes apparaissent tant que la souris est sur l'overlay (bloc masqué, « Survol » coché)."),
    "tip_buttons_hover_shown": ("The block is shown: its icons are always visible. Hide it (“Shown” / “Hidden”) to use this.", "Le bloc est affiché : ses icônes sont toujours visibles. Masquez-le (« Affiché » / « Masqué ») pour vous en servir."),
    "tip_buttons_hover": ("When the block is hidden, its icons appear while the mouse is over the overlay", "Quand le bloc est masqué, ses icônes se montrent tant que la souris est sur l'overlay"),
    "lbl_buttons_corner": ("Corner:", "Coin :"),
    "corner_top_left": ("Top left", "En haut à gauche"),
    "corner_top_right": ("Top right", "En haut à droite"),
    "corner_bottom_left": ("Bottom left", "En bas à gauche"),
    "corner_bottom_right": ("Bottom right", "En bas à droite"),
    "gauge_style_arc": ("Arc", "Arc"),
    "gauge_style_half": ("Half circle", "Demi-cercle"),
    "gauge_style_ring": ("Ring", "Anneau"),
    "gauge_style_needle": ("Dial with needle", "Compteur à aiguille"),
    "gauge_style_bar": ("Bar", "Barre"),
    "gauge_style_digital": ("Number only", "Chiffre seul"),
    "gauge_style_dial": ("Full dial", "Cadran plein"),
    "gauge_style_fan": ("Fan", "Éventail"),
    "gauge_style_brush": ("Brush", "Pinceau"),
    "gauge_style_liquid": ("Level", "Niveau"),
    "gauge_style_tape": ("Tape", "Ruban"),
    "gauge_style_neon_tube": ("Neon tube", "Tube néon"),
    "gauge_style_reactor": ("Reactor", "Réacteur"),
    "gauge_style_altimeter": ("Altimeter", "Altimètre"),
    "gauge_style_glitch": ("Glitch", "Glitch"),
    "gauge_style_equalizer": ("Circular equalizer", "Égaliseur circulaire"),
    "gauge_style_turbine": ("Turbine", "Turbine"),
    "gauge_style_armor": ("Armor", "Blindage"),
    "gauge_style_power_reserve": ("Power reserve", "Réserve de marche"),
    "gauge_style_crt": ("CRT screen", "Écran cathodique"),
    "gauge_style_circuit": ("Circuit board", "Circuit imprimé"),
    "row_gauge_color2": ("2nd color:", "2e couleur :"),
    "gauge_style_duo_needles": ("Two needles · 2 sensors", "Deux aiguilles · 2 capteurs"),
    "gauge_style_duo_rings": ("Concentric rings · 2 sensors", "Anneaux concentriques · 2 capteurs"),
    "gauge_style_duo_face": ("Face to face · 2 sensors", "Face à face · 2 capteurs"),
    "gauge_style_duo_updown": ("Top and bottom · 2 sensors", "Haut et bas · 2 capteurs"),
    "gauge_style_duo_counter": ("Needle and counter · 2 sensors", "Aiguille et compteur · 2 capteurs"),
    "gauge_style_duo_level": ("Level and ring · 2 sensors", "Niveau et anneau · 2 capteurs"),
    "gauge_style_duo_cross": ("Crossed needles · 2 sensors", "Aiguilles croisées · 2 capteurs"),
    "graph_style_duo_lines": ("Two curves · 2 sensors", "Deux courbes · 2 capteurs"),
    "graph_style_duo_scales": ("Two scales · 2 sensors", "Deux échelles · 2 capteurs"),
    "graph_style_duo_mirror": ("Mirror · 2 sensors", "Miroir · 2 capteurs"),
    "graph_style_duo_stack": ("Stacked areas · 2 sensors", "Aires empilées · 2 capteurs"),
    "graph_style_duo_gap": ("Gap · 2 sensors", "Écart · 2 capteurs"),
    "graph_style_duo_scatter": ("Scatter · 2 sensors", "Nuage de points · 2 capteurs"),
    "graph_duo_gap": ("gap {v}", "écart {v}"),
    "linear_style_duo_twin": ("Twin bars · 2 sensors", "Barres jumelles · 2 capteurs"),
    "linear_style_duo_mirror": ("Mirrored bars · 2 sensors", "Barres en miroir · 2 capteurs"),
    "linear_style_duo_marker": ("Bar and marker · 2 sensors", "Barre et repère · 2 capteurs"),
    "linear_style_duo_inner": ("Bar in a bar · 2 sensors", "Barre dans la barre · 2 capteurs"),
    "linear_style_duo_thermos": ("Twin thermometers · 2 sensors", "Thermomètres jumeaux · 2 capteurs"),
    "tip_sensor2": ("Second sensor of a two-sensor model (a favorite, like the first)", "Second capteur d'un modèle à deux capteurs (un favori, comme le premier)"),
    "cb_same_scale": ("Same as sensor 1", "Comme le capteur 1"),
    "row_gauge_ring": ("Ring:", "Anneau :"),
    "cb_gauge_segments": ("Segments", "Segments"),
    "cb_gauge_ticks": ("Ticks", "Graduations"),
    "lbl_gauge_thickness": ("Thickness", "Épaisseur"),
    "gauge_thick_thin": ("Thin", "Fine"),
    "gauge_thick_normal": ("Normal", "Normale"),
    "gauge_thick_thick": ("Thick", "Épaisse"),
    "cb_gauge_gradient": ("Along the gauge, to", "Le long de la jauge, vers"),
    "row_gauge_dial": ("Dial:", "Cadran :"),
    "lbl_gauge_face": ("Face", "Fond"),
    "cb_gauge_red_zone": ("Orange and red zones", "Zones orange et rouge"),
    "row_title_icon": ("Icon:", "Icône :"),
    "row_gauge_title_text": ("Title text:", "Texte du titre :"),
    "gauge_seen_min": ("min", "min"),
    "gauge_seen_max": ("max", "max"),
    "row_gauge_sensor": ("Sensor:", "Capteur :"),
    "gauge_no_sensor": ("⌖ to choose", "⌖ à choisir"),
    "ph_no_title": ("No title", "Aucun titre"),
    "ph_gauge_title": ("Sensor name", "Nom du capteur"),
    "row_sensor_name": ("Name:", "Nom :"),
    "row_gauge_unit": ("Unit:", "Unité :"),
    "unit_none_short": ("(none)", "(aucune)"),
    "lbl_decimals": ("Decimals:", "Décimales :"),
    "tip_display_unit": ("Show the unit given by the source (translated into your language)",
                         "Afficher l'unité donnée par la source (traduite dans votre langue)"),
    "tip_display_decimals": ("Decimals of the value in this block. Auto: one decimal (in gauges: none from 10).",
                             "Décimales de la valeur dans ce bloc. Auto : une décimale (dans les jauges : aucune dès 10)."),
    "col_item_name": ("Name in this block", "Nom dans ce bloc"),
    "col_item_icon": ("Icon", "Icône"),
    "col_item_shown": ("Name shown", "Nom affiché"),
    "tip_block_item_remove": ("Removes the selected lines from this block",
                              "Retire du bloc les lignes choisies"),
    "col_item_dec": ("Dec.", "Déc."),
    "col_item_unit": ("Unit", "Unité"),
    "tip_col_item_name": ("Empty: the favorite's name (in gray). Pale yellow: a name of this block only.",
                          "Vide : le nom du favori (en gris). Jaune pâle : un nom propre à ce bloc."),
    "tip_item_show_name": ("Name shown on the overlay (unchecked: the value alone)",
                           "Nom affiché sur l'overlay (décoché : la valeur seule)"),
    "btn_items_window": ("✎  Add / edit the sensors…", "✎  Ajouter / modifier les capteurs…"),
    "tip_items_window": ("Opens the “Sensors in block” window: add, remove, order the sensors, their name, decimals, unit, icon, alert and style (double-click on the list: the same)",
                         "Ouvre la fenêtre « Capteurs du bloc » : ajouter, retirer, ordonner les capteurs, leur nom, leurs décimales, leur unité, leur icône, leur alerte et leur style (double-clic sur la liste : pareil)"),
    "items_window_title": ("Sensors in block “{name}”", "Capteurs du bloc « {name} »"),
    "btn_items_window_close": ("Close", "Fermer"),
    "col_item_value": ("Value", "Valeur"),
    "hint_item_display": ("Select several lines (Ctrl, Shift) to change their decimals or boxes at once. Pale yellow = of this block only; gray = the favorite's.",
                          "Choisissez plusieurs lignes (Ctrl, Maj) pour changer leurs décimales ou leurs cases d'un coup. Jaune pâle = propre à ce bloc ; gris = celui du favori."),
    "row_gauge_colors": ("Colors:", "Couleurs :"),
    "lbl_gauge_color": ("Gauge", "Jauge"),
    "lbl_gauge_value_color": ("Value", "Valeur"),
    "row_gauge_range": ("Min / max:", "Min / max :"),
    "lbl_gauge_min": ("Min:", "Min :"),
    "lbl_gauge_max": ("Max:", "Max :"),
    "row_gauge_thresh": ("Threshold:", "Seuil :"),
    "tab_help": ("Help", "Aide"),
    "help_search_ph": ("Search the help…", "Rechercher dans l'aide…"),
    "help_search_count": ("{n} / {total}", "{n} / {total}"),
    "help_search_none": ("No result", "Aucun résultat"),
    "tip_help_prev": ("Previous (Shift + Enter)", "Précédent (Maj + Entrée)"),
    "tip_help_next": ("Next (Enter)", "Suivant (Entrée)"),
    "help_toc": ("Contents", "Sommaire"),
    "lbl_active_profile": ("Active profile:", "Profil actif :"),
    "btn_quit": ("Quit", "Quitter"),
    "btn_undo": ("↶  Undo", "↶  Défaire"),
    "btn_redo": ("↷  Redo", "↷  Refaire"),
    "btn_revert_all": ("Undo all", "Tout défaire"),
    "tip_undo": ("Undo the last change (Ctrl + Z)", "Défait le dernier changement (Ctrl + Z)"),
    "tip_redo": ("Redo the change you just undid (Ctrl + Y)", "Refait le changement défait (Ctrl + Y)"),
    "tip_revert_all": (
        "Go back to the settings you had when this window was opened",
        "Revient aux réglages qu'il y avait à l'ouverture de cette fenêtre",
    ),
    "tip_ok_live": (
        "Every change is applied and saved at once. OK closes this window.",
        "Chaque changement est appliqué et enregistré tout de suite. OK ferme cette fenêtre.",
    ),
    "btn_ok": ("OK", "OK"),
    "btn_cancel": ("Cancel", "Annuler"),
    "lbl_font": ("Font:", "Police :"),
    "lbl_letter_spacing": ("Letter spacing:", "Espacement des lettres :"),
    "tip_letter_spacing": ("Space added between letters, in % of the text size (negative: tighter)",
                           "Espace ajouté entre les lettres, en % de la taille du texte (négatif : plus serré)"),
    "font_group_app": ("CEKOverlay fonts", "Polices de CEKOverlay"),
    "font_group_windows": ("Windows fonts", "Polices de Windows"),
    "tip_font_missing": ("This font is not installed on this PC: Windows uses a similar one",
                         "Cette police n'est pas installée sur ce PC : Windows en prend une proche"),
    "font_default_sensors": ("Sensor font", "Police des capteurs"),
    "row_title_font": ("Title font:", "Police du titre :"),
    "ph_filter": (
        "Name, custom name, unit or device (e.g. CPU Package, GPU Temp)…",
        "Nom, nom personnalisé, unité ou appareil (par ex. CPU Package, GPU Temp)…",
    ),
    "tip_filter_col": ("Click to filter this column", "Cliquez pour filtrer cette colonne"),
    "tip_sensors_grip": ("Drag to widen the list (the Sensor and Custom name columns get the extra width).\n"
                         "Double-click: automatic width.",
                         "Tirez pour élargir la liste (les colonnes Capteur et Nom personnalisé prennent la largeur "
                         "en plus).\nDouble-clic : largeur automatique."),
    "filter_fav_all": ("All sensors", "Tous les capteurs"),
    "filter_fav_only": ("Favorites only", "Favoris uniquement"),
    "filter_nonfav_only": ("Non-favorites only", "Non favoris uniquement"),
    "filter_all_sources": ("Show all sources", "Afficher toutes les sources"),
    "filter_name_all": ("All names", "Tous les noms"),
    "filter_name_custom": ("Custom names only", "Noms personnalisés uniquement"),
    "filter_name_source": ("Original names only", "Noms d'origine uniquement"),
    "filter_no_source": ("no source", "aucune source"),
    "filter_text": ("“{text}”", "« {text} »"),
    "filter_status": ("Sensors: {shown} of {total}", "Capteurs : {shown} sur {total}"),
    "filter_clear": ("✕  Clear filters", "✕  Effacer les filtres"),
    "btn_add_spacer": ("+  Blank line", "+  Ligne vide"),
    "col_show": ('Favorite', 'Favori'),
    "col_sensor": ("Sensor", "Capteur"),
    "col_source": ("Source", "Source"),
    "tip_source_hwinfo": ("HWiNFO (shared memory)", "HWiNFO (mémoire partagée)"),
    "tip_source_lhm": ("LibreHardwareMonitor (its web server, data.json)", "LibreHardwareMonitor (son serveur web, data.json)"),
    "tip_source_win": ("Windows (performance counters: loads, memory, drives, network; no temperatures)",
                       "Windows (compteurs de performance : charges, mémoire, disques, réseau ; pas de températures)"),
    "col_custom_name": ("Custom name", "Nom personnalisé"),
    "col_live": ("Live value", "Valeur en direct"),
    "cb_bold_value": ("Bold value", "Valeur en gras"),
    "lbl_name_color": ("Name color:", "Couleur du nom :"),
    "lbl_value_color": ("Value color:", "Couleur de la valeur :"),
    "lbl_unit_color": ("Unit color:", "Couleur de l'unité :"),
    "item_style_title": ("Style for {name} in this block", "Style de {name} dans ce bloc"),
    "item_style_none": ("Select a sensor in the list to set its style in this block", "Choisissez un capteur dans la liste pour régler son style dans ce bloc"),
    "cb_item_style_own": ("Own style in this block", "Style propre à ce bloc"),
    "tip_item_style_own": ("Checked: this sensor has its own style in this block (its other blocks keep theirs). Unchecked: the default style of the sensors.",
                           "Cochée : ce capteur a son propre style dans ce bloc (ses autres blocs gardent le leur). Décochée : le style par défaut des capteurs."),
    "btn_item_style_reset": ("Default style ▾", "Style par défaut ▾"),
    "tip_item_style_reset": ("The default style of the sensors (every sensor without its own style): follow it, change it, restore the original one",
                             "Le style par défaut des capteurs (celui de tous les capteurs sans style propre) : le reprendre, le changer, rétablir celui d'origine"),
    "act_style_follow": ("Use the default style", "Reprendre le style par défaut"),
    "act_style_make_default": ("Make this style the default style", "Faire de ce style le style par défaut"),
    "act_style_factory": ("Restore the original default style", "Rétablir le style par défaut d'origine"),
    "confirm_style_default_title": ("Default style", "Style par défaut"),
    "confirm_style_default": ("{n} sensor(s) without their own style will take this style, in all blocks.",
                              "{n} capteur(s) sans style propre prendront ce style, dans tous les blocs."),
    "btn_style_default_ok": ("Change the default style", "Changer le style par défaut"),
    "cb_style_all_overlays": ("Also in my other overlays of this profile", "Aussi dans mes autres overlays de ce profil"),
    "tip_style_all_overlays": ("The other overlays of the profile take this default style too (Undo does not take it back from them)",
                               "Les autres overlays du profil prennent aussi ce style par défaut (Défaire ne le leur retire pas)"),
    "tip_style_all_overlays_one": ("Possible when the profile has several overlays", "Possible quand le profil a plusieurs overlays"),
    "hint_time_format_moved": ("12-hour / 24-hour format: System tab (the same for all profiles).", "Format 12 h / 24 h : onglet Système (le même pour tous les profils)."),
    "hint_date_format_moved": ("Date format: System tab (the same for all profiles).", "Format de la date : onglet Système (le même pour tous les profils)."),
    "btn_item_style_block": ("Apply to the whole block", "Appliquer à tout le bloc"),
    "tip_item_style_block": ("Every sensor of this block takes this style", "Tous les capteurs de ce bloc prennent ce style"),
    "btn_item_style_copy": ("Copy to its other blocks", "Copier dans ses autres blocs"),
    "tip_item_style_copy": ("This sensor takes the same style in: {blocks}", "Ce capteur prend le même style dans : {blocks}"),
    "tip_item_style_copy_none": ("This sensor is not placed in another block", "Ce capteur n'est placé dans aucun autre bloc"),
    "cb_thresh": ("Color by threshold", "Couleur selon seuil"),
    "item_alert_title": ("Alert for {name} in this block", "Alerte de {name} dans ce bloc"),
    "item_alert_none": ("Select a sensor in the list to set its alert", "Choisissez un capteur dans la liste pour régler son alerte"),
    "cb_sensor_alert": ("Blinks past the thresholds", "Clignote au-delà des seuils"),
    "hint_sensor_alert": ("Warning: the icon, the name and the value blink in their colors. Critical: they blink in red.", "Avertissement : l'icône, le nom et la valeur clignotent dans leurs couleurs. Critique : ils clignotent en rouge."),
    "tip_sensor_alert": ("Past the warning threshold, the icon, the name and the value blink in their colors; past the critical threshold, they blink in red. Warning above critical (50, 30: life of an SSD): the alert comes when the value falls. With several lines selected, it applies to all of them.", "Au-delà de l'avertissement, l'icône, le nom et la valeur clignotent dans leurs couleurs ; au-delà du critique, ils clignotent en rouge. Avertissement au-dessus du critique (50, 30 : durée de vie d'un SSD) : l'alerte vient quand la valeur descend. Avec plusieurs lignes choisies, vaut pour toutes."),
    "row_graph_marker": ("Marker:", "Repère :"),
    "cb_graph_marker": ("Line at", "Trait à"),
    "tip_graph_shared_scale": ("This model draws both sensors on one scale: sensor 2 has no scale of its own.", "Ce modèle dessine les deux capteurs sur une seule échelle : le capteur 2 n'a pas d'échelle à lui."),
    "tip_graph_model_marks": ("This model draws its own marks: this setting does not change it.", "Ce modèle dessine ses propres repères : ce réglage n'y change rien."),
    "tip_graph_marker": ("A dashed line across the graph at this value, written at its end", "Un trait tireté en travers du graphique à cette valeur, écrite au bout"),
    "lbl_warn": ("Warning from:", "Avertissement dès :"),
    "lbl_crit": ("Critical from:", "Critique dès :"),
    "thresh_rises": ("↑ The higher the value, the worse", "↑ Plus la valeur monte, plus c'est grave"),
    "thresh_falls": ("↓ The lower the value, the worse (warning above critical)", "↓ Plus la valeur descend, plus c'est grave (avertissement au-dessus du critique)"),
    "tip_thresh_dir": ("The order of the two thresholds gives the direction. Warning below critical (70, 90: temperature, load): the higher the value, the worse. Warning above critical (50, 30: life of an SSD, free space): the lower the value, the worse.", "L'ordre des deux seuils donne le sens. Avertissement sous le critique (70, 90 : température, charge) : plus la valeur monte, plus c'est grave. Avertissement au-dessus du critique (50, 30 : durée de vie d'un SSD, espace libre) : plus elle descend, plus c'est grave."),
    "spacer_cell": ("Separator (blank line)", "Séparation (ligne vide)"),
    "text_limit_note": ("Limit reached: {n} characters at most, the rest is cut.",
                        "Limite atteinte : {n} caractères au plus, la suite est coupée."),
    "row_text_color": ("Text color:", "Couleur du texte :"),
    "row_style": ("Style:", "Style :"),
    "row_seconds": ("Seconds:", "Secondes :"),
    "cb_show_seconds": ("Show seconds", "Afficher les secondes"),
    "row_time_format": ("Time format:", "Format de l'heure :"),
    "fmt_24h": ("24-hour (13:45)", "24 h (13:45)"),
    "fmt_12h": ("12-hour AM/PM (1:45 PM)", "12 h AM/PM (1:45 PM)"),
    "cb_topmost": ("Overlay above other windows", "Overlay au-dessus des autres fenêtres"),
    "tip_window_shared": ("Shared by all profiles and all overlays", "Commun à tous les profils et à tous les overlays"),
    "cb_autostart": ("Start automatically with Windows", "Lancer automatiquement au démarrage de Windows"),
    "sys_sec_lang": ("Language and formats", "Langue et formats"),
    "sys_sec_sources": ("Sensor sources", "Sources des capteurs"),
    "sys_sec_start": ("Startup", "Démarrage"),
    "sys_sec_hotkeys": ("Shortcuts", "Raccourcis"),
    "sys_sec_perf": ("Performance", "Performances"),
    "row_language": ("Language:", "Langue :"),
    "row_decimal_sep": ("Decimal separator:", "Séparateur décimal :"),
    "row_thousands_sep": ("Thousands separator:", "Séparateur des milliers :"),
    "num_dec_comma": ("Comma (2,80)", "Virgule (2,80)"),
    "num_dec_point": ("Point (2.80)", "Point (2.80)"),
    "num_th_space": ("Space (3 600)", "Espace (3 600)"),
    "num_th_none": ("None (3600)", "Aucun (3600)"),
    "num_preview": ("Example: {sample}", "Exemple : {sample}"),
    "tip_number_format": ("How values are written on the overlay, in the gauges, graphs and the settings (common to all profiles).",
                          "Écriture des valeurs sur l'overlay, dans les jauges, graphiques et réglages (commun à tous les profils)."),
    "note_autostart_other": ("Start with Windows currently launches another copy of CEKOverlay: {path}. Changing the delay here does not replace it; uncheck then check the box to start this copy instead.", "Le démarrage avec Windows lance pour l'instant une autre copie de CEKOverlay : {path}. Changer le délai ici ne la remplace pas ; décochez puis cochez la case pour démarrer plutôt celle-ci."),
    "msg_config_locked": ("The general settings (cekoverlay_config.json: language, sensor sources, shortcut, start with Windows…) could not be read at startup: another program (antivirus, backup, sync…) was holding the file.\n\nCEKOverlay uses default general settings for now and will not write this file until it is closed, so your settings are left untouched. Close and restart CEKOverlay in a moment.",
                          "Les réglages généraux (cekoverlay_config.json : langue, sources de capteurs, raccourci, démarrage avec Windows…) n'ont pas pu être lus au lancement : un autre programme (antivirus, sauvegarde, synchronisation…) tenait le fichier.\n\nCEKOverlay utilise pour l'instant des réglages généraux par défaut et n'écrira pas ce fichier avant sa fermeture : vos réglages ne sont pas modifiés. Fermez puis relancez CEKOverlay dans un instant."),
    "msg_profile_locked": ("Your profile “{name}” could not be read at startup: another program (antivirus, backup, sync…) was holding the file.\n\nThe overlay uses default settings for now, and your profile is left untouched. CEKOverlay reads it again by itself as soon as it is released (for 30 seconds, settings closed). Otherwise, activate this profile again in the Profiles tab, or close and restart CEKOverlay.",
                           "Votre profil « {name} » n'a pas pu être lu au lancement : un autre programme (antivirus, sauvegarde, synchronisation…) tenait le fichier.\n\nL'overlay utilise pour l'instant des réglages par défaut, et votre profil n'est pas modifié. CEKOverlay le relit tout seul dès qu'il est libéré (pendant 30 secondes, réglages fermés). Sinon, activez de nouveau ce profil dans l'onglet Profils, ou fermez puis relancez CEKOverlay."),
    "msg_profile_unreadable": ("Your profile “{name}” could not be read: its file is damaged.\n\nCEKOverlay opened the profile “{other}” instead. The damaged file is left as it is, in the settings folder: {file}",
                               "Votre profil « {name} » est illisible : son fichier est abîmé.\n\nCEKOverlay a ouvert le profil « {other} » à la place. Le fichier abîmé est laissé tel quel, dans le dossier des réglages : {file}"),
    "msg_profile_format": ("Your profile “{name}” was made for another version of CEKOverlay (format {found}; this version reads format {want}).\n\nIt is not read and is left untouched. The overlay uses default settings for now: choose or create another profile in the Profiles tab.",
                           "Votre profil « {name} » a été fait pour une autre version de CEKOverlay (format {found} ; cette version lit le format {want}).\n\nIl n'est pas lu et reste intact. L'overlay utilise pour l'instant des réglages par défaut : choisissez ou créez un autre profil dans l'onglet Profils."),
    "dec_auto": ("Auto", "Auto"),
    "row_positioning": ("Window:", "Fenêtre :"),
    "row_lock": ("Lock:", "Verrouillage :"),
    "row_opacity": ("Background opacity:", "Opacité du fond :"),
    "row_bg_image": ("Background image:", "Image de fond :"),
    "row_bg_builtin": ("Built-in backgrounds:", "Fonds intégrés :"),
    "btn_bg_window": ("🖼  Choose an image…", "🖼  Choisir une image…"),
    "tip_bg_window": ("Opens the window of backgrounds: built-in backgrounds or an image of your own",
                      "Ouvre la fenêtre des fonds : fonds intégrés ou une image à vous"),
    "bg_window_title": ("Background image", "Image de fond"),
    "bg_window_block_title": ("Block image: {name}", "Image du bloc : {name}"),
    "bg_window_mine": ("My images:", "Mes images :"),
    "bg_window_current": ("Current image", "Image actuelle"),
    "bg_window_browse": ("Browse…", "Parcourir…"),
    "bg_builtin_label": ("Built-in background: {name}", "Fond intégré : {name}"),
    "bg_carbon": ("Carbon", "Carbone"),
    "bg_circuit": ("Circuit", "Circuit"),
    "bg_honeycomb": ("Honeycomb", "Nid d'abeille"),
    "bg_night": ("Night", "Nuit"),
    "bg_grid": ("Technical grid", "Grille technique"),
    "bg_dots": ("Dots", "Points"),
    "bg_metal": ("Brushed metal", "Métal brossé"),
    "bg_contours": ("Contour lines", "Lignes de niveau"),
    "bg_stripes": ("Stripes", "Rayures"),
    "bg_aurora": ("Aurora", "Aurore"),
    "bg_storm": ("Storm", "Orage"),
    "bg_tube": ("Phosphor tube", "Tube à phosphore"),
    "bg_sheet": ("Tread plate", "Tôle"),
    "bg_ice": ("Pack ice", "Banquise"),
    "bg_scales": ("Scales", "Écailles"),
    "btn_img_remove": ("Remove", "Retirer"),
    "img_none": ("(none)", "(aucune)"),
    "fit_fill": ("Fill (crops the edges)", "Remplir (rogne les bords)"),
    "fit_fit": ("Fit (whole image)", "Ajuster (image entière)"),
    "fit_stretch": ("Stretch", "Étirer"),
    "fit_center": ("Center (original size)", "Centrer (taille d'origine)"),
    "row_img_opacity": ("Image opacity:", "Opacité de l'image :"),
    "row_img_dim": ("Image darkening:", "Assombrissement de l'image :"),
    "row_img_zoom": ("Image zoom:", "Zoom de l'image :"),
    "row_img_x": ("Horizontal position:", "Position horizontale :"),
    "row_img_y": ("Vertical position:", "Position verticale :"),
    "img_pos_center": ("centered", "au centre"),
    "img_pos_left": ("{n} % to the left", "{n} % à gauche"),
    "img_pos_right": ("{n} % to the right", "{n} % à droite"),
    "img_pos_top": ("{n} % up", "{n} % en haut"),
    "img_pos_bottom": ("{n} % down", "{n} % en bas"),
    "btn_img_recenter": ('↺  Back to the corner', '↺  Remettre au coin'),
    "btn_block_img_recenter": ('↺  Re-center', '↺  Recentrer'),
    "tip_block_img_recenter": ('Zoom 100 %, image in the center of the block', "Zoom 100 %, image au centre du bloc"),
    "tip_img_recenter": ('Zoom 100 %, image placed in the corner of the overlay', "Zoom 100 %, image posée dans le coin de l'overlay"),
    "img_builtin_info": ("Built-in background ({iw} × {ih} px): zoom and position, below, frame it as you like.",
                         "Fond intégré ({iw} × {ih} px) : zoom et position, dessous, le cadrent comme vous voulez."),
    "img_recommended": (
        "Recommended size for a sharp image: {w} × {h} px (current overlay size on this screen).",
        "Taille conseillée pour une image nette : {w} × {h} px (taille actuelle de l'overlay sur cet écran).",
    ),
    "img_sharp": (
        "Your image ({iw} × {ih} px) is large enough to stay sharp at the overlay's current size ({w} × {h} px).",
        "Votre image ({iw} × {ih} px) est assez grande pour rester nette à la taille actuelle de l'overlay ({w} × {h} px).",
    ),
    "img_blurry": (
        "Your image ({iw} × {ih} px) is enlarged ×{f} at the overlay's current size ({w} × {h} px): it will be a little blurry. For a sharp result, use at least {nw} × {nh} px.",
        "Votre image ({iw} × {ih} px) est agrandie ×{f} à la taille actuelle de l'overlay ({w} × {h} px) : elle sera un peu floue. Pour un rendu net, prenez au moins {nw} × {nh} px.",
    ),
    "img_center_small": (
        "Your image ({iw} × {ih} px) is shown at its original size: where it is placed, it doesn't cover the whole overlay ({w} × {h} px).",
        "Votre image ({iw} × {ih} px) est affichée à sa taille d'origine : à sa place, elle ne couvre pas tout l'overlay ({w} × {h} px).",
    ),
    "img_center_ok": (
        "Your image ({iw} × {ih} px) is shown at its original size, covers the whole overlay and stays sharp.",
        "Votre image ({iw} × {ih} px) est affichée à sa taille d'origine, couvre tout l'overlay et reste nette.",
    ),
    "img_dialog_title": ("Choose a background image", "Choisir une image de fond"),
    "img_filter": ("Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)", "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"),
    "img_err_read": ("This image could not be read.", "Cette image n'a pas pu être lue."),
    "img_err_gif_big": ("This animated GIF is too large (20 MB and 2000 px at most).", "Ce GIF animé est trop grand (20 Mo et 2000 px au plus)."),
    "img_err_save": (
        "The image could not be copied into the application folder.",
        "L'image n'a pas pu être copiée dans le dossier de l'application.",
    ),
    "dlg_prof_actions": ("Profile: {name}", "Profil : {name}"),
    "lbl_prof_actions": ("What do you want to do with this profile?", "Que voulez-vous faire avec ce profil ?"),
    "row_bg_color": ("Background color:", "Couleur du fond :"),
    "tab_profiles": ("Profiles", "Profils"),
    "tab_schedule": ("Schedule", "Programmation"),
    "sched_intro": ("At the set time, the chosen overlay is shown, at its own place and size (on its own screen). "
                    "An alarm missed while the PC was off or asleep is caught up at launch or on waking. "
                    "If you change overlay by hand, your choice stays until the next alarm. "
                    "While the settings are open, an alarm waits for them to close.",
                    "À l'heure dite, l'overlay choisi s'affiche, à sa place et à sa taille (sur son écran). "
                    "Une alarme manquée, PC éteint ou en veille, est rattrapée au lancement ou au réveil. "
                    "Si vous changez d'overlay à la main, votre choix reste jusqu'à l'alarme suivante. "
                    "Tant que les réglages sont ouverts, une alarme attend leur fermeture."),
    "sched_need_two": ("At least 2 overlays are needed: create one with “Manage ▾ › New overlay” in the "
                       "Overlay tab.",
                       "Il faut au moins 2 overlays : créez-en un avec « Gérer ▾ › Nouvel overlay » dans "
                       "l'onglet Overlay."),
    "sched_add": ("+  Add an alarm", "+  Ajouter une alarme"),
    "tip_sched_add": ("A new alarm: the next full hour, every day, to an overlay other than the one shown.",
                      "Une nouvelle alarme : l'heure ronde qui suit, tous les jours, vers un autre overlay que "
                      "celui affiché."),
    "sched_empty": ("No alarm yet.", "Aucune alarme pour l'instant."),
    "sched_col_on": ("Active", "Active"),
    "sched_col_time": ("Time", "Heure"),
    "sched_col_days": ("Days", "Jours"),
    "sched_col_overlay": ("Overlay to show", "Overlay à afficher"),
    "sched_col_screen": ("Screen", "Sur"),
    "sched_screen_pc": ("PC", "PC"),
    "sched_screen_usb": ("▭ USB screen", "▭ Écran USB"),
    "sched_usb_off": ("Screen off", "Écran éteint"),
    "tip_sched_screen": ("Screen of the alarm: the overlay list only offers the overlays made for it.", "Écran de l'alarme : la liste ne propose que les overlays faits pour lui."),
    "tip_sched_on": ("Unchecked, the alarm is kept but does nothing.",
                     "Décochée, l'alarme est gardée mais ne fait rien."),
    "sched_no_days": ("no day", "aucun jour"),
    "tip_sched_no_days": ("No day is checked: this alarm never plays, even when it is active.",
                          "Aucun jour n'est choisi : cette alarme ne joue jamais, même cochée « Active »."),
    "tip_sched_time": ("Time of the change (24 h). The arrows go on to the next hour: 12:59 → 13:00.",
                       "Heure du changement (24 h). Les flèches passent à l'heure suivante : 12:59 → 13:00."),
    "sched_day_letters": ("M T W T F S S", "L M M J V S D"),
    "tip_sched_overlay": ("Overlay shown at that time.", "Overlay affiché à cette heure-là."),
    "sched_overlay_gone": ("(deleted overlay)", "(overlay supprimé)"),
    "tip_sched_delete": ("Deletes this alarm.", "Supprime cette alarme."),
    "sched_next": ("Next alarm: “{name}”, {when}", "Prochaine alarme : « {name} », {when}"),
    "sched_next_none": ("No alarm to come.", "Aucune alarme à venir."),
    "sched_today_at": ("today at {time}", "aujourd'hui à {time}"),
    "sched_tomorrow_at": ("tomorrow at {time}", "demain à {time}"),
    "sched_day_at": ("{day} at {time}", "{day} à {time}"),
    "tray_next_alarm": ("Next: “{name}”, {when}", "Prochain : « {name} », {when}"),
    "prof_info": (
        "A profile stores the favorite sensors and its overlays (blocks, styles, date, clock, background, size and position).\n\n"
        "The active profile (●) is updated as soon as you change a setting.\n\n"
        "Double-click a profile to activate it, edit its note or rename it.\n\n"
        "Shared by all profiles: the language, the formats of numbers, date and time, the sensor sources, the lock, above other windows, the animations, the keyboard shortcuts and Windows startup.",
        "Un profil enregistre les capteurs favoris et ses overlays (blocs, styles, date, horloge, fond, taille et position).\n\n"
        "Le profil actif (●) est mis à jour dès que vous changez un réglage.\n\n"
        "Un double-clic sur un profil permet de l'activer, de modifier sa remarque ou de le renommer.\n\n"
        "Communs à tous les profils : la langue, les formats des nombres, de la date et de l'heure, les sources de capteurs, le verrouillage, l'overlay au-dessus des autres fenêtres, les animations, les raccourcis clavier et le démarrage Windows.",
    ),
    "col_prof_name": ("Name", "Nom"),
    "col_prof_note": ("Note", "Remarque"),
    "col_prof_modified": ("Modified", "Modifié"),
    "btn_prof_activate": ("Activate", "Activer"),
    "btn_prof_new": ("New…", "Nouveau…"),
    "btn_prof_note": ("Edit note…", "Modifier la remarque…"),
    "btn_prof_folder": ("Open profiles folder", "Ouvrir le dossier des profils"),
    # Exporter / importer un profil
    "btn_prof_export": ("Export…", "Exporter…"),
    "btn_prof_import": ("Import…", "Importer…"),
    "tip_prof_activate": ("Use the selected profile: its overlays replace the current ones on the screen", "Utilise le profil choisi : ses overlays remplacent ceux de l'écran"),
    "tip_prof_new": ("Create a profile: the default settings, or a copy of the current profile", "Crée un profil : les réglages par défaut, ou une copie du profil actuel"),
    "tip_prof_dup": ("Copy the selected profile under another name (sensors, overlays, styles)", "Copie le profil choisi sous un autre nom (capteurs, overlays, styles)"),
    "tip_prof_rename": ("Give the selected profile another name; its file is renamed too", "Donne un autre nom au profil choisi ; son fichier est renommé aussi"),
    "tip_prof_note": ("A short note shown in the table, to tell your profiles apart", "Une courte remarque montrée dans le tableau, pour reconnaître vos profils"),
    "tip_prof_delete": ("Delete the selected profile (the active profile cannot be deleted); its file goes to the Recycle Bin", "Supprime le profil choisi (pas le profil actif) ; son fichier part à la Corbeille"),
    "tip_prof_folder": ("Open the folder of the profile files in the Explorer", "Ouvre le dossier des fichiers de profil dans l'Explorateur"),
    "tip_img_remove": ("No more image: the background color alone", "Plus d'image : la couleur du fond seule"),
    "tip_bg_cancel": ("Close without changing the image", "Ferme sans changer l'image"),
    "tip_bg_ok": ("Apply the chosen image and close (Esc and closing the window do the same)", "Applique l'image choisie et ferme (Échap et la fermeture de la fenêtre font de même)"),
    "tip_prof_export": (
        "Save the selected profile, with its overlays and their images, in one file (backup, another PC, sharing)",
        "Enregistre le profil choisi, avec ses overlays et leurs images, dans un seul fichier (sauvegarde, autre PC, partage)",
    ),
    "tip_prof_import": (
        "Add a profile from an exported file (.cekprofile); your current profiles are not changed",
        "Ajoute un profil depuis un fichier exporté (.cekprofile) ; vos profils actuels ne changent pas",
    ),
    "dlg_prof_export": ("Export the profile", "Exporter le profil"),
    "dlg_prof_import": ("Import a profile", "Importer un profil"),
    "filter_cekprofile": ("CEKOverlay profile (*.cekprofile *.json)", "Profil CEKOverlay (*.cekprofile *.json)"),
    "msg_prof_exported": ("Profile “{name}” exported to:\n{path}", "Profil « {name} » exporté dans :\n{path}"),
    "msg_prof_import_newer": (
        "This profile was made by a newer version of CEKOverlay: update CEKOverlay to import it.",
        "Ce profil a été fait par une version plus récente de CEKOverlay : mettez CEKOverlay à jour pour l'importer.",
    ),
    "msg_prof_import_bad": (
        "This file is not a CEKOverlay profile, or it is damaged.",
        "Ce fichier n'est pas un profil CEKOverlay, ou il est abîmé.",
    ),
    # Raccourci clavier global
    "ph_hotkey": ("No shortcut. Click here to create one…", "Aucun raccourci. Cliquez ici pour en créer un…"),
    "ph_hotkey_rec": ("Now press the keys…", "Appuyez maintenant sur les touches…"),
    "row_hotkey": ("Hide / show the overlay:", "Masquer / afficher l'overlay :"),
    "row_next_hotkey": ("Next overlay:", "Overlay suivant :"),
    "tip_next_hotkey": ("Shows the next overlay of the profile, in the order of the list (Overlay tab). Click here, then press the keys (for example Ctrl + Alt + O). The small cross removes the shortcut.",
                        "Affiche l'overlay suivant du profil, dans l'ordre de la liste (onglet Overlay). Cliquez ici, puis appuyez sur les touches (par exemple Ctrl + Alt + O). La petite croix supprime le raccourci."),
    "next_hotkey_ok": ("✓ Active: {keys} shows the next overlay of the profile from any application.",
                       "✓ Actif : {keys} affiche l'overlay suivant du profil depuis n'importe quelle application."),
    "tip_hotkey": ("Click here, then press the keys (for example Ctrl + Alt + H). The small cross removes the shortcut.", "Cliquez ici, puis appuyez sur les touches (par exemple Ctrl + Alt + H). La petite croix supprime le raccourci."),
    "hotkey_none": ("It works everywhere, even in a full-screen game. Combine Ctrl, Alt or Win with a letter, a digit or an F key, or use an F1 to F24 key alone.",
                    "Il fonctionne partout, même dans un jeu en plein écran. Combinez Ctrl, Alt ou Win avec une lettre, un chiffre ou une touche F, ou utilisez une touche F1 à F24 seule."),
    "hotkey_ok": ("✓ Active: {keys} hides or shows the overlay from any application.",
                  "✓ Actif : {keys} masque ou affiche l'overlay depuis n'importe quelle application."),
    "hotkey_taken": ("✕ Already used by Windows or another application. Choose another one.",
                     "✕ Déjà utilisé par Windows ou une autre application. Choisissez-en un autre."),
    "hotkey_same": ("✕ Already used by the other shortcut of CEKOverlay. Choose another one.",
                    "✕ Déjà utilisé par l'autre raccourci de CEKOverlay. Choisissez-en un autre."),
    "hotkey_invalid": ("✕ Combination not possible: use Ctrl, Alt or Win with a letter, a digit or an F key (F1 to F24 also work alone).",
                       "✕ Combinaison impossible : utilisez Ctrl, Alt ou Win avec une lettre, un chiffre ou une touche F (F1 à F24 fonctionnent aussi seules)."),
    "btn_delete": ("Delete", "Supprimer"),
    "dlg_prof_new": ("New profile", "Nouveau profil"),
    "dlg_prof_dup": ("Duplicate the profile", "Dupliquer le profil"),
    "dlg_prof_rename": ("Rename the profile", "Renommer le profil"),
    "dlg_prof_note": ("Edit the note", "Modifier la remarque"),
    "lbl_prof_name": ("Profile name:", "Nom du profil :"),
    "lbl_prof_note": ("Note (optional):", "Remarque (facultative) :"),
    "lbl_prof_base": ("Start from:", "Partir de :"),
    "base_copy": ("A copy of the current settings", "Une copie des réglages actuels"),
    "base_default": ("Default settings (empty)", "Réglages par défaut (vide)"),
    "copy_suffix": (" (copy)", " (copie)"),
    "err_name_empty": ("Please enter a name.", "Veuillez saisir un nom."),
    "err_name_invalid": ("This name contains no usable characters.", "Ce nom ne contient aucun caractère utilisable."),
    "err_name_exists": ("A profile with this name already exists.", "Un profil portant ce nom existe déjà."),
    "msg_title": ("CEKOverlay", "CEKOverlay"),
    "err_profile_unreadable": ("the profile file is damaged", "le fichier du profil est abîmé"),
    "err_profile_rename": ("the profile could not be renamed", "le profil n'a pas pu être renommé"),
    "err_profile_name": ("invalid profile name", "nom de profil invalide"),
    "err_recycle_refused": ("the Recycle Bin refused the file", "la Corbeille a refusé le fichier"),
    "msg_select_profile": ("Select a profile in the list first.", "Choisissez d'abord un profil dans la liste."),
    "msg_already_active": ("This profile is already active.", "Ce profil est déjà actif."),
    "msg_cannot_delete_active": ("The active profile cannot be deleted. Activate another profile first.", "Le profil actif ne peut pas être supprimé. Activez d'abord un autre profil."),
    "msg_cannot_delete_default": ("The default profile cannot be deleted.", "Le profil par défaut ne peut pas être supprimé."),
    "msg_cannot_delete_last": ("The last remaining profile cannot be deleted.", "Le dernier profil restant ne peut pas être supprimé."),
    "msg_confirm_delete": ("Delete the profile “{name}”? It goes to the Recycle Bin.", "Supprimer le profil « {name} » ? Il est mis à la Corbeille."),
    "msg_confirm_delete_final": ("Delete the profile “{name}”? This disk has no Recycle Bin: the deletion is permanent.", "Supprimer le profil « {name} » ? Ce disque n'a pas de Corbeille : la suppression est définitive."),
    "msg_profile_copy_unreadable": ("The current profile could not be read: it cannot be copied for now. Try again later, or start from the default settings.", "Le profil actuel n'a pas pu être lu : sa copie est impossible pour l'instant. Réessayez plus tard, ou partez des réglages par défaut."),
    "msg_export_images_skipped": ("{n} image(s) too large: not included.", "{n} image(s) trop lourde(s) : non incluse(s)."),
    "msg_start_failed": ("CEKOverlay could not start. The details are in:\n{path}", "CEKOverlay n'a pas pu démarrer. Le détail est dans :\n{path}"),
    "msg_error_write": ("The operation failed: {err}", "L'opération a échoué : {err}"),
    "row_autostart": ("Windows startup:", "Démarrage Windows :"),
    "row_delay": ("Startup delay:", "Délai au démarrage :"),
    "dlg_color": ("Choose a color", "Choisir une couleur"),
}

WEEKDAY_ABBR = {
    "en": {0: "MON", 1: "TUE", 2: "WED", 3: "THU", 4: "FRI", 5: "SAT", 6: "SUN"},
    "fr": {0: "LUN", 1: "MAR", 2: "MER", 3: "JEU", 4: "VEN", 5: "SAM", 6: "DIM"},
}
WEEKDAY_NAMES = {
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "fr": ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"),
}


def load_logo_pixmap(device_pixel_ratio: float = 1.0):
    # Logo intégré, réduit à la taille voulue x densité de l'écran (lissage), ou None si absent
    if not LOGO_PNG_BASE64:
        return None
    try:
        data = base64.b64decode(LOGO_PNG_BASE64)
        pm = QPixmap()
        if not pm.loadFromData(data) or pm.isNull():
            return None
        dpr = max(1.0, float(device_pixel_ratio))
        target_w = max(1, int(round(LOGO_DISPLAY_WIDTH * dpr)))
        pm = pm.scaledToWidth(target_w, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        return pm
    except Exception as e:
        log_once(f"Logo : chargement impossible ({e})")
        return None


_LANGUAGE_HOOKS = []      # appelés à chaque choix de langue (traduction des fenêtres de Qt)


def on_language_change(fn) -> None:
    _LANGUAGE_HOOKS.append(fn)


def set_language(lang: str) -> None:
    global _LANG
    _LANG = lang if lang in SUPPORTED_LANGS else "en"
    _apply_number_locale()
    for fn in _LANGUAGE_HOOKS:
        fn(_LANG)


# Format des nombres (onglet Système, commun à tous les profils) : séparateur décimal point (par défaut,
# dans toutes les langues : choix de l'utilisateur) ou virgule ; séparateur des milliers : espace ou aucun
NUMBER_DECIMAL_CHOICES = ("point", "comma")
NUMBER_THOUSANDS_CHOICES = ("space", "none")
NUMBER_FORMAT_DEFAULT = {"decimal": "point", "thousands": "space"}
VALUE_DECIMALS_MAX = 3                  # décimales d'un favori : None = automatique, sinon 0 à 3
_NUM = dict(NUMBER_FORMAT_DEFAULT)


def clean_number_format(value) -> dict:
    v = value if isinstance(value, dict) else {}
    return {"decimal": v.get("decimal") if v.get("decimal") in NUMBER_DECIMAL_CHOICES else "point",
            "thousands": v.get("thousands") if v.get("thousands") in NUMBER_THOUSANDS_CHOICES else "space"}


def set_number_format(value) -> None:
    _NUM.update(clean_number_format(value))
    _apply_number_locale()


def get_number_format() -> dict:
    return dict(_NUM)


def decimal_mark() -> str:
    return "," if _NUM["decimal"] == "comma" else "."


def _apply_number_locale() -> None:
    # Les champs de nombres à virgule (QDoubleSpinBox) suivent le séparateur choisi, pas celui de Windows
    # (sinon une appli en anglais sur un Windows français montre « 0,05 » à côté de valeurs « 1.6 »)
    QLocale.setDefault(QLocale(QLocale.French, QLocale.France) if decimal_mark() == ","
                       else QLocale(QLocale.English, QLocale.UnitedStates))


def clean_value_decimals(value):
    # Décimales d'un favori : None (automatique) ou un entier de 0 à VALUE_DECIMALS_MAX
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 0 <= value <= VALUE_DECIMALS_MAX else None


def get_language() -> str:
    return _LANG


# Unités données par les sources, en français : mégaoctets, tours par minute… ; les autres restent telles
# quelles (°C, %, W, MHz…)
UNITS_FR = {
    "B": "o", "KB": "Ko", "MB": "Mo", "GB": "Go", "TB": "To",
    "B/s": "o/s", "KB/s": "Ko/s", "MB/s": "Mo/s", "GB/s": "Go/s", "TB/s": "To/s",
    "Kbps": "kbit/s", "Mbps": "Mbit/s", "Gbps": "Gbit/s",
    "RPM": "tr/min", "Yes/No": "Oui/Non",
}


def translate_unit(unit, lang=None) -> str:
    # Unité d'un capteur dans la langue donnée (None = la langue choisie)
    u = unit or ""
    return UNITS_FR.get(u, u) if (lang or _LANG) == "fr" else u


def _no_minus_zero(value: float, decimals: int) -> float:
    # Une valeur qui s'arrondit à zéro s'écrit « 0.0 », jamais « -0.0 » (ex. -0.04 avec une décimale)
    v = float(value)
    return 0.0 if round(v, decimals) == 0 else v


def format_number(value: float, decimals: int = 1) -> str:
    # Nombre à virgule écrit avec le séparateur choisi (point par défaut) : « 1.6 » ou « 1,6 »
    d = max(0, int(decimals))
    text = f"{_no_minus_zero(value, d):.{d}f}"
    return text.replace(".", decimal_mark())


def format_thousands(value: float) -> str:
    # Grand nombre sans décimale, milliers séparés par une espace (« 3 600 ») ou collés (« 3600 »)
    return f"{_no_minus_zero(value, 0):,.0f}".replace(",", " " if _NUM["thousands"] == "space" else "")


def format_value(value: float, decimals=None) -> str:
    # Valeur d'un capteur. decimals None = automatique : une décimale, même au-delà de 1000 (choix de
    # l'utilisateur : les valeurs et les unités d'un bloc restent alignées) ; sinon ce nombre de décimales ;
    # milliers séparés comme choisi (« 3 600,0 », « 1,250 »)
    d = clean_value_decimals(decimals)
    if d is None:
        d = 1
    text = f"{_no_minus_zero(value, d):,.{d}f}"
    sep = " " if _NUM["thousands"] == "space" else ""
    return text.replace(",", "\x00").replace(".", decimal_mark()).replace("\x00", sep)


def tr(key: str, **kwargs) -> str:
    # Texte traduit dans la langue courante (anglais si la clé ou la langue est inconnue)
    entry = _T.get(key)
    if entry is None:
        return key
    text = entry[1] if _LANG == "fr" else entry[0]
    return text.format(**kwargs) if kwargs else text


# Formats de la date (choisis dans l'éditeur du bloc Date) : JJ/MM/AAAA, MM/JJ/AAAA, AAAA-MM-JJ
DATE_FORMATS = ("dmy", "mdy", "ymd")
DATE_FORMAT_DEFAULT = "dmy"
HOUR_FORMATS = ("24h", "12h")
HOUR_FORMAT_DEFAULT = "24h"
_DATE_PATTERNS = {"dmy": "%d/%m/%Y", "mdy": "%m/%d/%Y", "ymd": "%Y-%m-%d"}


def format_overlay_date(dt: datetime | None = None, weekday: bool = True, fmt: str = DATE_FORMAT_DEFAULT) -> str:
    now = dt or datetime.now()
    text = now.strftime(_DATE_PATTERNS.get(fmt, _DATE_PATTERNS[DATE_FORMAT_DEFAULT]))
    if weekday:
        names = WEEKDAY_ABBR.get(_LANG, WEEKDAY_ABBR["en"])
        text = names.get(now.weekday(), now.strftime("%a").upper()) + " " + text
    return text


def power_icon(color: str = "#FFFFFF", size: int = 32) -> QIcon:
    # Symbole marche / arrêt (comme sur les appareils), dessiné : il ne dépend d'aucune police
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), size * 0.11)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    m = size * 0.16
    r = QRectF(m, m + size * 0.04, size - 2 * m, size - 2 * m)
    p.drawArc(r, 125 * 16, 290 * 16)          # cercle ouvert en haut
    p.drawLine(QPointF(size / 2, size * 0.08), QPointF(size / 2, size * 0.48))
    p.end()
    return QIcon(pm)


def format_overlay_time(dt: datetime, show_seconds: bool = False, hour_format: str = "24h") -> str:
    # 24 h : 13:45 / 13:45:07    12 h : 1:45 PM / 1:45:07 PM  (sans dépendre de la langue de Windows)
    if hour_format == "12h":
        parts = [str(dt.hour % 12 or 12), f"{dt.minute:02d}"]
    else:
        parts = [f"{dt.hour:02d}", f"{dt.minute:02d}"]
    if show_seconds:
        parts.append(f"{dt.second:02d}")
    suffix = ("AM" if dt.hour < 12 else "PM") if hour_format == "12h" else ""
    return ":".join(parts) + (f" {suffix}" if suffix else "")


# Gestes du plan, dans l'ordre : la fenêtre « ? » sous le plan et le tableau de l'aide (une seule liste)
PLAN_HELP_KEYS = ("drag", "corner", "frame", "dblclick", "multi", "align", "arrows", "shift_arrows", "alt", "tab",
                  "delete", "dup", "lock", "style", "zoom", "pan", "menu")


def plan_keys_table() -> str:
    # Tableau Markdown des gestes du plan (Geste | Effet), dans la langue choisie
    rows = [f"| {tr('help_col_gesture')} | {tr('help_col_effect')} |", "|---|---|"]
    for k in PLAN_HELP_KEYS:
        gesture, effect = tr("plan_help_" + k).split("|", 1)
        rows.append(f"| {gesture} | {effect} |")
    return "\n".join(rows)


def build_help_markdown() -> str:
    lang = _LANG if _LANG in HELP_TEXT else "en"
    history_lines = []
    for version, date, notes in VERSION_HISTORY:
        note = notes.get(lang) or notes.get("en", "")
        history_lines.append(f"- **v{version}** ({date}) — {note}")
    title = VERSION_HISTORY_TITLE.get(lang) or VERSION_HISTORY_TITLE.get("en", "")
    return (
        f"# {APP_DISPLAY_NAME}\n\n"
        f"**v{APP_VERSION}** — {APP_AUTHOR}\n"
        f"{HELP_TEXT[lang].replace('{{PLAN_KEYS}}', plan_keys_table())}\n"
        f"## {title}\n\n" + "\n".join(history_lines) + "\n"
    )
