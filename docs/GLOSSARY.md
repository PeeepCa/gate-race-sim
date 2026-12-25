# Glossary

One line per project term, so agents and humans use the same words:

`- <term>: <meaning in this project>`

- track file: a JSON file with name, start and gates that `gate-race` can fly
- result file: the JSON file `gate-race` writes: version, track, team and every race with its commands
- ranked result: a result file with seeds 0 to 9 on one of our three tracks that passes `gate-race verify`
- replay: flying recorded commands again without network or clock
- lateness: how far the physics ran behind real time at most; above 0.1 s a result is refused
- view: the local web page that shows the race in 3D
- practice track: the one-gate track that the example program can finish
- source: the autopilot's repository, from which the first files are copied
