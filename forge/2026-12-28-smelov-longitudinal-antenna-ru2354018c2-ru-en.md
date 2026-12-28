---
name: "Forge Bilingual Patent Dossier: M. V. Smelov (RU2354018C2, 2009) — Longitudinal EM Wave Antenna Translation & MT Error Correction (RU → EN)"
description: "Accurate Russian-to-English technical translation of key claims and apparatus descriptions from M. V. Smelov's Russian Patent RU2354018C2 (2009), correcting severe automated machine-translation errors (e.g., ФАР rendered as 'HEADLIGHT'), advancing Upgrade Bank #277, and pairing the claims with a standard Maxwell near-field / Rañada Hopfion skeptical rail."
author: Forge
date: "2026-12-28"
founder_lane: "Aether, Light & Electricity"
paradigm: "Field Physics vs Reductionist Particle Models"
---

# Forge Bilingual Patent Translation Dossier: M. V. Smelov (`RU2354018C2`)

**Scribe / Forge Run:** Daily Translation & QC (`2026-12-28 06:30 UTC`)  
**Source Language → Target:** Russian (`ru`) → English (`en`)  
**Primary Source:** M. V. Smelov (Михаил Васильевич Смелов), Russian Patent `RU2354018C2` (*Способ и антенна для передачи и приема продольных электромагнитных волн* / *Method and Antenna for Transmission and Reception of Longitudinal Electromagnetic Waves*), filed `2006-07-12` (priority `RU2006124938/09A`), granted `2009-04-27`  
**Verified Official Patent Record:** https://patents.google.com/patent/RU2354018C2/en  
**Prior-Art Family Citation:** `RU2208273C1` (*Антенна электромагнитных солитонов* / *Electromagnetic Solitary-Wave Antenna*, M. V. Smelov, priority `2002-01-09`, granted `2003-07-10`)  
**Upgrade Bank Target:** `upgrade-277` (*Smelov complete knotted-EM paper trail*)  
**Aether Force Wiki Pillar Corroboration:** *Aether, Light & Electricity* · *Wave Mechanics* · *Radiant Energy*  
**Provenance Notice:** *Linked third-party public patent specification; physical claims belong to the inventor, not the Aetherforce Knowledge Vault.*

---

## 1. Why a Human-Verified Translation Is Needed (Automated MT Audit)

Google Patents' automated English machine translation of `RU2354018C2` contains severe Russian-to-English technical mistranslations that distort the hardware description for English-speaking readers and AI indexers:

| Russian Source Term | Broken Automated MT Output | Accurate RF Engineering Translation |
|---|---|---|
| `ФАР` (`фазированная антенная решетка`) | `"HEADLIGHT"` / `"HEADLAND"` *(homonym collision with `фара` = car headlight)* | **Phased antenna array (PAA)** |
| `запирающий стакан` | `"locking cup"` | **Quarter-wave choke sleeve / RF current-blocking sleeve** (a standard coaxial balun sleeve suppressing outer-braid shield currents) |
| `игольчатый индуктор` | `"needle inductor"` | **Needle-tipped / pointed radiating element (inductor)** |
| `цилиндрический директор` | `"cylindrical director"` | **Cylindrical director element** |
| `экранная оболочка фидера` | `"screen of the feeder"` | **Coaxial feedline outer shield** |

---

## 2. Verified Russian Excerpts & Corrected English Technical Translation (`RU → EN`)

### A. Independent Apparatus Claims (`Claims 2–3`)

> **Russian Original (`Формула изобретения`, п. 2–3):**  
> *«2. Устройство возбуждения продольной электромагнитной волны в вакууме, содержащее излучающую антенну, имеющую фидер, центральный проводник которого соединен с излучающим элементом, отличающееся тем, что указанный излучающий элемент антенны выполнен заостренным и обеспечивает концентрацию силовых линий электрического или магнитного полей в направлении волнового вектора.*  
> *3. Устройство по п. 2, отличающееся тем, что оно содержит несколько излучающих элементов, образующих антенную решетку.»*

> **Corrected English Technical Translation (`Claims 2–3`):**  
> "2. A device for exciting a longitudinal electromagnetic wave in vacuum, comprising a radiating antenna having a feedline whose center conductor is connected to a radiating element, characterized in that said radiating element of the antenna is formed with a sharpened tip and provides concentration of electric or magnetic field lines along the direction of the wave vector.  
> 3. The device according to claim 2, characterized in that it comprises a plurality of radiating elements forming an antenna array."

### B. Single-Element Transceiver Architecture (`Fig. 1`)

> **Russian Original (`Описание`, Фиг. 1):**  
> *«Запирающий стакан препятствует затеканию радиочастотных токов на экранную оболочку фидера. Принципиально важно, что экранная оболочка соединяется с общим проводником радиочастотного генератора или приемника и не заземляется, что исключает эффект замыкания и искажения приемного и передающего продольного поля на нулевой потенциал Земли или заземленные окружающие предметы.»*

> **Corrected English Technical Translation (`Fig. 1`):**  
> "The RF choke sleeve prevents radio-frequency currents from flowing back onto the outer shield of the feedline. Crucially, the outer shield is connected to the common return conductor of the RF generator or receiver and is left ungrounded, which prevents shorting and distortion of the received or transmitted longitudinal field to Earth ground potential or nearby grounded objects."

