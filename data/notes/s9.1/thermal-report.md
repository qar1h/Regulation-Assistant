# Heat on this computer: what the sensor is, what the makers say, and a proposed rule

29 December 2026. **Proposed, not approved.** No model ran for this, and no load was made on purpose. The only load was the ordinary offline test selection, with the temperature written down beside it. Everything was read without administrator rights. Settings: [`operations.yaml`](../../../operations.yaml). Code: `src/thermal.py`, `src/thermal_sources.py`, `src/generate/runtime_guarded.py`.

## 1. The computer

| Part | Identity |
|---|---|
| Computer | Lenovo ThinkPad X1 Extreme Gen 3, type 20TK001JUS |
| Firmware | N2VET29W (1.14), 15 March 2021 |
| Processor | Intel Core i9-10885H, 2.40 GHz, 8 cores, 16 threads (family 6, model 165, stepping 2) |
| Graphics card | NVIDIA GeForce GTX 1650 Ti with Max-Q Design, 4 GB, driver 621.47, 35 W by default and 40 W at most |
| Second graphics | Intel UHD Graphics |

## 2. The sensor that read 93 and 94 °C

**It is the reading that Lenovo's firmware calls the CPU sensor.** Windows shows it as its only thermal zone, `\_TZ.THM0`.

How this is known. The firmware's own tables were read from Windows and decoded:

1. The zone's temperature comes from one register of the embedded controller, `TMP0`, at offset 0x78.
2. The firmware reads the same register for a second object, `SEN0`.
3. Lenovo's table for Intel's thermal framework names that object **"Sensor 0 CPU"**. The other names are for other places: CPU converter, video, graphics converter, memory, 5V/3V supply, SSD, battery charger.

| Question | Finding |
|---|---|
| Units | Tenths of a kelvin. °C = (value − 2732) / 10. The firmware multiplies whole degrees by 10 and adds 2732, so the conversion is exact |
| Resolution | Whole degrees |
| How often it is new | About every 2 seconds. The shortest time between two different values was 1.96 s |
| Does it stand still? | In saved runs one value stayed for up to 169 readings. That was a steady temperature, not a fault |
| Missing sensor | **The firmware then reports 48 °C**, a harmless-looking number. The guard takes a jump to 48 as "no answer". Reached degree by degree it is a real temperature: at rest the sensor passed 49, 48, 47 and once stayed at 48 for 10 s |
| Broad or specific | One place. It says nothing about the graphics card, the SSD or the battery |
| Windows limits | Only a shutdown at 128 °C. The zone has no limit for slowing down |

**What stays uncertain:**

- Lenovo does not document whether the register holds a sensor **inside** the processor or one beside it. Jumps of up to 30 °C between two readings fit a sensor inside. That is evidence, not proof.
- If it is beside the processor, the inside can be hotter than the reading.
- There is no reading for each core. That needs a driver with administrator rights, which was not installed.
- The identification holds for this firmware. After an update of the firmware the pipeline refuses to start until somebody has checked it again.

**The graphics card has its own reading**, through NVIDIA's own tool, with its limits and its reasons for slowing down. **The computer switches the card off after about ten seconds without work.** The tool then gives "[Unknown Error]" for the reasons and repeats an old temperature. The guard asks Windows for the power state of the card: only "D3", off, counts as asleep. An unreadable card that is not off is a missing sensor.

**Two signals look like throttling and are useless here.** "% Performance Limit" of Windows was below 100 in all 6,046 saved samples, and Windows event 37 is written every day for all 16 threads. Both tell a standing limit of the firmware, not heat.

## 3. What the makers document

