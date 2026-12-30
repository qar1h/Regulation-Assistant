# Heat: what the existing records show, and a plan

**Not run.** No limit is set here and no setting was changed. Long generation runs of Phase 6 stay blocked until a stopping rule is approved.

## What is known now

Source: 48 saved monitor files of S8-B, and one reading of the Windows counters on 29 December 2026, without a model.

- **The "hottest sensor" is the only one that was read.** Windows offers one thermal zone on this computer, `\_TZ.THM0`. The monitor took the highest of all zones, and there is one.
- **It is not the graphics card.** That has its own sensor. In P01 and P02 the zone reached 93 °C while the card stayed at 65 and 72 °C.
- **It is probably the processor or a point close to it.** At its highest readings the processor usually ran far above its base clock (up to 191%). The computer has an Intel Core i9-10885H. No record names the place of the sensor, so this is an inference.
- **93 °C was not the highest reading.** Two earlier runs reached 94 °C (A01 with the 4B and with the 8B model). 21 of the 47 usable files hold at least one reading of 90 °C or more.
- **It is not special to the language model.** With only the offline tests running, the zone read 86 °C.
- The counters named no thermal reason for throttling. The processor's performance limit did fall to 83% at times. Whether heat or power caused that is not known.

One of the 48 files (`pilot3_B01`) has shifted columns and cannot be used for this.

## What is not known

Where the sensor sits, the limits of processor, card and case, how the cooling behaves over an hour, and whether the counter shows the processor's own hottest core.

## Plan

| Step | What | Needs |
|---|---|---|
| 1 | Look up the maker's limits: processor (Intel), card (NVIDIA), computer (Lenovo service manual for the exact model). Write down page and date | permission for outside pages |
| 2 | Read the zone beside the processor's own sensors for ten idle minutes and ten minutes of ordinary load. If they move together, the sensor is identified | a reading tool, chosen and approved by the owner of the computer. None was installed |
| 3 | Watch an ordinary processor load of 30 minutes without a model, under observation. Record temperature, clock and time to cool down | approval, and a person present |
| 4 | Propose the rule: stop reading, longest time above it, pause between requests, the reading that allows the next one. Every number with its source from steps 1 to 3 | architecture review |
| 5 | Build it into the watchdog as a new version, test it with invented readings, then with one observed request | approval |

Until step 4 is approved, `THERMAL_POLICY` stays "none" and the runtime takes one request.
