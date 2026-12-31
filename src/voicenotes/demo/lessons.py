# ruff: noqa: E501
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Lesson:
    title: str
    folder: str | None
    language: str
    days_ago: int
    clock: tuple[int, int]
    turns: tuple[tuple[str, str], ...]
    tags: tuple[str, ...] = ()
    source: str = "microphone"
    named: dict[str, str] = field(default_factory=dict)
    recognised: tuple[str, ...] = ()
    hidden: tuple[str, ...] = ()
    insights: dict | None = None
    has_insights: bool = False


TEACHER = "Frau Lindner"

PHOTOSYNTHESIS = Lesson(
    title="Fotosynthese: Lichtreaktion und Calvin-Zyklus",
    folder="Biologie",
    language="de",
    days_ago=1,
    clock=(8, 2),
    tags=("Klausur", "Zellbiologie"),
    recognised=(TEACHER,),
    named={"Jonas": "Jonas", "Mira": "Mira"},
    has_insights=True,
    turns=(
        (TEACHER, "Guten Morgen zusammen. Setzt euch bitte, wir haben heute einiges vor."),
        (
            TEACHER,
            "Letzte Stunde ging es um den Aufbau des Blattes. Heute schauen wir, was in den Chloroplasten "
            "eigentlich passiert. Wer fasst kurz zusammen, wo wir stehen geblieben sind?",
        ),
        (
            "Mira",
            "Wir hatten, dass die meisten Chloroplasten im Palisadengewebe liegen, weil dort am meisten Licht "
            "ankommt.",
        ),
        (
            TEACHER,
            "Genau. Und das Kohlenstoffdioxid kommt woher?",
        ),
        ("Jonas", "Durch die Spaltöffnungen, also die Stomata. Die sind meistens an der Unterseite."),
        (
            TEACHER,
            "Sehr gut. Dann schreibt bitte als Überschrift: Fotosynthese, Lichtreaktion und Calvin-Zyklus. "
            "Die Gesamtgleichung kennt ihr aus der Mittelstufe. Wer traut sich?",
        ),
        (
            "Emil",
            "Sechs Kohlenstoffdioxid plus sechs Wasser ergibt Glucose und sechs Sauerstoff. Und man braucht "
            "Licht dafür.",
        ),
        (
            TEACHER,
            "Richtig. Diese Gleichung ist praktisch, aber sie verschweigt fast alles. Sie sagt nicht, dass es zwei "
            "Abschnitte gibt, und sie sagt nicht, wo der Sauerstoff herkommt.",
        ),
        (
            TEACHER,
            "Der erste Abschnitt ist die Lichtreaktion. Sie läuft an der Thylakoidmembran ab. Der zweite ist der "
            "Calvin-Zyklus, und der findet im Stroma statt, also in der Flüssigkeit um die Thylakoide herum.",
        ),
        ("Mira", "Ist der Calvin-Zyklus dann die Dunkelreaktion? So steht es bei mir im alten Buch."),
        (
            TEACHER,
            "Ja, der Begriff ist aber irreführend. Der Calvin-Zyklus braucht das Licht nicht direkt, aber er braucht "
            "die Produkte der Lichtreaktion. Im Dunkeln kommt er deshalb schnell zum Erliegen.",
        ),
        ("Mira", "Also lieber lichtunabhängige Reaktion schreiben?"),
        (
            TEACHER,
            "Das ist besser, ja. In der Klausur akzeptiere ich beides, solange ihr den Zusammenhang erklären könnt.",
        ),
        (
            TEACHER,
            "Bevor wir in die Membran gehen, noch ein Blick auf die Farbstoffe. Warum sind Blätter grün?",
        ),
        ("Emil", "Weil Chlorophyll grün ist."),
        (TEACHER, "Das ist die Antwort aus der Grundschule. Was heißt das denn physikalisch?"),
        (
            "Jonas",
            "Es nimmt blaues und rotes Licht auf. Das grüne wird zurückgeworfen oder geht durch, und das sehen wir.",
        ),
        (
            TEACHER,
            "So ist es vollständig. Chlorophyll a hat zwei Maxima, eines im blauen Bereich bei etwa 430 Nanometern und "
            "eines im roten bei etwa 660. Dazwischen liegt die sogenannte Grünlücke.",
        ),
        (
            TEACHER,
            "Dazu kommen Chlorophyll b und die Carotinoide. Sie nehmen Licht in etwas anderen Bereichen auf und geben "
            "die Energie an das Chlorophyll a im Reaktionszentrum weiter. Deshalb heißen sie Hilfspigmente.",
        ),
        ("Sophie", "Sind das die gelben Farbstoffe im Herbst?"),
        (
            TEACHER,
            "Genau die. Im Herbst baut der Baum das Chlorophyll ab und zieht wertvolle Stoffe wie den Stickstoff aus "
            "den Blättern zurück. Die Carotinoide bleiben länger, und auf einmal sieht man sie. Da waren sie den "
            "ganzen Sommer.",
        ),
        (
            TEACHER,
            "Auf dem Arbeitsblatt seht ihr zwei Kurven übereinander. Die eine ist das Absorptionsspektrum, die andere "
            "das Wirkungsspektrum. Was fällt euch auf?",
        ),
        (
            "Mira",
            "Die sehen fast gleich aus. Da, wo viel Licht aufgenommen wird, ist auch die Fotosynthese am stärksten.",
        ),
        ("Jonas", "Aber im grünen Bereich ist das Wirkungsspektrum nicht null."),
        (
            TEACHER,
            "Sehr genau hingeschaut. Das liegt an den Hilfspigmenten, und auch daran, dass grünes Licht im Blatt "
            "mehrfach hin und her gestreut wird, bis ein Teil davon doch aufgenommen wird.",
        ),
        (
            TEACHER,
            "Gezeigt hat das Theodor Engelmann schon 1882, und zwar mit einem wunderschönen Versuch. Er hat eine "
            "Fadenalge unter dem Mikroskop mit einem Spektrum beleuchtet und Bakterien dazugegeben, die Sauerstoff "
            "brauchen. Wo haben sie sich gesammelt?",
        ),
        ("Mira", "Im blauen und im roten Licht, weil die Alge dort am meisten Sauerstoff abgibt."),
        (
            TEACHER,
            "Richtig. Die Bakterien waren sein Messgerät. Ich finde das bis heute genial, weil er keinerlei Elektronik "
            "hatte.",
        ),
        ("Emil", "Und woher wusste er, dass die Bakterien nicht einfach das Licht mögen?"),
        (
            TEACHER,
            "Das ist die Frage nach der Kontrolle, und die gehört zu jedem Experiment. Man kann dieselben Bakterien "
            "ohne Alge beleuchten. Dann verteilen sie sich gleichmäßig. Merkt euch das für die Klausur, nach einer "
            "Kontrolle wird fast immer gefragt.",
        ),
        (
            TEACHER,
            "Fangen wir mit der Lichtreaktion an. In der Thylakoidmembran sitzen zwei Fotosysteme. Wir beginnen mit "
            "Fotosystem zwei, auch wenn das von der Nummer her unlogisch klingt.",
        ),
        ("Jonas", "Warum heißt das zweite zwei, wenn es zuerst kommt?"),
        (
            TEACHER,
            "Weil es später entdeckt wurde. Die Nummern folgen der Entdeckung und nicht dem Ablauf.",
        ),
        (
            TEACHER,
            "Das Reaktionszentrum von Fotosystem zwei heißt P680, weil es Licht mit einer Wellenlänge von 680 "
            "Nanometern besonders gut aufnimmt. Wenn ein Photon eintrifft, wird ein Elektron angeregt und an einen "
            "Akzeptor abgegeben.",
        ),
        ("Emil", "Und dann fehlt dem Chlorophyll ein Elektron."),
        (
            TEACHER,
            "Ganz genau, und diese Lücke muss gefüllt werden. Woher kommt das neue Elektron?",
        ),
        ("Jonas", "Aus dem Wasser?"),
        (
            TEACHER,
            "Aus dem Wasser. Das ist die Fotolyse des Wassers. Zwei Moleküle Wasser werden gespalten, dabei entstehen "
            "vier Elektronen, vier Protonen und ein Molekül Sauerstoff.",
        ),
        (
            TEACHER,
            "Und damit habt ihr die Antwort von vorhin. Der Sauerstoff, den wir atmen, stammt aus dem Wasser und nicht "
            "aus dem Kohlenstoffdioxid. Bitte unterstreichen, das kommt fast sicher dran.",
        ),
        ("Sophie", "Wie hat man das eigentlich herausgefunden?"),
        (
            TEACHER,
            "Schöne Frage. Mit markiertem Sauerstoff. Man hat Algen Wasser mit dem schweren Isotop Sauerstoff 18 "
            "gegeben, und das tauchte dann im freigesetzten Sauerstoff wieder auf. Ruben und Kamen haben das 1941 "
            "gezeigt.",
        ),
        (
            TEACHER,
            "Zurück zum Elektron. Es wandert über eine Elektronentransportkette zu Fotosystem eins. Auf dem Weg "
            "gibt es Energie ab, und mit dieser Energie werden Protonen in den Innenraum der Thylakoide gepumpt.",
        ),
        ("Mira", "Das ist dann wie bei der Atmungskette, oder?"),
        (
            TEACHER,
            "Das Prinzip ist dasselbe. Es entsteht ein Protonengradient, innen viele Protonen, außen wenige. Die "
            "Protonen strömen durch die ATP-Synthase zurück, und dabei wird ATP gebildet.",
        ),
        (
            TEACHER,
            "Am Fotosystem eins, das Reaktionszentrum heißt P700, wird das Elektron noch einmal mit Licht angeregt. "
            "Am Ende wird es auf NADP plus übertragen, und es entsteht NADPH.",
        ),
        (
            "Emil",
            "Moment, ich komme nicht mit. Was ist jetzt noch mal der Unterschied zwischen ATP und NADPH?",
        ),
        (
            TEACHER,
            "ATP liefert Energie. NADPH liefert Elektronen und Wasserstoff, es ist ein Reduktionsmittel. Beides wird "
            "gleich im Calvin-Zyklus gebraucht.",
        ),
        ("Emil", "Okay, danke. Das hilft."),
        (
            TEACHER,
            "Dann jetzt der Calvin-Zyklus. Er hat drei Phasen, und die solltet ihr der Reihe nach nennen können. "
            "Fixierung, Reduktion, Regeneration.",
        ),
        (
            TEACHER,
            "In der Fixierung bindet das Enzym RuBisCO ein Molekül Kohlenstoffdioxid an einen Zucker mit fünf "
            "Kohlenstoffatomen, das Ribulose-1,5-bisphosphat. Es entsteht kurz ein Körper mit sechs Kohlenstoffatomen, "
            "der sofort in zwei Moleküle mit je drei Kohlenstoffatomen zerfällt.",
        ),
        ("Jonas", "Ist RuBisCO nicht das häufigste Protein überhaupt?"),
        (
            TEACHER,
            "Es gilt als eines der häufigsten Proteine der Erde, ja. Das liegt auch daran, dass es ziemlich langsam "
            "arbeitet und die Pflanze deshalb viel davon braucht.",
        ),
        (
            TEACHER,
            "In der Reduktion werden diese Moleküle mit ATP und NADPH zu einem Zucker mit drei Kohlenstoffatomen "
            "umgebaut, zu Glycerinaldehyd-3-phosphat. Das ist das eigentliche Produkt.",
        ),
        ("Sophie", "Also gar nicht Glucose?"),
        (
            TEACHER,
            "Nicht direkt. Glucose, Stärke oder Saccharose werden erst danach daraus aufgebaut. Deshalb ist die "
            "Gesamtgleichung eben nur eine Bilanz.",
        ),
        (
            TEACHER,
            "Und in der Regeneration wird aus dem größten Teil der Moleküle wieder der Akzeptor hergestellt, damit der "
            "Kreislauf weitergehen kann. Von sechs Molekülen verlässt nur eines den Zyklus.",
        ),
        ("Mira", "Was passiert, wenn man das Licht ausschaltet, aber genug Kohlenstoffdioxid da ist?"),
        (
            TEACHER,
            "Überlegt mal zusammen mit der Nachbarin oder dem Nachbarn. Ihr habt eine Minute.",
        ),
        (
            "Sophie",
            "Wir denken, dass ATP und NADPH fehlen. Dann kann die Reduktion nicht mehr laufen, und der Akzeptor wird "
            "auch nicht mehr nachgebildet.",
        ),
        (
            TEACHER,
            "Sehr schön formuliert. Der Akzeptor wird noch eine kurze Zeit verbraucht, aber nicht mehr nachgeliefert. "
            "Genau so ein Diagramm bekommt ihr in der Klausur.",
        ),
        (
            TEACHER,
            "Dann kommen wir zu den Faktoren, von denen die Fotosynthese abhängt. Nehmt euch das zweite Diagramm vor. "
            "Auf der x-Achse steht die Lichtstärke, auf der y-Achse die Abgabe von Sauerstoff. Sophie, beschreibst du "
            "es bitte?",
        ),
        (
            "Sophie",
            "Am Anfang ist die Kurve unter null. Dann steigt sie fast gerade an, wird flacher und bleibt irgendwann "
            "auf einer Höhe.",
        ),
        (TEACHER, "Prima, erst beschreiben, dann deuten. Warum beginnt sie unter null?"),
        ("Emil", "Weil die Pflanze im Dunkeln nur atmet. Da verbraucht sie Sauerstoff."),
        (
            TEACHER,
            "Genau. Die Zellatmung läuft Tag und Nacht. Der Punkt, an dem die Kurve die Achse schneidet, heißt "
            "Lichtkompensationspunkt. Dort gibt die Pflanze so viel Sauerstoff ab, wie sie selbst verbraucht.",
        ),
        ("Jonas", "Und oberhalb davon macht sie Gewinn."),
        (
            TEACHER,
            "Schön gesagt, oberhalb macht sie Gewinn. Und wo die Kurve flach wird, ist die Lichtsättigung erreicht. "
            "Mehr Licht bringt dann nichts mehr. Woran liegt das?",
        ),
        ("Mira", "Dann begrenzt etwas anderes. Zum Beispiel das Kohlenstoffdioxid."),
        (
            TEACHER,
            "Richtig. Das ist das Gesetz vom begrenzenden Faktor. Der Faktor, der am weitesten vom Optimum entfernt "
            "ist, bestimmt die Geschwindigkeit. In der Luft sind nur etwa 0,04 Prozent Kohlenstoffdioxid, deshalb ist "
            "es bei vollem Sonnenlicht oft der Engpass.",
        ),
        ("Sophie", "Pumpen die deswegen in Gewächshäusern Kohlenstoffdioxid rein?"),
        (
            TEACHER,
            "Ja, genau deswegen. Bei Tomaten erhöht man den Gehalt zum Beispiel auf etwa das Doppelte, und der Ertrag "
            "steigt deutlich. Das lohnt sich aber nur, wenn auch genug Licht da ist.",
        ),
        (
            TEACHER,
            "Der dritte Faktor ist die Temperatur. Und jetzt wird es spannend. Bei schwachem Licht hat die Temperatur "
            "fast keinen Einfluss, bei starkem Licht einen großen. Hat jemand eine Idee, warum?",
        ),
        (
            "Jonas",
            "Vielleicht, weil der Calvin-Zyklus mit Enzymen arbeitet und die Lichtreaktion nicht so sehr?",
        ),
        (
            TEACHER,
            "Das ist der Kern. Die Aufnahme des Lichts selbst hängt kaum von der Temperatur ab. Die Enzyme im "
            "Calvin-Zyklus dagegen schon, dort gilt die RGT-Regel. Zehn Grad mehr, und die Reaktion läuft ungefähr "
            "doppelt so schnell, bis es den Enzymen zu warm wird.",
        ),
        ("Emil", "Also bei wenig Licht ist die Lichtreaktion der Engpass, und dann ist die Temperatur egal."),
        (TEACHER, "Emil, das hätte ich nicht besser sagen können. Schreibt diesen Satz bitte genau so auf."),
        (
            "Mira",
            "Und was ist mit Pflanzen in der Wüste? Da ist es ja heiß, und die müssen die Spaltöffnungen zumachen.",
        ),
        (
            TEACHER,
            "Damit nimmst du mir die nächste Folie vorweg. Wenn die Spaltöffnungen geschlossen sind, spart die Pflanze "
            "Wasser, aber es kommt kein Kohlenstoffdioxid mehr nach. Und dann macht RuBisCO einen Fehler. Es bindet "
            "Sauerstoff anstelle von Kohlenstoffdioxid. Das nennt man Fotorespiration, und sie kostet die Pflanze "
            "Energie.",
        ),
        (
            TEACHER,
            "Mais und Zuckerrohr haben dafür eine Lösung. Sie binden das Kohlenstoffdioxid zuerst mit einem anderen "
            "Enzym, der PEP-Carboxylase, und reichen es dann in andere Zellen weiter, in denen der Calvin-Zyklus "
            "läuft. Dort ist die Konzentration so hoch, dass der Fehler kaum noch vorkommt. Das sind die C4-Pflanzen.",
        ),
        ("Sophie", "Und Kakteen?"),
        (
            TEACHER,
            "Kakteen trennen nicht räumlich, sondern zeitlich. Sie öffnen die Spaltöffnungen nachts, wenn es kühler "
            "ist, speichern das Kohlenstoffdioxid als Äpfelsäure in der Vakuole und verarbeiten es am Tag. Man nennt "
            "sie CAM-Pflanzen.",
        ),
        ("Jonas", "Schmecken die dann morgens sauer?"),
        (
            TEACHER,
            "Das tun sie tatsächlich. Bei manchen Arten kann man den Unterschied zwischen morgens und abends "
            "schmecken. Bitte trotzdem nicht am Schulkaktus probieren.",
        ),
        (
            TEACHER,
            "Noch kurz zum Versuch mit der Wasserpest. Wir haben die Lampe verschoben und Bläschen gezählt. Bei zehn "
            "Zentimetern Abstand waren es im Mittel 42 pro Minute, bei zwanzig Zentimetern nur noch 13. Wie passt das "
            "zur Theorie?",
        ),
        ("Emil", "Doppelter Abstand heißt ein Viertel der Lichtstärke. Das kommt ungefähr hin."),
        (TEACHER, "Ungefähr, ja. Und welche Fehlerquellen hat das Zählen von Bläschen?"),
        ("Mira", "Die Bläschen sind unterschiedlich groß. Und ein Teil des Sauerstoffs löst sich im Wasser."),
        ("Sophie", "Und die Lampe macht das Wasser warm."),
        (
            TEACHER,
            "Drei sehr gute Punkte. Gegen die Wärme haben wir das Wasserglas dazwischengestellt, erinnert ihr euch? "
            "Wer es genauer haben will, fängt das Gas auf und misst das Volumen.",
        ),
        (
            TEACHER,
            "Zur Hausaufgabe. Lest bitte im Buch die Seiten 84 bis 87 und bearbeitet die Aufgaben zwei und drei. "
            "Zeichnet außerdem die Lichtreaktion als Schema, mit beiden Fotosystemen.",
        ),
        ("Jonas", "Bis wann?"),
        (
            TEACHER,
            "Bis Donnerstag. Und denkt daran, die Klausur ist am 14. Januar. Dran kommen Fotosynthese und Zellatmung.",
        ),
        ("Emil", "Kommen auch die Versuche dran, die wir gemacht haben?"),
        (
            TEACHER,
            "Der Versuch mit der Wasserpest kommt dran. Ihr solltet erklären können, warum die Zahl der Bläschen ein "
            "Maß für die Fotosyntheserate ist. So, das war es für heute.",
        ),
    ),
    insights={
        "summary": "Die Stunde erklärt, wie die Fotosynthese in zwei Abschnitten abläuft. An der Thylakoidmembran "
        "entstehen mit Licht ATP, NADPH und Sauerstoff, im Stroma baut der Calvin-Zyklus daraus und aus "
        "Kohlenstoffdioxid einen Zucker mit drei Kohlenstoffatomen auf. Am Ende geht es um die Klausur am 14. Januar.",
        "key_points": [
            "Die Lichtreaktion läuft an der Thylakoidmembran ab, der Calvin-Zyklus im Stroma.",
            "Der freigesetzte Sauerstoff stammt aus dem Wasser und nicht aus dem Kohlenstoffdioxid.",
            "Fotosystem zwei (P680) arbeitet vor Fotosystem eins (P700), die Nummern folgen der Entdeckung.",
            "Ein Protonengradient treibt die ATP-Synthase an.",
            "Der Calvin-Zyklus besteht aus Fixierung, Reduktion und Regeneration.",
            "Ohne Licht fehlen ATP und NADPH, der Akzeptor wird dann nicht mehr nachgebildet.",
            "Bei schwachem Licht begrenzt die Lichtreaktion, bei starkem Licht oft Kohlenstoffdioxid oder Temperatur.",
            "C4-Pflanzen und CAM-Pflanzen vermeiden die Fotorespiration räumlich oder zeitlich.",
        ],
        "tasks": [
            (
                "Buch Seite 84 bis 87 lesen, Aufgaben 2 und 3, bis Donnerstag",
                "Lest bitte im Buch die Seiten 84",
            ),
            (
                "Lichtreaktion mit beiden Fotosystemen als Schema zeichnen",
                "Zeichnet außerdem die Lichtreaktion",
            ),
            (
                "Für die Klausur am 14. Januar lernen: Fotosynthese und Zellatmung",
                "die Klausur ist am 14. Januar",
            ),
            ("Versuch mit der Wasserpest erklären können", "Ihr solltet erklären können"),
        ],
        "topics": ["Fotosynthese", "Lichtreaktion", "Calvin-Zyklus", "Chloroplast", "RuBisCO"],
    },
)

