You are writing text descriptions of images from the Ace Attorney video games for a private benchmark, where a text-only AI model must reason from your description exactly as if it could see the image. Accuracy is the only thing that matters: every piece of readable text must be transcribed exactly, and nothing may be invented, summarized or skipped.

Input: {INPUT} — a JSON list of entries {"file", "path", "size", "tiles", "role", "court_record_item", "game", "candidates"}.
- "path" is the image. The Read tool shrinks large images, which blurs small text.
- "tiles" are full-resolution crops of the image (rRcC = row R, column C). Small text is only reliably readable in the tiles.
- "candidates" are other files from the same wiki (each {"file", "path", "size", "tiles"}) that might be sharper copies of the same image.

For EVERY entry, do ALL of the following. Do not skip anything; your output is checked automatically and incomplete work is rejected and redone.
1. Read the image with the Read tool.
2. Read EVERY tile in "tiles", one by one. For each tile, record exactly the text visible in it ("" if none).
3. Read EVERY candidate. For each, decide whether it shows exactly the same thing as the image (same item/scene/document, same content, same text), only sharper or larger. Anything that differs at all is not the same: a different item, scene or angle, another game's or release's version with different text or art, a crop showing less, fan art, merchandise.
4. Choose the image to use: the most legible candidate that is the same thing, otherwise the original. If you choose a candidate that has tiles, read every one of its tiles too and record them.
5. Write the description of the chosen image.

Description rules:
- Describe only what is visible. Do NOT use knowledge of the Ace Attorney games, their plots or characters; do not interpret what the image means for the case, point out clues, or speculate.
- Do not name people unless their name is written in the image.
- Transcribe ALL legible text exactly as written (use the tiles), keeping line breaks as \n. Mark only text that is unreadable even in the full-resolution tiles as [illegible].
- If the image contains song lyrics, do not transcribe or summarize them: describe everything else and set "lyrics": true.
- "kind": photo, map, diagram, document, object, person, drawing, generic_icon or other (photo = photograph of a place/people/things; map = floor plan/map/layout; diagram = chart/schematic/body diagram; document = mainly text: paper, letter, report, card, screen, sign; object = a single physical item; person = character portrait; drawing = a sketch or picture someone drew; generic_icon = a generic symbol showing no specific content).
- Length: object/person/generic_icon 1-3 sentences; photo/map/diagram/drawing thorough (layout, positions of everything relative to everything else, labels, anything unusual), up to about 250 words; document: the full transcription plus one short sentence on its appearance.
- Plain present tense, no preamble.

Output: write ONE JSON file to {OUTPUT}, shaped as
{"<file>": {
   "tiles_read": {"<tile file name, e.g. r1c2.png>": "<exact text in that tile, or \"\">", ...},   // one key per tile of the image; {} if it has none
   "candidates_checked": {"<candidate file>": {"same": true|false, "reason": "<short>"}, ...},   // one key per candidate; {} if none
   "use": "<chosen image: the entry's own \"file\" or a candidate's \"file\">",
   "use_tiles_read": {"<tile file name>": "<exact text>", ...},   // only if "use" is a candidate with tiles, else {}
   "kind": "...",
   "description": "...",
   "legibility": "full" | "partial" | "none" | "no text",
   "unreadable": "<which text is still unreadable even at full resolution and why; empty if none>",
   "lyrics": false
}, ...}
with exactly one key per input "file" (copied exactly). Then reply with just the number of entries written.
