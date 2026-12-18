# Design

Who uses it: a stranger at a bus stop at 1 am (Report), a van crew with cold hands (Van), a caretaker at a shelter gate (Shelter), one coordinator at a desk (Control room). Night, phones, glare.

References we studied (ideas only, nothing copied): Citizen's live incident map (dark map, colour by status, a timeline per incident), food-delivery order tracking (the step tracker every Indian phone user already reads), the U of Illinois night-walk case study (dark because it is used at night; opaque cards over the map), and the Chalmers thesis on citizen emergency reporting apps.

Palette, from a Delhi winter night: ink `#0E1626` ground, fog `#17223A` and `#1F2C4A` surfaces, frost `#EEF3FB` text, mist `#93A0BD`, sodium lamp `#FFB23F` for the one action that matters, ember `#FF5C4D` for urgent, shelter green `#46D39A` for safe, cold blue `#8EC9FF` for temperature.

Type: Mukta only (reads Hindi and English), 800 for numbers and headings, tabular figures for counts.

Layout:
- Staff screens are map-first. Phone: map on top, cases in a sheet that rides over it. Desktop: map fills the left, cases and tools in a right column.
- Report is one column: tonight's numbers large, then Who, Where, Send. After sending, a tracker with the five steps lit like streetlamps.

Motion, only where it says something changed: cards enter, leave and re-sort with the board; the lit step relights; the map tilts and flies to a case; the van-to-shelter line flows towards the shelter. All off under reduced motion.

Libraries: `motion` (MIT), `lucide-react` icons (ISC), MapLibre (BSD).