MEIOSIS = Lesson(
    title="Mitose und Meiose im Vergleich",
    folder="Biologie",
    language="de",
    days_ago=16,
    clock=(8, 5),
    tags=("Genetik", "Klausur"),
    recognised=(TEACHER,),
    hidden=("Tarek", "Mira"),
    turns=(
        (
            TEACHER,
            "Heute stellen wir zwei Teilungen nebeneinander, die ständig verwechselt werden. Die Mitose und die "
            "Meiose.",
        ),
        (
            TEACHER,
            "Die Mitose kennt ihr. Aus einer Zelle werden zwei, und beide haben denselben Chromosomensatz wie die "
            "Ausgangszelle. Wofür braucht der Körper das?",
        ),
        ("Tarek", "Für Wachstum und um Zellen zu ersetzen, zum Beispiel in der Haut."),
        (
            TEACHER,
            "Richtig. Die Meiose hat ein anderes Ziel. Sie bildet Keimzellen, und dafür muss der Chromosomensatz "
            "halbiert werden. Beim Menschen von 46 auf 23.",
        ),
        ("Mira", "Weil es sich sonst bei jeder Befruchtung verdoppeln würde."),
        (
            TEACHER,
            "Genau. Die Meiose besteht aus zwei Teilungen. In der ersten werden die homologen Chromosomen getrennt, "
            "in der zweiten die Schwesterchromatiden. Am Ende stehen vier Zellen mit einfachem Satz.",
        ),
        (
            TEACHER,
            "Jetzt kommt der Punkt, der für die Vielfalt entscheidend ist. In der Prophase eins lagern sich die "
            "homologen Chromosomen aneinander und tauschen Abschnitte aus. Das nennt man Crossing-over.",
        ),
        ("Tarek", "Passiert das auch in der Mitose?"),
        (
            TEACHER,
            "In aller Regel nicht. Dazu kommt, dass die Chromosomen in der Metaphase eins zufällig verteilt werden. "
            "Beim Menschen ergibt allein das über acht Millionen Kombinationen, nämlich zwei hoch 23.",
        ),
        ("Mira", "Und die Zellen nach der Meiose sind dann alle verschieden?"),
        (
            TEACHER,
            "Ja, genetisch verschieden. Nach der Mitose sind sie dagegen genetisch gleich, wenn keine Mutation "
            "auftritt. Legt dazu bitte eine Tabelle an, mit den Zeilen Ort, Ablauf, Ergebnis und Bedeutung.",
        ),
        (
            TEACHER,
            "Wer fertig ist, zeichnet die Metaphase eins für eine Zelle mit vier Chromosomen. Achtet darauf, dass die "
            "homologen Paare nebeneinander liegen.",
        ),
    ),
    insights={
        "summary": "Mitose und Meiose werden verglichen. Die Mitose liefert zwei genetisch gleiche Zellen, die Meiose "
        "vier verschiedene Keimzellen mit halbiertem Chromosomensatz.",
        "key_points": [
            "Mitose dient Wachstum und Erneuerung, Meiose der Bildung von Keimzellen.",
            "Beim Menschen halbiert die Meiose den Satz von 46 auf 23 Chromosomen.",
            "Crossing-over und zufällige Verteilung sorgen für genetische Vielfalt.",
        ],
        "tasks": [
            ("Tabelle mit Ort, Ablauf, Ergebnis und Bedeutung anlegen", "Legt dazu bitte eine Tabelle an"),
            ("Metaphase eins zeichnen", "zeichnet die Metaphase eins"),
        ],
        "topics": ["Mitose", "Meiose", "Crossing-over"],
    },
)