| Meaning | Processor (Intel) | Graphics card (NVIDIA's tool, read on this card) | Computer (Lenovo) |
|---|---|---|---|
| **Highest operating temperature** | Junction 0 to **100 °C** | 102 °C | none published for inner parts |
| **Slows itself down** | at that limit: frequency and voltage first, then the clock | 97 °C | |
| **Recommended operation** | Long operation at or above the limit can affect reliability | target 75 °C | room 5 to 35 °C, air into the computer at most 35 °C, vents free |
| **Emergency protection** | the processor stops itself at about 130 °C | 102 °C | firmware: shutdown at 128 °C |
| **Error of the sensor** | up to 5 °C | not stated | not stated |

Sources, read on 29 December 2026:

- Intel, *10th Generation Core Processor Families, Datasheet Volume 1*, 615211-008: <https://cdrdv2-public.intel.com/615211/615211-008.pdf> (table 5-4 and the sections on the Adaptive Thermal Monitor, the digital sensor and THERMTRIP#)
- Intel, page of the i9-10885H (100 °C, 45 W): <https://www.intel.com/content/www/us/en/products/sku/203682/intel-core-i910885h-processor-16m-cache-up-to-5-30-ghz/specifications.html>. **Seen only through a search result**; the page refused a direct reading. The datasheet gives the same limit
- NVIDIA, *nvidia-smi*: <https://docs.nvidia.com/deploy/nvidia-smi/index.html>. It defines the limits; the numbers come from the card
- Lenovo, specification: <https://psref.lenovo.com/syspool/Sys/PDF/ThinkPad/ThinkPad_X1_Extreme_Gen_3/ThinkPad_X1_Extreme_Gen_3_Spec.pdf>, and user guide: <https://download.lenovo.com/pccbbs/mobiles_pdf/p1_gen3_x1extreme_gen3_ug_en.pdf>
- Microsoft, thermal zones and their counters: <https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/examples--requirements-and-diagnostics>
- Linux kernel, `thinkpad-acpi`: <https://www.kernel.org/doc/Documentation/admin-guide/laptops/thinkpad-acpi.rst>. It says that ThinkPads usually give the CPU temperature through ACPI, and that the other places differ between models. Supporting evidence only

**No maker documents how long a laptop may stay at 90 °C.** Every rule about minutes below 100 °C is therefore a choice of this project.

## 4. The proposed rule, and the basis of each number

| | Processor sensor | Basis | Graphics card | Basis |
|---|---|---|---|---|
| **Stop at once** | 95 °C | Intel's 100 less its sensor error of 5 | 92 °C, or the card says that it slows down for heat | 97 of the card, less 5 **chosen here** |
| **Stop after a time** | 90 °C for 180 s; 85 °C for 600 s | **chosen here**, longer than anything measured (below). Both levels stay under Intel's limit also with 5 of sensor error | 85 °C for 30 s | **chosen here**. The highest saved reading is 82 °C |
| **Start only at** | 70 °C or less, for 60 s | **chosen here**: at rest it was met 62 s after the last work; 36 of 47 saved runs began there | 65 °C or less, for 60 s | **chosen here** |
| **Invalid** | below 5, above 150, or a jump to 48 | firmware (48), rest chosen | below 5, above 150 | chosen |
| **Missing** | no reading for 5 s | twice the sensor's own rhythm, and one more | 5 s | chosen |
| **Stands still** | the same value for 300 s | longest seen: 169 readings | 900 s | the card holds a temperature by itself |

The guard looks four times a second. The card is read once a second. A time above a limit ends only after 10 cooler seconds, so a short dip does not reset it.

**What was measured.** Two sources: 47 saved runs of S8-B (language model only), and 70 minutes on 29 December 2026 with a reading every second (`data/benchmark/s9.1/offline/temperatures*.json`).

| | Saved model runs | Offline tests, no model | At rest, 19 minutes |
|---|---:|---:|---:|
| Highest | 94 °C | **93 °C** | 71 °C |
| Longest time at 90 °C or more | 118 s | **150 s** | 0 |
| Longest time at 85 °C or more | 203 s | **570 s** | 0 |
| Median | | 88 °C | 58 °C |

(Times by the guard's own counting: fewer than 10 cooler seconds do not end them.)

**Ordinary work heats this laptop as much as the models do.** It settles at 90 to 93 °C and has never gone above 94. That looks like the computer's own control holding it there, which is an inference.

**The rule with a time was changed because of this.** My first numbers were 90 °C for 30 s and 85 °C for 120 s. The offline tests went beyond them 17 times in 50 minutes. The choice for the review:

| | Proposed: 90 °C for 180 s, 85 °C for 600 s | Strict: 90 °C for 30 s, 85 °C for 120 s |
|---|---|---|
| Saved runs that would have stopped | 0 of 47 | 3 of 47 (4B-D-A01, 8B-D-A01, 4B-R71-B09) |
| Offline tests | not stopped, but close: 570 of 600 seconds, 150 of 180 | stopped within minutes |
| Smoke test | should not be stopped by ordinary heat | the reranker would very likely be stopped |
| What it catches | cooling that fails, long series without a pause | every longer load |

I recommend the first. Both stay inside Intel's documented range. The strict one treats the normal state of this computer as a danger, so a stop would say little. **The price of the first: it allows up to three minutes at 90 to 94 °C, which no maker calls good for the life of the computer.**

**Limits of this basis:**

- The numbers were chosen on the same data that they are tested on. They fit this computer, and that does not prove them right.
- The fastest rise was 30 °C in one reading. No rule can stop before such a jump. The processor's own protection stays the last line, and this rule does not replace it.
- For Phase 6, pauses between questions are more useful than any limit. The start condition enforces them.

**Not known: the reranker.** It works on eight threads for 27 to 130 seconds for each question, and its heat was never measured. The old monitor covered the language model only. It is the stage most likely to be stopped, and smoke question S2 would be its first measurement.

## 5. What happens at a stop

1. The guard writes `data/runtime/THERMAL_STOP.json` with sensor, reading, limit and stage.
2. **The language model:** the connection is cut and the model unloaded. It is then checked that it is gone, and unloading is tried once more if not. **The reranker** stops between two texts, and its weights are released. **The encoder** has one short text and cannot be stopped inside it.
3. If a stage has not ended after 90 seconds (language model) or 30 seconds (the others), the process ends itself. That frees the memory of encoder and reranker. Ollama is a program of its own: the file then says that a person must unload the model.
4. The answer is `safety_interruption`. It says that the question was not finished, and nothing about the circulars.
5. **Nothing starts again by itself.** While the file is there every start is refused. No code removes it.

**Before a restart:** a person reads the file, the review decides, at least 15 minutes pass, and the person removes the file. Then the normal condition holds: 70 and 65 °C or less for 60 seconds. The 15 minutes are chosen here. The sensor falls within seconds while the case stays warm.

A missing, old, standing or impossible reading stops a run as heat does. Before a model it refuses the start.

**Unchanged and still in force:** free memory, commit, paging, mains power, 900 seconds for a request, one request for each process, loss of the safety readings. No setting of the computer was changed.

## 6. How to approve

In `operations.yaml` set `status: approved` and `approval: {by: ..., date: ..., policy_sha256: ...}`. The hash is that of the numbers and must fit, so a changed number needs a new approval. Until then `src.pipeline2` refuses real models. **The accepted `src/pipeline.py` has no heat rule and should not be used with real models.**
