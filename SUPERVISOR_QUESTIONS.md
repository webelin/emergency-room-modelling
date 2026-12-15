# Offene Fragen für das Supervisor-Meeting

Sammlung aller unklaren Punkte aus `ModSimProjectSpecification_EmergencyRoom.pdf`, die wir mit unserem Supervisor klären (und ggf. als Modellannahmen im Bericht festhalten) wollen.

---

## 1. Öffnungszeit der Registration (07:30 vs. 08:00 Uhr)

**Stelle in der Angabe:**
> *"Patients start arriving at 7.30 a.m. and queue for registration. Doctors start work at 8.00 a.m."*

**Unklarheit:**
- Wird die **Registration** bereits ab **07:30 Uhr** bearbeitet (sodass die Patienten ab 07:30 registriert werden und danach im Wartebereich bis 08:00 Uhr auf die Ärzte in CW1/CW2 warten)?
- **Oder** startet die Registration selbst auch erst um **08:00 Uhr** (sodass alle Patienten zwischen 07:30 und 08:00 Uhr bereits *vor der Registration* in der Warteschlange stehen)?
- Starten Röntgen (X-Ray) und Gipszimmer (Plaster Room) ebenfalls um **08:00 Uhr**?

---

## 2. Ankunftsprozess: Parameter `0.3 minutes` (Rate vs. Mittelwert)

**Stelle in der Angabe:**
> *"The time between arrivals of patients is distributed exponentially with parameter 0.3 minutes."*

**Unklarheit:**
- Ist `0.3` als **Rate $\lambda = 0.3\text{ min}^{-1}$** gemeint (mittlerer Abstand $E[Y] = 1 / 0.3 \approx 3.33\text{ min}$, System bleibt stabil mit Auslastung $\rho < 1$)?
- **Oder** als **Mittelwert $E[Y] = 0.3\text{ min}$** ($\lambda \approx 3.33\text{ min}^{-1}$, also >3 Patienten pro Minute – führt zu starkem Rückstau / Morgenwelle)?
- Falls nicht eindeutig: Sollen wir eine Variante als Hauptmodell festlegen und die andere als Sensitivitätsanalyse vergleichen?

---

## 3. Umfang des Reports

**Unklarheit:**
- Gibt es eine festgelegte Seitenanzahl oder einen Seitenrahmen für den Bericht?
- Falls ja, welche Länge ist vorgesehen (zum Beispiel **X–Y Seiten**)?
- Müssen Titelblatt, Inhaltsverzeichnis, Abbildungsverzeichnis, Literaturverzeichnis und Anhänge bei der Seitenanzahl mitgezählt werden?

---