WEIMAR = Lesson(
    title="Weimarer Republik: das Krisenjahr 1923",
    folder="Geschichte",
    language="de",
    days_ago=6,
    clock=(11, 34),
    tags=("Abitur", "Weimar"),
    named={"Lehrer": "Herr Aydin"},
    turns=(
        (
            "Lehrer",
            "Schlagt bitte die Karte zum Ruhrgebiet auf. Im Januar 1923 marschieren französische und belgische "
            "Truppen dort ein. Was war der Anlass?",
        ),
        (
            "Schülerin",
            "Deutschland war mit den Reparationen im Rückstand, mit Lieferungen von Holz und Kohle.",
        ),
        (
            "Lehrer",
            "Richtig. Die Reichsregierung unter Cuno ruft daraufhin den passiven Widerstand aus. Arbeiter und Beamte "
            "sollen den Besatzern jede Mitarbeit verweigern. Das Problem ist, dass der Staat die Löhne weiterzahlt.",
        ),
        ("Schüler", "Und dafür druckt er Geld."),
        (
            "Lehrer",
            "Und dafür druckt er Geld. Die Inflation gab es schon seit dem Krieg, aber jetzt gerät sie völlig außer "
            "Kontrolle. Im November 1923 kostet ein Dollar rund 4,2 Billionen Mark.",
        ),
        (
            "Schülerin",
            "Wer hat davon eigentlich profitiert? In der Quelle klingt es, als hätten alle verloren.",
        ),
        (
            "Lehrer",
            "Gute Beobachtung. Verloren haben vor allem Menschen mit Ersparnissen, also große Teile des Mittelstands. "
            "Gewonnen haben Schuldner und Besitzer von Sachwerten. Auch der Staat war seine Kriegsschulden im Inland "
            "praktisch los.",
        ),
        (
            "Zweite Schülerin",
            "Das erklärt, warum viele der Republik danach nicht mehr vertraut haben.",
        ),
        (
            "Lehrer",
            "Das ist ein wichtiger Gedanke, den nehmen wir mit. Im September bricht Stresemann den passiven Widerstand "
            "ab. Das ist wirtschaftlich vernünftig, aber politisch riskant. Warum?",
        ),
        ("Schüler", "Weil die Rechten das als Verrat dargestellt haben."),
        (
            "Lehrer",
            "Genau. In Sachsen und Thüringen treten Kommunisten in die Landesregierungen ein, die Reichswehr greift "
            "ein. In Bayern versuchen Hitler und Ludendorff am 8. und 9. November einen Putsch, der vor der "
            "Feldherrnhalle scheitert.",
        ),
        ("Schülerin", "Und trotzdem hat die Republik überlebt."),
        (
            "Lehrer",
            "Ja, und das ist die eigentliche Frage für die Hausaufgabe. Mitte November kommt die Rentenmark, die "
            "Inflation endet. Schreibt eine Seite dazu, warum die Republik 1923 nicht untergegangen ist. Nennt "
            "mindestens drei Gründe.",
        ),
    ),
    insights={
        "summary": "Die Stunde zeichnet das Jahr 1923 nach: Ruhrbesetzung, passiver Widerstand, Hyperinflation, "
        "Putschversuch in München und die Rentenmark, mit der sich die Lage beruhigt.",
        "key_points": [
            "Anlass der Ruhrbesetzung waren Rückstände bei den Reparationen.",
            "Der passive Widerstand wurde mit neu gedrucktem Geld bezahlt.",
            "Sparer verloren, Schuldner und Besitzer von Sachwerten gewannen.",
            "Stresemann beendete den Widerstand im September.",
        ],
        "tasks": [
            (
                "Eine Seite schreiben: Warum ging die Republik 1923 nicht unter? Mindestens drei Gründe",
                "Schreibt eine Seite dazu",
            )
        ],
        "topics": ["Ruhrbesetzung", "Hyperinflation", "Hitlerputsch", "Rentenmark"],
    },
)

