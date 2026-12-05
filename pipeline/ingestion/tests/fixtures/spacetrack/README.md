# Space-Track fixtures

`tip_example.json`: the eight TIP (Tracking and Impact Prediction) messages for object 40589 that Space-Track
publishes as its example of the `tip` class, https://www.space-track.org/documents/TIP%20message%20example.pdf
(read 5 Dec 2026), typed out as the JSON the API returns: one object per message, the class's field names
(https://www.space-track.org/basicspacedata/modeldef/class/tip/format/html), every value a string, newest message
first as in the example. Nothing was downloaded with an account, and no value was changed.

The example's own notes on the fields, quoted in the column definitions
(`pipeline/docs/column_definitions/spacetrack__tip.md`):

1. NORAD_CAT_ID: "U.S. space catalog number"
2. MSG_EPOCH: "Time of message generation by the JSpOC"
3. INSERT_EPOCH: "Time the message was uploaded to Space-Track"
4. DECAY_EPOCH: "Predicted reentry date and time in UTC"
5. WINDOW: "Uncertainty in predicted reentry time in minutes"
6. REV: "Orbit number"
7. DIRECTION: "Direction of travel at predicted reentry time"
8. LAT: "Latitude of predicted reentry"
9. LON: "Longitude of predicted reentry"
10. INCL: "Orbital inclination"
11. NEXT_REPORT: "Time of next report in hours"
12. ID: "Unique ID assigned by JSpOC mission system"
13. HIGH_INTEREST: "High-interest reentries are payloads, objects ≥ 1m2 or objects that historically survive reentry"
14. OBJECT_NUMBER: "U.S. space catalog number"

Whether the live API writes its values exactly as the example prints them (for instance `2015-04-22 20:20:00`
for a time) is not confirmed until the first scheduled run; staging reads them with `try_cast`, so a value in
another form becomes null and is reported by the model's tests, never a failed build.
