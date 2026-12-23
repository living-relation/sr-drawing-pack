## How a drawing works

*Diagram: Revs start from New Rev; note flags point at parts on their own sheet (inside a drawing · rev log, note flag, view display)*

Example sheet: the highlighted rev row and its marker were made with New Rev\
REV · DESCRIPTION · BY · DATE · A · Initial · B · free text · auto · auto\
FRONT VIEW\
B · rev marker\
1 · note flag\
NOTES · 1. The note that flag 1 marks\
TITLE BLOCK\
New Rev, in the editor · Letter rev only: adds a rev-log row · Letter, date, initials auto; text editable · Marker tool: turn on/off any number of times · Clerical rev (A.01): no row, no markers\
Note flags and leaders · Leader tip sits on a part in a view · Its number is a note on the same sheet · Flag pentagon; never points at a note · Every leader snaps to an edge or vertex\
Every view, set one by one · Tangents: shown (default), hidden, dashed · Style: visible edges only (default), · shaded with edges, hidden edges · visible, or wireframe\
TEXT CALLOUT · leader optional, snaps to vertex\
Vault history keeps only the comments people type on submit, approve or reject. It never fills the rev log.

The engineer starts a change in SparkCAD, opens the drawing and picks the revision type. A clerical rev (decimal, drawing only: no model change, no BOM part number, quantity, material or finish change, and nothing that changes physical properties, fit, form or function) adds no log row and uses no rev markers. A letter rev adds a log row, with letter, date and initials filled in by themselves, and turns on the marker tool; the engineer can switch it off and on as often as the change needs and places as many rev triangles as needed. Note flags mark things in a view, never notes, and the note sits on the same sheet (sr-drawing-pack ADR-098). New Rev, rev markers and notes per sheet are decided but not built yet. Plain text callouts can go anywhere, with or without a leader, and every leader snaps to any edge or vertex and stays attached (ADR-099). A balloon's number follows the part its leader is on, a note flag keeps its first note, and rev markers have no leader (ADR-100).