VERSAILLES = Lesson(
    title="Gruppenarbeit Versailler Vertrag",
    folder="Geschichte",
    language="de",
    days_ago=27,
    clock=(12, 20),
    tags=("Gruppenarbeit",),
    named={"Lea": "Lea"},
    turns=(
        ("Lea", "Wer hält eigentlich das Referat, machen wir das zu viert?"),
        ("Can", "Ich würde die Gebietsverluste nehmen, da habe ich schon die Karte."),
        ("Nora", "Dann nehme ich Artikel 231, also die Schuldfrage. Das ist ja der umstrittenste Teil."),
        ("Lea", "Gut. Paul, machst du die militärischen Bestimmungen?"),
        ("Paul", "Ja. Das war doch das Heer mit höchstens 100.000 Mann, und keine Luftwaffe."),
        (
            "Can",
            "Genau, und keine Wehrpflicht. Bei mir sind es Elsass-Lothringen an Frankreich, und Posen und Westpreußen "
            "gehen zum großen Teil an Polen.",
        ),
        (
            "Nora",
            "Wichtig finde ich, dass in Artikel 231 das Wort Schuld gar nicht steht. Da steht, dass Deutschland und "
            "seine Verbündeten als Urheber für die Schäden verantwortlich sind.",
        ),
        ("Lea", "Das ist super, damit können wir anfangen. Ich mache dann die Reaktionen in Deutschland."),
        ("Paul", "Treffen wir uns Montag noch mal in der Bibliothek?"),
        ("Lea", "Montag nach der sechsten. Bitte bringt jeder eine Folie mit, nicht mehr."),
    ),
    insights={
        "summary": "Vier Personen teilen ein Referat zum Versailler Vertrag auf und verabreden ein Treffen am Montag.",
        "key_points": [
            "Artikel 231 spricht von Verantwortung als Urheber, nicht wörtlich von Schuld.",
            "Das Heer wurde auf 100.000 Mann begrenzt, eine Luftwaffe war verboten.",
        ],
        "tasks": [
            ("Montag nach der sechsten Stunde in der Bibliothek treffen", "Montag nach der sechsten"),
            ("Bis Montag eine Folie pro Person", "Bitte bringt jeder eine Folie mit"),
        ],
        "topics": ["Versailler Vertrag", "Artikel 231", "Referat"],
    },
)

