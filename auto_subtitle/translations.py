"""Languages of the graphical interface.

The English texts are written directly in gui.py, inside tr(). To add a
language, add it to INTERFACE_LANGUAGES, TEXTS and LANGUAGE_NAMES.
"""
from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication

INTERFACE_LANGUAGES = {"en": "English", "de": "Deutsch"}

TEXTS = {"de": {
    # steps and buttons
    "Choose a video": "Video auswählen",
    "Check the text": "Text prüfen",
    "Pick a look": "Aussehen wählen",
    "Create subtitles": "Untertitel erstellen",
    "Cancel": "Abbrechen",
    "Choose another video": "Anderes Video auswählen",
    "Next: pick a look": "Weiter: Aussehen wählen",
    "Back to the text": "Zurück zum Text",
    "Save video…": "Video speichern…",
    # 1. choose a video
    "Drop it here": "Hier loslassen",
    "Drop a video here<br><br>or click to choose one":
        "Ein Video hierher ziehen<br><br>oder klicken, um eines auszuwählen",
    "Click to choose another one": "Klicken, um ein anderes auszuwählen",
    "Add another video": "Weiteres Video anhängen",
    "Start:": "Anfang:",
    "End:": "Ende:",
    "Seconds left out at the start of this video": "So viele Sekunden am Anfang dieses Videos weglassen",
    "Seconds left out at the end of this video": "So viele Sekunden am Ende dieses Videos weglassen",
    "{length} of {total}": "{length} von {total}",
    "Crossfade: picture and sound of the two videos blend into each other":
        "Überblenden: Bild und Ton der beiden Videos gehen ineinander über",
    "Cut": "Schnitt",
    "Move to the front": "Weiter nach vorne",
    "Move to the back": "Weiter nach hinten",
    "Remove": "Entfernen",
    "{count} videos, together {length}": "{count} Videos, zusammen {length}",
    "Joining the videos…": "Die Videos werden zusammengefügt…",
    "The videos could not be joined. Is there enough free space?":
        "Die Videos konnten nicht zusammengefügt werden. Ist genug freier Speicherplatz vorhanden?",
    "These videos have no sound, so there is nothing to write down.":
        "Diese Videos haben keinen Ton, also gibt es nichts aufzuschreiben.",
    "&Language spoken in the video:": "Gesprochene &Sprache im Video:",
    "Detect automatically": "Automatisch erkennen",
    "&Subtitles in:": "&Untertitel in:",
    "The language spoken": "Der gesprochenen Sprache",
    "English (translate)": "Englisch (übersetzen)",
    "&Accuracy:": "&Genauigkeit:",
    "Best (recommended)": "Am besten (empfohlen)",
    "Faster, more mistakes": "Schneller, mehr Fehler",
    "Fastest, many mistakes": "Am schnellsten, viele Fehler",
    "&Names and unusual words:": "&Namen und seltene Wörter:",
    "Optional, for example: Costa Rica, Tamarindo, pura vida":
        "Optional, zum Beispiel: Costa Rica, Tamarindo, pura vida",
    "Videos": "Videos",
    "All files": "Alle Dateien",
    "“{name}” is not a video that can be opened.":
        "„{name}“ ist kein Video, das geöffnet werden kann.",
    "This video has no sound, so there is nothing to write down.":
        "Dieses Video hat keinen Ton. Daher gibt es nichts aufzuschreiben.",
    # recognition
    "Getting ready…": "Wird vorbereitet…",
    "Downloading the speech recognition. This can take a while, but is only necessary once.":
        "Die Spracherkennung wird heruntergeladen. Das kann eine Weile dauern, "
        "ist aber nur einmal nötig.",
    "Listening and writing down the text…": "Der Text wird angehört und aufgeschrieben…",
    "The speech recognition could not be downloaded. Please check your internet connection "
    "and try again.":
        "Die Spracherkennung konnte nicht heruntergeladen werden. Bitte die "
        "Internetverbindung prüfen und noch einmal versuchen.",
    "The text could not be recognised. Perhaps the computer ran out of memory. A faster "
    "setting for “Accuracy” needs less.":
        "Der Text konnte nicht erkannt werden. Vielleicht hatte der Computer zu wenig "
        "Arbeitsspeicher. Eine schnellere Einstellung bei „Genauigkeit“ braucht weniger.",
    "No speech was found in this video.": "In diesem Video wurde keine Sprache gefunden.",
    # 2. check the text
    "Double-click a line to correct it. To remove a line, delete its text.":
        "Zum Korrigieren auf eine Zeile doppelklicken. Um eine Zeile zu entfernen, "
        "ihren Text löschen.",
    "Time": "Zeit",
    "Text": "Text",
    "Listen to this line": "Diese Zeile anhören",
    "Your corrections are not saved in a video yet. Discard them?":
        "Die Korrekturen sind noch nicht in einem Video gespeichert. Verwerfen?",
    # 3. pick a look
    "Gold": "Gold",
    "Dark": "Dunkel",
    "Light": "Hell",
    "Ocean": "Ozean",
    "&Movement:": "&Bewegung:",
    "None": "Keine",
    "Colour the spoken word": "Gesprochenes Wort einfärben",
    "Words pop up": "Wörter springen auf",
    "&Size:": "&Größe:",
    "Small": "Klein",
    "Medium": "Mittel",
    "Large": "Groß",
    "&Position:": "&Position:",
    "Bottom": "Unten",
    "Middle": "Mitte",
    "Top": "Oben",
    "&Background:": "&Hintergrund:",
    "See-through": "Durchsichtig",
    "Solid": "Deckend",
    "My own colours and font": "Eigene Farben und Schrift",
    "Mine:": "Eigene:",
    "Mine 1": "Eigene 1",
    "Mine 2": "Eigene 2",
    "Changes are kept in “{name}”.": "Änderungen werden in „{name}“ gespeichert.",
    "Not kept as a look. Keep in:": "Nicht als Aussehen gespeichert. Speichern in:",
    "Replace “{name}” with these colours?": "„{name}“ durch diese Farben ersetzen?",
    "Font:": "Schrift:",
    "Text:": "Text:",
    "Background:": "Hintergrund:",
    "Spoken word:": "Gesprochenes Wort:",
    "Text colour": "Textfarbe",
    "Background colour": "Hintergrundfarbe",
    "Colour of the spoken word": "Farbe des gesprochenen Wortes",
    # 4. add a title
    "Add a title": "Titel hinzufügen",
    "Next: add a title": "Weiter: Titel hinzufügen",
    "Back to the look": "Zurück zum Aussehen",
    "Show a title at the start": "Am Anfang einen Titel zeigen",
    "&Text:": "&Text:",
    "&Font:": "&Schrift:",
    "Si&ze:": "Grö&ße:",
    "&Colour:": "&Farbe:",
    "&Edge:": "&Rand:",
    "Edge colour:": "Randfarbe:",
    "Outline": "Umriss",
    "Shadow": "Schatten",
    "Thickness:": "Stärke:",
    "Distance:": "Abstand:",
    "Colour of the title": "Farbe des Titels",
    "Colour of the outline or shadow": "Farbe von Umriss oder Schatten",
    "Start the title with:": "Titel beginnen mit:",
    "the subtitle look": "dem Aussehen der Untertitel",
    "the last used title style": "dem zuletzt verwendeten Titelstil",
    # 5. enhance
    "Enhance": "Verbessern",
    "Next: enhance": "Weiter: Verbessern",
    "Back to the title": "Zurück zum Titel",
    "Smooth skin": "Haut glätten",
    "Gentle": "Sanft",
    "Strong": "Stark",
    "Softens skin and fine wrinkles; hair, eyes and the background stay sharp. "
    "Saving takes longer.":
        "Macht Haut und feine Fältchen weicher; Haare, Augen und Hintergrund bleiben scharf. "
        "Das Speichern dauert länger.",
    "Nothing would be left of the video. Please cut off less.":
        "Vom Video bliebe nichts übrig. Bitte schneide weniger ab.",
    "Fade out at the end:": "Am Ende ausblenden:",
    "Picture and sound fade out to black and silence.":
        "Bild und Ton werden zu Schwarz und Stille ausgeblendet.",
    "Even out the volume": "Lautstärke angleichen",
    "Makes quiet videos louder and loud ones quieter, to the level that is usual on phones "
    "(−16\u00a0LUFS).":
        "Macht leise Videos lauter und laute leiser, auf den Pegel, der auf Handys üblich ist "
        "(−16\u00a0LUFS).",
    "Reduce background noise": "Hintergrundgeräusche verringern",
    "Lowers steady noise such as wind, hum or traffic. Voices may sound a little thinner.":
        "Dämpft gleichmäßige Geräusche wie Wind, Brummen oder Verkehr. Stimmen können etwas "
        "dünner klingen.",
    "Listen to {seconds} seconds": "{seconds} Sekunden anhören",
    "Plays the start of the speech as it will sound.":
        "Spielt den Anfang der Sprache so ab, wie er klingen wird.",
    "Measuring the volume…": "Die Lautstärke wird gemessen…",
    "The sound could not be measured.": "Der Ton konnte nicht gemessen werden.",
    # saving
    "Save the video with subtitles": "Video mit Untertiteln speichern",
    "{name} with subtitles": "{name} mit Untertiteln",
    "Video": "Video",
    "Please choose another name, so that your original video is kept.":
        "Bitte einen anderen Namen wählen, damit das ursprüngliche Video erhalten bleibt.",
    "All lines are empty, so there are no subtitles to save.":
        "Alle Zeilen sind leer. Daher gibt es keine Untertitel zu speichern.",
    "Saving the video…": "Das Video wird gespeichert…",
    "The video could not be saved. Is there enough free space, and are you allowed to save "
    "in this folder?":
        "Das Video konnte nicht gespeichert werden. Ist genug Speicherplatz frei, und darf "
        "in diesem Ordner gespeichert werden?",
    "Done! Your video was saved as\n“{name}”.": "Fertig! Das Video wurde gespeichert als\n„{name}“.",
    "Watch it": "Ansehen",
    "Open the folder": "Ordner öffnen",
    "Close": "Schließen",
    "The program “ffmpeg” is missing. Please install it first.":
        "Das Programm „ffmpeg“ fehlt. Bitte zuerst installieren.",
}}