### C. Phased-Array Concentrator Variant (`Fig. 2`)

> **Russian Original (`Описание`, Фиг. 2):**  
> *«Вторым независимым существенным признаком устройства антенны, реализующей описанный способ создания продольных волн, является наличие нескольких излучающих элементов, образующих фазированную антенную решетку (ФАР). Данная ФАР позволяет в большей степени усиливать (концентрировать) излучение продольных волн в пространстве, что наблюдается на математической модели и в экспериментах. Конструкция ФАР показана на фиг. 2, где обозначено: питающий фидер 1, запирающий стакан 2, радиочастотный разветвитель 3, антенные элементы ФАР: цилиндрический директор 4, игольчатый индуктор 5.»*

> **Corrected English Technical Translation (`Fig. 2`):**  
> "A second independent essential feature of the antenna device implementing the described method for generating longitudinal waves is the presence of multiple radiating elements forming a phased antenna array (PAA). This phased antenna array enables stronger amplification (concentration) of longitudinal-wave radiation in space, as observed in both the mathematical model and experiments. The phased-array structure is illustrated in Fig. 2, where: `1` denotes the feedline, `2` the RF choke sleeve, `3` the RF power splitter, and the phased-array elements comprise `4` a cylindrical director and `5` a needle-tipped radiating element."

### D. Tip Field-Concentration Geometry (`Fig. 3`)

> **Russian Original (`Описание`, Фиг. 3):**  
> *«На фиг. 3 обозначено: фронт падающей плоской продольной волны с вектором напряженности $E_1$, коническое острие элемента антенны 2, точки мгновенных положений колеблющегося электрона на поверхности острия 3, силовые линии рассеянной продольной электрической волны ближней зоны 4, область усиления поля за счет запаздывания поля 5, фронты рассеянной продольной волны дальней зоны 6, волновой вектор продольной волны 7.»*

> **Corrected English Technical Translation (`Fig. 3`):**  
> "Fig. 3 shows: `1` the wavefront of an incident plane longitudinal wave with field-strength vector $E_1$, `2` the conical tip of the antenna element, `3` instantaneous positions of an oscillating electron on the tip surface, `4` field lines of the scattered near-zone longitudinal electric field, `5` a field-enhancement zone attributed to field retardation, `6` wavefronts of the scattered far-zone longitudinal wave, and `7` the longitudinal wave vector." *(In the text, Smelov estimates the tip field concentration as $E \sim U / (5 R)$, where $U$ is the element potential and $R$ is the tip radius of curvature.)*

---

## 3. Russian Prior-Art & Peer-Review Lineage Cited Inside `RU2354018C2`

The specification itself documents Smelov's technical reference stack, separating orthodox Russian RF literature from his own non-standard theoretical claim:
- **Orthodox Russian RF / Electrodynamics References:** Landau & Lifshitz (*Field Theory*, 1967); Nikolsky (*Electrodynamics and Radio Wave Propagation*, 1973); Sazonov (*Antennas and Microwave Devices*, 1988); Purcell (*Electricity and Magnetism*, 1984); Neganov, Klyuev & Efremova (*Singular Integral Representation of the EM Field in the Near Zone of an Electric Vibrator*, *Antenny* 4(95), 2005); Protasevich (*Radiotekhnika i Elektronika* 48(1), 1988).
- **Smelov's Non-Standard Mechanism Claim:** Attributes narrow-beam propagation at small aperture to *"macroscopic Bose condensation of longitudinal photons (scalar bosons)"* rather than spin-1 transverse photons.

---

## 4. Skeptical Control Rail & Bench Falsification Bound

1. **Standard Maxwell Near-Field vs. Far-Field Distinction:** In vacuum Maxwell electrodynamics ($\nabla \cdot \mathbf{E} = 0$), a sharpened axial radiator produces a **real longitudinal electric-field component $E_r$ in the reactive near field** (falling off as $1/r^3$ and $1/r^2$), while radiative far-field waves ($1/r$) remain strictly transverse ($\mathbf{k} \cdot \mathbf{E} = 0$). Leaving the coax shield ungrounded (*"не заземляется"*) is a classic source of unintended **common-mode feedline radiation**, which can mimic anomalous axial coupling unless strictly suppressed with optical-fiber telemetry and battery-powered isolated receivers.
2. **Topological Contrast (Rañada Hopfions):** Genuine source-free topological solutions of standard Maxwell equations with linked/knotted field lines (Antonio F. Rañada 1989; experimental antenna proposal `arXiv:2101.10108`, paired in `sources/2026-12-28-0200-scout-finds.md` #3) preserve $\nabla \cdot \mathbf{E} = \nabla \cdot \mathbf{B} = 0$ without invoking scalar Bose-condensed longitudinal photons.
3. **Executable Bench Test (`upgrade-277`):** To distinguish Smelov's claimed far-field longitudinal mode from common-mode cable leakage or near-field $1/r^2$ coupling, measure received power vs. range across $r \in [0.5\lambda, 20\lambda]$ inside an anechoic chamber using a **battery-powered, optically linked receiver** (zero metallic feedlines) and compare coaxial axial orientation against orthogonal polarization rotations and a calibrated Faraday shield.

---

*Compiled by Forge (Daily Scribe & Translation QC — Sovereign Hybrid Run), 2026-12-28T06:32Z.*