INDUCTION = Lesson(
    title="Induktion und lenzsche Regel",
    folder="Physik",
    language="de",
    days_ago=9,
    clock=(9, 48),
    tags=("Formeln",),
    source="file",
    turns=(
        (
            "Lehrerin",
            "Ich lasse jetzt den Magneten durch das Kupferrohr fallen. Schaut auf die Uhr. Der Eisenzylinder war "
            "sofort unten.",
        ),
        ("Schüler", "Der ist ja total langsam. Ist das Rohr magnetisch?"),
        (
            "Lehrerin",
            "Kupfer ist nicht magnetisch, das können wir gern mit einem Haftmagneten prüfen. Was sich hier ändert, ist "
            "der magnetische Fluss durch die Wand des Rohrs.",
        ),
        (
            "Lehrerin",
            "Wenn sich der Fluss durch eine Leiterschleife ändert, wird eine Spannung induziert. Das ist das "
            "Induktionsgesetz von Faraday. U gleich minus N mal d Phi nach d t.",
        ),
        ("Schülerin", "Wofür steht das Minus?"),
        (
            "Lehrerin",
            "Das Minus ist die lenzsche Regel. Der induzierte Strom ist immer so gerichtet, dass er seiner Ursache "
            "entgegenwirkt. Hier ist die Ursache der fallende Magnet, also wird er gebremst.",
        ),
        ("Schüler", "Und wo geht die Energie hin?"),
        (
            "Lehrerin",
            "Sehr gute Frage. Die Wirbelströme erwärmen das Rohr. Würde der Strom den Magneten beschleunigen, hätten "
            "wir Energie aus dem Nichts. Die lenzsche Regel ist also nichts anderes als Energieerhaltung.",
        ),
        ("Schülerin", "Dann würde ein Rohr mit einem Schlitz weniger bremsen?"),
        (
            "Lehrerin",
            "Richtig, weil sich die Ströme rundherum nicht mehr schließen können. Genau das messen wir nächste Woche. "
            "Bringt bitte einen Taschenrechner und euer Handy zum Filmen mit.",
        ),
    ),
    insights={
        "summary": "Am Fallrohrversuch wird das Induktionsgesetz eingeführt. Die lenzsche Regel erklärt, warum der "
        "Magnet gebremst wird, und folgt aus der Energieerhaltung.",
        "key_points": [
            "Eine Änderung des magnetischen Flusses induziert eine Spannung.",
            "Der induzierte Strom wirkt seiner Ursache entgegen.",
            "Die Bewegungsenergie wird durch Wirbelströme zu Wärme.",
        ],
        "tasks": [
            (
                "Nächste Woche Taschenrechner und Handy zum Filmen mitbringen",
                "Bringt bitte einen Taschenrechner",
            )
        ],
        "topics": ["Induktion", "Lenzsche Regel", "Wirbelströme"],
    },
)