# Qt only knows the English names of languages
LANGUAGE_NAMES = {"de": dict(pair.split("=") for pair in """
af=Afrikaans am=Amharisch ar=Arabisch as=Assamesisch az=Aserbaidschanisch ba=Baschkirisch
be=Belarussisch bg=Bulgarisch bn=Bengalisch bo=Tibetisch br=Bretonisch bs=Bosnisch ca=Katalanisch
cs=Tschechisch cy=Walisisch da=Dänisch de=Deutsch el=Griechisch en=Englisch es=Spanisch et=Estnisch
eu=Baskisch fa=Persisch fi=Finnisch fo=Färöisch fr=Französisch gl=Galicisch gu=Gujarati ha=Hausa
haw=Hawaiisch he=Hebräisch hi=Hindi hr=Kroatisch ht=Haitianisch hu=Ungarisch hy=Armenisch
id=Indonesisch is=Isländisch it=Italienisch ja=Japanisch jw=Javanisch ka=Georgisch kk=Kasachisch
km=Khmer kn=Kannada ko=Koreanisch la=Latein lb=Luxemburgisch ln=Lingala lo=Laotisch lt=Litauisch
lv=Lettisch mg=Madagassisch mi=Maori mk=Mazedonisch ml=Malayalam mn=Mongolisch mr=Marathi
ms=Malaiisch mt=Maltesisch my=Birmanisch ne=Nepalesisch nl=Niederländisch nn=Nynorsk no=Norwegisch
oc=Okzitanisch pa=Punjabi pl=Polnisch ps=Paschtu pt=Portugiesisch ro=Rumänisch ru=Russisch
sa=Sanskrit sd=Sindhi si=Singhalesisch sk=Slowakisch sl=Slowenisch sn=Shona so=Somali sq=Albanisch
sr=Serbisch su=Sundanesisch sv=Schwedisch sw=Suaheli ta=Tamil te=Telugu tg=Tadschikisch
th=Thailändisch tk=Turkmenisch tl=Tagalog tr=Türkisch tt=Tatarisch uk=Ukrainisch ur=Urdu
uz=Usbekisch vi=Vietnamesisch yi=Jiddisch yo=Yoruba zh=Chinesisch
""".split())}

_current = "en"
_qt_translator = None


def tr(text: str) -> str:
    """The text in the language of the interface."""
    return TEXTS.get(_current, {}).get(text, text)


def language_name(code: str) -> str:
    """Name of a spoken language, or None if it is unknown."""
    if _current in LANGUAGE_NAMES:
        return LANGUAGE_NAMES[_current].get(code)
    language = QLocale.codeToLanguage("jv" if code == "jw" else code)
    return None if language == QLocale.Language.AnyLanguage else QLocale.languageToString(language)


def interface_language() -> str:
    return _current


def set_interface_language(code: str = None):
    """Switch tr() and Qt's own dialogs; without a code to the system's language."""
    global _current, _qt_translator
    if code not in INTERFACE_LANGUAGES:
        code = QLocale.system().uiLanguages()[0][:2]
    _current = code if code in INTERFACE_LANGUAGES else "en"
    if _qt_translator:
        QApplication.removeTranslator(_qt_translator)
    _qt_translator = QTranslator()
    if _qt_translator.load(f"qtbase_{_current}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        QApplication.installTranslator(_qt_translator)
