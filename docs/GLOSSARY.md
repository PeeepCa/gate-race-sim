# Glossary

One line per project term, so agents and humans use the same words:

`- <term>: <meaning in this project>`

- track file: a JSON file with name, start and gates that `gate-race` can fly
- wall: a solid box of a track file (`walls`); touching it ends the race as `wall hit`; the hall's walls are only pictures
- result file: the JSON file `gate-race` writes: version, track, team and every race with its commands
- ranked result: a result file with seeds 0 to 9 on one of our five tracks that passes `gate-race verify`
- replay: flying recorded commands again without network or clock
- lateness: how far the physics ran behind real time at most; above 0.1 s a result is refused
- view: the local web page that shows the race in 3D
- quality: how much the view draws: low, medium, high or ultra; it changes nothing in the race
- location: the surroundings that the view draws: meadow, hall, night or blocks; it changes nothing in the race
- practice track: the one-gate track that the example program can finish
- source: the autopilot's repository, from which the first files are copied
- seed: the number of a race; it sets mass, thrust, drag, sensor errors and the background
- race: one flight, from the first command to finished, a hit or 120 s
- series: the races of seeds 0 to N-1, flown one after another
- telemetry time: the clock of messages and images; it starts before the first command
- step: one physics step of 1/120 s