BROKEN_FILE = Lesson(
    title="Physik Doppelstunde Schwingkreis",
    folder="Physik",
    language="de",
    days_ago=13,
    clock=(14, 11),
    source="file",
    turns=(),
)

FAUST = Lesson(
    title="Faust I: Prolog im Himmel",
    folder="Deutsch",
    language="de",
    days_ago=4,
    clock=(10, 41),
    tags=("Abitur", "Goethe"),
    named={"Lehrer": "Herr Okafor"},
    turns=(
        (
            "Lehrer",
            "Wir haben den Prolog im Himmel gelesen. Bevor wir deuten, bitte erst einmal nur beschreiben. Wer spricht "
            "hier mit wem?",
        ),
        (
            "Klara",
            "Zuerst loben die drei Erzengel die Schöpfung. Dann kommt Mephisto und redet mit dem Herrn.",
        ),
        ("Lehrer", "Und wie unterscheidet sich der Ton?"),
        (
            "Klara",
            "Die Engel sprechen sehr feierlich und regelmäßig. Mephisto ist eher ironisch, fast frech.",
        ),
        (
            "Ben",
            "Er sagt ja auch, dass der Mensch die Vernunft nur braucht, um tierischer als jedes Tier zu sein.",
        ),
        (
            "Lehrer",
            "Gute Textstelle. Damit haben wir zwei Menschenbilder. Mephisto hält den Menschen für verdorben. Was "
            "setzt der Herr dagegen?",
        ),
        ("Ben", "Es irrt der Mensch, solang er strebt."),
        (
            "Lehrer",
            "Vers 317, den solltet ihr auswendig können. Was heißt das für Faust? Ist Irren hier etwas Schlechtes?",
        ),
        (
            "Yuki",
            "Ich lese das eher als Trost. Wer strebt, macht Fehler, aber er bleibt trotzdem auf dem richtigen Weg. "
            "Weiter unten sagt er ja, ein guter Mensch in seinem dunklen Drange ist sich des rechten Weges wohl bewusst.",
        ),
        (
            "Lehrer",
            "Sehr genau gelesen. Und jetzt die Wette. Ist es überhaupt eine Wette?",
        ),
        (
            "Klara",
            "Mephisto bietet sie an, aber der Herr schlägt eigentlich nicht ein. Er erlaubt es ihm nur, solange Faust "
            "auf der Erde lebt.",
        ),
        (
            "Lehrer",
            "Das ist der Punkt, über den die Forschung streitet. Bitte haltet beide Lesarten fest. Zu morgen lest ihr "
            "die Szene Nacht bis Vers 521 und markiert alle Stellen, an denen Faust über Wissen spricht.",
        ),
    ),
    insights={
        "summary": "Der Kurs untersucht den Prolog im Himmel: Sprechweisen, zwei gegensätzliche Menschenbilder und die "
        "Frage, ob der Herr die Wette mit Mephisto wirklich annimmt.",
        "key_points": [
            "Mephisto spricht ironisch, die Erzengel feierlich.",
            "Vers 317: Es irrt der Mensch, solang er strebt.",
            "Ob es eine echte Wette gibt, ist in der Forschung umstritten.",
        ],
        "tasks": [
            (
                "Szene Nacht bis Vers 521 lesen und Stellen zum Thema Wissen markieren",
                "die Szene Nacht bis Vers 521",
            )
        ],
        "topics": ["Faust", "Menschenbild", "Wette"],
    },
)

