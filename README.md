# mycoSynth

**Music and creative coding** · Dylan Todd · Independent project

What would the same minute of electrical activity sound like as a bass line, a melody or a slow-moving chord?

**The first instrument turns a recorded voltage trace into a MIDI phrase you can edit in Logic Pro.**

## A score you can inspect

Choose a channel and a time window. Detect changes against a local baseline, then map each event to a note. Start with three musical decisions.

| Signal feature | Musical choice |
| --- | --- |
| Time between events | Rhythm, with adjustable time compression |
| Size of the change | Note velocity |
| Direction of change | Pitch chosen from a scale |

Export a standard MIDI file along with an event list linking each note back to its source timestamp. A plot of the recording should show where those notes came from.

## Listening experiment

Render the same excerpt again with the intervals shuffled. Keep the pitches, velocities and overall tempo comparable. Listen for which qualities come from the timing of the recording and which come from the mapping.

This is sonification. The scale, rhythm and instrumentation reflect the composer's choices. The project makes no claim to translate fungal language.

## Project status

Design stage. This README defines the first milestone. No implementation or results have been released here yet.

## References

- [Andrew Adamatzky · Recordings of electrical activity of four fungal species](https://zenodo.org/records/5790768)
- [Buffi et al. · Electrical signaling in fungi, measurement challenges](https://doi.org/10.1093/femsre/fuaf009)