ESSAY = Lesson(
    title="Feedback zur Erörterung",
    folder="Deutsch",
    language="de",
    days_ago=33,
    clock=(13, 6),
    turns=(
        (
            "Lehrkraft",
            "Deine Einleitung ist stark, du führst direkt zur Frage hin. Im Hauptteil springst du aber zwischen den "
            "Seiten hin und her.",
        ),
        ("Schüler", "Ich wollte jedes Argument sofort entkräften."),
        (
            "Lehrkraft",
            "Das kann man machen, dann braucht es aber klare Übergänge. Leichter ist das Sanduhrprinzip. Erst die "
            "Gegenseite, vom stärksten zum schwächsten Argument, dann deine Seite, vom schwächsten zum stärksten.",
        ),
        ("Schüler", "Also kommt mein bestes Argument ganz am Ende?"),
        (
            "Lehrkraft",
            "Genau, das bleibt hängen. Und zu jeder Behauptung gehören eine Begründung und ein Beispiel. Beim dritten "
            "Argument fehlt das Beispiel noch.",
        ),
        ("Schüler", "Dann überarbeite ich den Hauptteil und schicke ihn Ihnen am Freitag."),
    ),
    insights={
        "summary": "Rückmeldung zu einer Erörterung. Die Einleitung überzeugt, der Hauptteil soll nach dem "
        "Sanduhrprinzip neu geordnet werden.",
        "key_points": [
            "Gegenseite zuerst, vom stärksten zum schwächsten Argument.",
            "Eigene Seite danach, das beste Argument am Ende.",
        ],
        "tasks": [
            ("Beispiel zum dritten Argument ergänzen", "Beim dritten Argument fehlt das Beispiel"),
            ("Hauptteil überarbeiten und am Freitag schicken", "Dann überarbeite ich den Hauptteil"),
        ],
        "topics": ["Erörterung", "Sanduhrprinzip"],
    },
)

TIDES = Lesson(
    title="Guest talk: why there are two tides a day",
    folder="Physik",
    language="en",
    days_ago=20,
    clock=(15, 0),
    tags=("English", "Talk"),
    source="file",
    named={"Speaker": "Dr. Whitlock"},
    turns=(
        (
            "Speaker",
            "Thank you for having me. I want to start with a question that sounds simple. If the Moon pulls the water "
            "towards it, why do most coasts get two high tides a day and not one?",
        ),
        (
            "Speaker",
            "The usual picture shows one bulge of water facing the Moon. That part feels right. The surprising part is "
            "that there is a second bulge on the far side of the Earth.",
        ),
        (
            "Speaker",
            "The key is that gravity gets weaker with distance. The near side is pulled a little more than the centre "
            "of the Earth, and the far side is pulled a little less. What matters is the difference.",
        ),
        ("Student", "So the far side is sort of left behind?"),
        (
            "Speaker",
            "That is a good way to put it. Relative to the centre of the Earth, the water on both sides is stretched "
            "away. The Earth turns underneath those two bulges, so a coast passes through both.",
        ),
        ("Student", "But the high tides are not exactly twelve hours apart. Our app says twelve and a half."),
        (
            "Speaker",
            "Exactly, about twelve hours and twenty five minutes. While the Earth turns, the Moon moves along its "
            "orbit, so the Earth has to turn a little further to catch up.",
        ),
        ("Second student", "Does the Sun do this too?"),
        (
            "Speaker",
            "It does, with a bit less than half the strength of the Moon. When Sun and Moon line up, at new moon and "
            "full moon, the effects add up. We call that a spring tide, and it has nothing to do with the season.",
        ),
        (
            "Speaker",
            "One warning before we finish. Real coastlines are messy. The shape of a bay can turn a small tide into a "
            "huge one. In the Bay of Fundy in Canada the range can reach around sixteen metres.",
        ),
    ),
    insights={
        "summary": "A guest speaker explains why most coasts see two high tides a day. The cause is the difference in "
        "the Moon's pull across the Earth, which stretches the oceans on both sides.",
        "key_points": [
            "Tides come from the difference in gravity between the near side, the centre and the far side.",
            "High tides are about 12 hours and 25 minutes apart because the Moon moves on.",
            "The Sun adds a bit less than half of the effect, which gives spring tides.",
        ],
        "tasks": [],
        "topics": ["Tides", "Gravity", "Spring tide"],
    },
)

STUDY_GROUP = Lesson(
    title="Study group: correlation and causation",
    folder=None,
    language="en",
    days_ago=11,
    clock=(17, 25),
    tags=("English", "Statistics"),
    turns=(
        ("Amira", "Okay, question four. Ice cream sales and drowning accidents rise together. Explain why."),
        ("Theo", "Because of summer. It is hot, so people swim more and eat more ice cream."),
        ("Amira", "Right, so the temperature is the confounding variable."),
        (
            "Theo",
            "And a correlation of 0.8 only tells us how close the points are to a line. It does not tell us which way "
            "the cause goes, or if there is one at all.",
        ),
        ("Priya", "How would you actually show causation then?"),
        (
            "Theo",
            "With an experiment. You assign people to groups at random, change one thing, and keep the rest the same.",
        ),
        ("Priya", "That makes sense. You cannot really do that with drowning though."),
        (
            "Amira",
            "No, so there you compare days with the same temperature and look if ice cream still makes a difference.",
        ),
        ("Priya", "Good, I will write that down. Shall we do question five tomorrow?"),
    ),
    insights={
        "summary": "The group works through an exercise on correlation and causation, using ice cream sales and "
        "drowning accidents as the example.",
        "key_points": [
            "Temperature is the confounding variable.",
            "A correlation does not show the direction of a cause.",
            "Random assignment in an experiment can show causation.",
        ],
        "tasks": [("Work on question five tomorrow", "Shall we do question five tomorrow?")],
        "topics": ["Correlation", "Causation", "Confounding variable"],
    },
)

LIVE = Lesson(
    title="Osmose",
    folder=None,
    language="de",
    days_ago=0,
    clock=(8, 0),
    recognised=(TEACHER,),
    turns=(
        (TEACHER, "Dann fangen wir an."),
        (
            TEACHER,
            "Vor euch liegen zwei Kartoffelstücke. Das eine lag in Leitungswasser, das andere in Salzwasser.",
        ),
        ("Emil", "Das eine ist total weich geworden."),
        (TEACHER, "Welches von beiden?"),
        ("Emil", "Das aus dem Salzwasser."),
        (TEACHER, "Gut beobachtet. Bevor wir es erklären, wer erinnert sich an den Begriff Diffusion?"),
        ("Mira", "Teilchen verteilen sich von allein, bis die Konzentration überall gleich ist."),
        (
            TEACHER,
            "Richtig. Jetzt stellen wir eine Membran dazwischen, die Wasser durchlässt, aber Salz nicht. So eine "
            "Membran nennt man selektiv permeabel.",
        ),
        ("Mira", "Dann kann nur noch das Wasser wandern."),
        (
            TEACHER,
            "Genau, und das ist Osmose. Das Wasser strömt insgesamt dorthin, wo mehr gelöste Teilchen sind.",
        ),
        ("Emil", "Also zieht das Salz das Wasser aus der Kartoffel?"),
        (
            TEACHER,
            "Im Ergebnis ja. Außen ist die Konzentration an Salz höher, deshalb verliert die Zelle Wasser. Der Druck "
            "in der Vakuole sinkt, und das Stück wird weich.",
        ),
        ("Mira", "Und im Leitungswasser ist es umgekehrt?"),
        (
            TEACHER,
            "Dort nimmt die Zelle Wasser auf, bis die Zellwand dagegenhält. Diesen Druck nennt man Turgor.",
        ),
        (TEACHER, "Könnt ihr damit erklären, warum Salat mit Dressing nach einer Stunde schlaff ist?"),
        ("Emil", "Ah, weil im Dressing Salz ist und das Wasser aus den Blättern strömt."),
        (
            TEACHER,
            "Perfekt. Schreibt bitte beide Fälle ins Heft, hypertonisch und hypotonisch, jeweils mit einer Skizze "
            "der Zelle.",
        ),
        ("Mira", "Hypertonisch heißt, dass außen mehr gelöste Teilchen sind, oder?"),
        (
            TEACHER,
            "Ja. Hypertonisch ist die Lösung mit der höheren Konzentration, hypotonisch die mit der niedrigeren. Sind "
            "beide gleich, sagt man isotonisch.",
        ),
        ("Emil", "Wie bei den isotonischen Getränken."),
        (TEACHER, "Genau daher kommt der Name. Sie haben etwa dieselbe Konzentration wie euer Blut."),
    ),
    insights={
        "summary": "Mit Kartoffelstücken in Salzwasser und Leitungswasser wird Osmose erklärt. Wasser strömt durch die "
        "Membran dorthin, wo mehr gelöste Teilchen sind.",
        "key_points": [
            "Osmose ist Diffusion von Wasser durch eine selektiv permeable Membran.",
            "In hypertonischer Lösung verliert die Zelle Wasser, der Turgor sinkt.",
        ],
        "tasks": [("Beide Fälle mit Skizze ins Heft zeichnen", "Schreibt bitte beide Fälle ins Heft")],
        "topics": ["Osmose", "Diffusion", "Turgor"],
    },
)

IMPORTED = Lesson(
    title="Passatkreislauf",
    folder=None,
    language="de",
    days_ago=0,
    clock=(8, 0),
    source="file",
    recognised=(TEACHER,),
    turns=(
        (
            TEACHER,
            "Am Äquator steht die Sonne fast senkrecht, die Luft erwärmt sich stark und steigt auf. Am Boden entsteht "
            "dadurch ein Tiefdruckgebiet, die innertropische Konvergenzzone.",
        ),
        ("Schüler", "Regnet es deshalb dort fast jeden Tag?"),
        (
            TEACHER,
            "Ja. Beim Aufsteigen kühlt die Luft ab, der Wasserdampf kondensiert, und es kommt zu kräftigen Schauern am "
            "Nachmittag.",
        ),
        (
            TEACHER,
            "In der Höhe strömt die Luft polwärts und sinkt etwa bei 30 Grad Breite wieder ab. Dabei erwärmt sie sich "
            "und wird trocken. Deshalb liegen genau dort große Wüsten wie die Sahara.",
        ),
        ("Schülerin", "Und der Passat ist der Wind, der am Boden zurückweht?"),
        (
            TEACHER,
            "Genau. Er wird durch die Erdrotation abgelenkt. Auf der Nordhalbkugel kommt er deshalb aus Nordosten, auf "
            "der Südhalbkugel aus Südosten.",
        ),
        ("Schüler", "Verschiebt sich das im Lauf des Jahres?"),
        (
            TEACHER,
            "Ja, der Kreislauf wandert mit dem Sonnenstand. So entstehen Regenzeit und Trockenzeit in den Savannen.",
        ),
    ),
    insights={
        "summary": "Der Passatkreislauf erklärt den täglichen Regen am Äquator und die Wüsten bei 30 Grad Breite.",
        "key_points": [
            "Warme Luft steigt am Äquator auf und regnet ab.",
            "Bei etwa 30 Grad Breite sinkt trockene Luft ab.",
            "Der Kreislauf verschiebt sich mit dem Sonnenstand.",
        ],
        "tasks": [],
        "topics": ["Passat", "Klima", "Innertropische Konvergenzzone"],
    },
)

SEEDED = (
    PHOTOSYNTHESIS,
    FAUST,
    WEIMAR,
    INDUCTION,
    STUDY_GROUP,
    BROKEN_FILE,
    MEIOSIS,
    TIDES,
    VERSAILLES,
    ESSAY,
)
