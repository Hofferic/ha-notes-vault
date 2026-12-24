/*
 * Notes Vault frontend.
 *
 * One note editor, `notes-vault-note`, used everywhere: in the more-info dialog of
 * every entity, as a card on device and area pages, in the automation, script and
 * scene editors, in `custom:notes-vault-card`, and in the Notes panel in the
 * sidebar, which lists every note in the vault.
 *
 * Home Assistant has no extension point for the dialog or the device and area pages,
 * so the editor is appended to the frontend's own DOM there. Every lookup is
 * defensive: if a frontend update moves things around, the notes stop showing up in
 * that spot, nothing breaks.
 *
 * Everything visible is a stock Home Assistant element (ha-card, ha-expansion-panel,
 * ha-markdown, ha-form, ha-button, ha-icon-button, ha-input-search,
 * ha-top-app-bar-fixed, ha-spinner, ha-alert), except the editor: CodeMirror with an
 * Obsidian-style live preview, in editor.js, loaded the first time a note is edited.
 * Its source and build are in frontend-src/.
 */

/** The release that served this script, from its URL (see _script_url). */
const VERSION = new URL(import.meta.url).searchParams.get("release") || "unknown";
const POLL_MS = 700;
const PANEL_PATH = "/notes-vault";

/*
 * Home Assistant puts its own element registry, and the HTMLElement that goes with it,
 * in place while it starts. What's defined before that is lost: a card would be a
 * "Configuration error" and the panel empty until a reload. So wait for it to start.
 * The time limit is for a page without Home Assistant's main element.
 */
await Promise.race([
  customElements.whenDefined("home-assistant"),
  new Promise((resolve) => setTimeout(resolve, 10000)),
]);

/* -- Language ---------------------------------------------------------------------- */

/** What the UI says in other languages, by what it says in English. */
const TEXTS = {
  de: {
    "{name} is larger than the connection to Home Assistant allows. Try it on your home network.": "{name} ist größer, als die Verbindung zu Home Assistant zulässt. Versuche es im Heimnetz.",
    "A file is still being added to this note…": "Eine Datei wird noch zu dieser Notiz hinzugefügt …",
    "Added to the logbook": "Ins Logbuch eingetragen",
    "Added: ": "Hinzugefügt: ",
    "As of {date}": "Stand {date}",
    "At the top": "Am Anfang",
    "Back": "Zurück",
    "Blank": "Leer",
    "Cancel": "Abbrechen",
    "Changes since {time}:": "Änderungen seit {time}:",
    "Combined with a change made elsewhere": "Mit einer Änderung von anderswo zusammengeführt",
    "Copied": "Kopiert",
    "Copy cell": "Zelle kopieren",
    "Copy code": "Code kopieren",
    "Could not open the editor: {error}": "Der Editor ließ sich nicht öffnen: {error}",
    "Current version": "Aktuelle Version",
    "Current version, from {time}": "Aktuelle Version vom {time}",
    "Delete for good": "Endgültig löschen",
    "Deleted": "Gelöscht",
    "Discard changes": "Änderungen verwerfen",
    "Download": "Herunterladen",
    "Drawing the diagram…": "Diagramm wird gezeichnet …",
    "Empty folder.": "Leerer Ordner.",
    "Everything is in order.": "Alles in Ordnung.",
    "File not found": "Datei nicht gefunden",
    "Home Assistant writes the generated notes here. Change where they go in the integration's options.": "Hier legt Home Assistant die erzeugten Notizen ab. Den Ort änderst du in den Optionen der Integration.",
    "Lines moved": "Zeilen verschoben",
    "Linked mentions": "Verweise auf diese Notiz",
    "Load the new version": "Neue Version laden",
    "Log entry": "Logbucheintrag",
    "Markdown. Link with [[light.kitchen]] or [[Device name]].": "Markdown. Verlinken mit [[light.kitchen]] oder [[Gerätename]].",
    "Move to top level": "Auf die oberste Ebene verschieben",
    "Moved to the top level": "Auf die oberste Ebene verschoben",
    "Moved to {folder}": "Nach {folder} verschoben",
    "Needs care": "Pflegebedarf",
    "New folder": "Neuer Ordner",
    "New folder here": "Neuer Ordner hier",
    "New note": "Neue Notiz",
    "New note here": "Neue Notiz hier",
    "No notes match.": "Keine passenden Notizen.",
    "No notes yet.": "Noch keine Notiz.",
    "No versions of this note have been logged yet.": "Von dieser Notiz ist noch keine Version aufgezeichnet.",
    "Not added: {error}": "Nicht hinzugefügt: {error}",
    "Not deleted: {error}": "Nicht gelöscht: {error}",
    "Not moved: {error}": "Nicht verschoben: {error}",
    "Not restored: the note changed in the meantime. Close the history to see it as it is now.": "Nicht wiederhergestellt: Die Notiz wurde inzwischen geändert. Schließe den Verlauf, um den aktuellen Stand zu sehen.",
    "Not restored: {error}": "Nicht wiederhergestellt: {error}",
    "Note width: {width}": "Notizbreite: {width}",
    "normal": "normal",
    "wide": "breit",
    "full": "volle Breite",
    "Notes": "Notizen",
    "Nothing has changed since the log was started.": "Seit Beginn der Aufzeichnung hat sich nichts geändert.",
    "Only empty folders can be deleted here. Move or delete what's inside first.": "Hier lassen sich nur leere Ordner löschen. Verschiebe oder lösche zuerst den Inhalt.",
    "Options for {name}": "Optionen für {name}",
    "Pick a note, or create one.": "Wähle eine Notiz oder lege eine an.",
    "Picture not found": "Bild nicht gefunden",
    "Recently changed": "Zuletzt geändert",
    "Removed: ": "Entfernt: ",
    "Rename or move": "Umbenennen oder verschieben",
    "Restored the version from {time}": "Version vom {time} wiederhergestellt",
    "Saved": "Gespeichert",
    "Saving…": "Speichert …",
    "Search notes": "Notizen durchsuchen",
    "Start writing. Type [[ to link a note, an entity, a device or an area.": "Schreib los. Mit [[ verlinkst du eine Notiz, eine Entität, ein Gerät oder einen Bereich.",
    "Task": "Aufgabe",
    "Template": "Vorlage",
    "The file could not be downloaded: {error}": "Die Datei ließ sich nicht herunterladen: {error}",
    "The tick was not saved: {error}": "Das Häkchen wurde nicht gespeichert: {error}",
    "This diagram can't be drawn.": "Dieses Diagramm lässt sich nicht zeichnen.",
    "This note changed elsewhere, so the tick was not saved. This is the latest version.": "Diese Notiz wurde anderswo geändert, darum wurde das Häkchen nicht gespeichert. Das ist der neueste Stand.",
    "Top level": "Oberste Ebene",
    "Unsaved": "Nicht gespeichert",
    "Version from {time}": "Version vom {time}",
    "What was done? The date is added.": "Was wurde gemacht? Das Datum wird ergänzt.",
    "You have an unsaved draft of this note.": "Du hast einen ungespeicherten Entwurf dieser Notiz.",
    "and {count} more": "und {count} weitere",
    "{count} lines added": "{count} Zeilen hinzugefügt",
    "{count} lines removed": "{count} Zeilen entfernt",
    "{count} unchanged lines": "{count} unveränderte Zeilen",
    "1 note": "1 Notiz",
    "{count} notes": "{count} Notizen",
    "1 folder": "1 Ordner",
    "{count} folders": "{count} Ordner",
    "Name": "Name",
    "Folder": "Ordner",
    "Add": "Hinzufügen",
    "Add log entry": "Logbucheintrag",
    "Add note": "Notiz anlegen",
    "All versions": "Alle Versionen",
    "Close history": "Verlauf schließen",
    "Delete": "Löschen",
    "Done": "Fertig",
    "Edit": "Bearbeiten",
    "History": "Verlauf",
    "Restore this version": "Diese Version wiederherstellen",
    "Save": "Speichern",
    "Show all": "Alles anzeigen",
    "Show changes": "Änderungen zeigen",
    "Show whole note": "Ganze Notiz zeigen",
    "Use these": "So übernehmen",
    "Resume": "Fortsetzen",
    "Discard": "Verwerfen",
    "Discard for good": "Endgültig verwerfen",
    "Create": "Anlegen",
    "Show entity": "Entität anzeigen",
    "Go to device": "Zum Gerät",
    "Go to area": "Zum Bereich",
    "Go to integration": "Zur Integration",
    "Rename or move folder": "Ordner umbenennen oder verschieben",
    "Rename or move note": "Notiz umbenennen oder verschieben",
    "Yours": "Deine Fassung",
    "Changed elsewhere": "Anderswo geändert",
    "Keep both": "Beides behalten",
    "Your text has changed since. Please choose again.": "Dein Text hat sich seitdem geändert. Bitte wähle noch einmal.",
    "This note changed elsewhere while you were editing it, in the same place. Nothing is overwritten until you choose.": "Diese Notiz wurde anderswo an derselben Stelle geändert, während du sie bearbeitet hast. Nichts wird überschrieben, bis du dich entscheidest.",
    "New": "Neu",
    "Renamed": "Umbenannt",
    "Not checked for a long time": "Lange nicht geprüft",
    "Links that lead nowhere": "Links ins Leere",
    "No longer in Home Assistant": "Nicht mehr in Home Assistant",
    "Nothing written yet": "Noch nichts geschrieben",
    "Home Assistant UI": "HA-Oberfläche",
    "Assistant": "KI-Assistent",
    "Action": "Aktion",
    "Obsidian or WebDAV": "Obsidian oder WebDAV",
    "This browser can't read that photo.": "Dieser Browser kann das Foto nicht lesen.",
    "The photo could not be read.": "Das Foto ließ sich nicht lesen.",
    "The picture could not be added.": "Das Bild ließ sich nicht hinzufügen.",
    "This file is no longer on the server.": "Diese Datei liegt nicht mehr auf dem Server.",
    "a file is still being added to a note. Try again when it's done.": "Eine Datei wird noch zu einer Notiz hinzugefügt. Versuche es danach noch einmal.",
    "There's nothing in it yet.": "Es ist noch leer.",
    "Unsaved note kept. Open it again to continue.": "Ungespeicherte Notiz behalten. Öffne sie wieder, um weiterzuschreiben.",
    "There are changes that aren't saved. Open the note to sort them out first.": "Es gibt ungespeicherte Änderungen. Öffne zuerst die Notiz und kläre sie.",
    "Not moved: there are changes that aren't saved. Open the note to sort them out first.": "Nicht verschoben: Es gibt ungespeicherte Änderungen. Öffne zuerst die Notiz und kläre sie.",
    "{name} is too large. The limit is 1 GB.": "{name} ist zu groß. Die Grenze ist 1 GB.",
    "{name} could not be added.": "{name} ließ sich nicht hinzufügen.",
    "{name} could not be added. The connection was lost, or the file can't be read.": "{name} ließ sich nicht hinzufügen. Die Verbindung ist abgebrochen oder die Datei ist nicht lesbar.",
    "Notes Vault is not loaded": "Notes Vault ist nicht geladen",
    "This folder holds the generated notes. Change where they go in the integration's options instead.": "In diesem Ordner liegen die erzeugten Notizen. Den Ort änderst du in den Optionen der Integration.",
    "This note changed while you were editing it. Copy your text, cancel to see the new version, then add your changes back.": "Diese Notiz wurde geändert, während du sie bearbeitet hast.",
    "A folder or note with that name already exists": "Ein Ordner oder eine Notiz mit diesem Namen existiert schon",
    "The log of changes is turned off": "Der Verlauf ist ausgeschaltet",
    "Note": "Notiz",
    "Info": "Info",
    "Tip": "Tipp",
    "Success": "Erfolg",
    "Question": "Frage",
    "Warning": "Warnung",
    "Danger": "Gefahr",
    "Failure": "Fehler",
    "Bug": "Bug",
    "To do": "Zu erledigen",
    "Example": "Beispiel",
    "Summary": "Zusammenfassung",
    "Quote": "Zitat",
    "Ctrl": "Strg",
    "This part of the note is gone.": "Diesen Teil der Notiz gibt es nicht mehr.",
    "a view of the vault, which only administrators can see.": "eine Ansicht des Vaults, die nur Administratoren sehen.",
    "View": "Ansicht",
    "Filter": "Filtern",
    "{shown} of {total}": "{shown} von {total}",
    "1 entry": "1 Eintrag",
    "{count} entries": "{count} Einträge",
    "None": "Ohne",
    "Nothing here.": "Nichts vorhanden.",
    "This view can't be shown.": "Diese Ansicht lässt sich nicht anzeigen.",
    "Loading the view…": "Ansicht wird geladen …",
    "Path": "Pfad",
    "Extension": "Endung",
    "Size": "Größe",
    "Changed": "Geändert",
    "Created": "Erstellt",
    "Tags": "Tags",
    "Links": "Links",
    "Backlinks": "Verweise",
    "Floor": "Etage",
    "Devices": "Geräte",
    "Device": "Gerät",
    "Entities": "Entitäten",
    "Entities it touches": "Genutzte Entitäten",
    "Entities without a device": "Entitäten ohne Gerät",
    "Rooms": "Räume",
    "Devices by room": "Geräte nach Raum",
    "By room": "Nach Raum",
    "By integration": "Nach Integration",
    "All devices": "Alle Geräte",
    "Automations, scripts and scenes": "Automationen, Skripte und Szenen",
    "All": "Alle",
    "No description": "Ohne Beschreibung",
    "With labels": "Mit Labels",
    "Most connected": "Am stärksten vernetzt",
    "By size": "Nach Größe",
    "Everything": "Alles",
    "Your own notes": "Eigene Notizen",
    "Removed from Home Assistant": "Aus Home Assistant entfernt",
    "Devices with no room": "Geräte ohne Raum",
    "Helpers": "Helfer",
    "Devices without entities": "Geräte ohne Entitäten",
    "manufacturer": "Hersteller",
    "model": "Modell",
    "integration": "Integration",
    "area": "Bereich",
    "device": "Gerät",
    "domain": "Domain",
    "description": "Beschreibung",
    "mode": "Modus",
    "labels": "Labels",
    "ha_type": "Art",
    "Average": "Mittel",
    "Min": "Min.",
    "Max": "Max.",
    "Sum": "Summe",
    "Range": "Spanne",
    "Median": "Median",
    "Stddev": "Standardabw.",
    "Earliest": "Frühestes",
    "Latest": "Spätestes",
    "Checked": "Ja",
    "Unchecked": "Nein",
    "Empty": "Leer",
    "Filled": "Anzahl",
    "Unique": "Verschiedene",
    "Undo": "Rückgängig",
    "Redo": "Wiederholen",
    "Heading": "Überschrift",
    "Bold": "Fett",
    "Italic": "Kursiv",
    "Strikethrough": "Durchgestrichen",
    "Inline code": "Code im Text",
    "Bullet list": "Aufzählung",
    "Numbered list": "Nummerierte Liste",
    "Task list": "Aufgabenliste",
    "Callout": "Hinweiskasten",
    "Code block": "Codeblock",
    "Link": "Link",
    "Link a note": "Notiz verlinken",
    "Picture": "Bild",
    "Attach file": "Datei anhängen",
    "Table": "Tabelle",
    "Diagram": "Diagramm",
    "Divider": "Trennlinie",
    "Small": "Klein",
    "Medium": "Mittel",
    "Full size": "Volle Größe",
    "Move picture up": "Bild nach oben",
    "Move picture down": "Bild nach unten",
    "Delete picture": "Bild löschen",
    "Formatted": "Formatiert",
    "Markdown": "Markdown",
    "Formatting": "Formatierung",
    "Editor mode": "Editormodus",
    "Formatted view": "Formatierte Ansicht",
    "Markdown source": "Markdown-Quelltext",
    "Add row": "Zeile hinzufügen",
    "Add column": "Spalte hinzufügen",
    "Delete row": "Zeile löschen",
    "Delete column": "Spalte löschen",
    "Delete table": "Tabelle löschen",
    "Kind of callout": "Art des Hinweiskastens",
    "Change the kind of callout": "Art des Hinweiskastens ändern",
    "Click to edit the diagram": "Klicken, um das Diagramm zu bearbeiten",
    "Task done": "Aufgabe erledigt",
    "Folders can't be added. Add the files in it, or a zip of it.": "Ordner lassen sich nicht hinzufügen. Füge die Dateien darin oder ein ZIP hinzu.",
    "The file could not be added.": "Die Datei ließ sich nicht hinzufügen.",
    "Not added: the place for it in the note was deleted.": "Nicht hinzugefügt: Die Stelle in der Notiz wurde gelöscht.",
    "{count} files": "{count} Dateien",
    "picture": "Bild",
    "Adding {what}…": "{what} wird hinzugefügt …",
  },
};

/** Say something in the user's language, with `{name}` filled in. English if there's no other. */
const t = (text, values = {}) => {
  const hass = document.querySelector("home-assistant")?.hass;
  const language = hass?.locale?.language || document.documentElement.lang || "en";
  const said = TEXTS[language.split("-")[0]]?.[text] ?? text;
  return said.replace(/\{(\w+)\}/g, (match, name) => values[name] ?? match);
};

/** What went wrong, for the user. The server's own messages are known here too. */
const said = (err) => t(err?.message || String(err));

const getHass = () => document.querySelector("home-assistant")?.hass;

let infoPromise;
const getInfo = (hass) => {
  if (!infoPromise) {
    infoPromise = hass
      .callWS({ type: "notes_vault/info" })
      .catch(() => ({ loaded: false }))
      .then((info) => {
        // Ask again next time until the integration is up, so a page opened while
        // Home Assistant is still starting picks the notes up later.
        if (!info.loaded) infoPromise = undefined;
        return info;
      });
  }
  return infoPromise;
};

let editorModule;
/** The live-preview editor. Loaded on first use, with the same cache-busting query. */
const loadEditor = () => {
  editorModule ??= import(new URL(`./editor.js${new URL(import.meta.url).search}`, import.meta.url).href);
  return editorModule;
};

let mermaidModule;
/** Mermaid, which is large: only once there's a diagram to draw. */
const loadMermaid = () => {
  mermaidModule ??= import(new URL(`./mermaid.js${new URL(import.meta.url).search}`, import.meta.url).href).then(
    (mod) => mod.default,
    (err) => {
      mermaidModule = undefined;
      throw err;
    },
  );
  return mermaidModule;
};

/** Notes asked for before there is a place to show them, by target. */
const early = new Map();
const EARLY_MS = 5000;

/** Ask for a note as soon as it's known which one, while Home Assistant draws the rest. */
const askEarly = (hass, target) => {
  const key = JSON.stringify(target);
  if (!hass || early.has(key)) return;
  const result = getInfo(hass).then((info) => (info.loaded ? hass.callWS({ type: "notes_vault/get", ...target }) : null));
  // Whoever takes it asks again if this fails, and reports it then.
  early.set(key, result.catch(() => null));
  setTimeout(() => early.delete(key), EARLY_MS);
};

/** What `askEarly` got, once: after that the note may have changed. */
const takeEarly = (key) => {
  const result = early.get(key);
  early.delete(key);
  return result;
};

let notesCache;
/** Every note in the vault, for link completion and for links typed since the last save. */
const listNotes = (hass) => {
  if (!notesCache || Date.now() - notesCache.at > 30000) {
    notesCache = {
      at: Date.now(),
      notes: hass
        .callWS({ type: "notes_vault/tree" })
        .then((result) => result.notes)
        .catch(() => []),
    };
  }
  return notesCache.notes;
};

/** How long the panel waits after the last keystroke before saving. */
const AUTOSAVE_MS = 1000;
const CONFLICT =
  "This note changed elsewhere while you were editing it, in the same place. Nothing is overwritten until you choose.";

const trimLines = (text) => text.replace(/\r\n/g, "\n").replace(/^\n+|\n+$/g, "");

const escapeHtml = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const fileName = (path) => (path || "").split("/").pop().replace(/\.md$/, "");

/** Navigate inside the app, the way Home Assistant's own links do. */
const navigate = (href) => {
  history.pushState(null, "", href);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
};

const panelHref = (path) => `${PANEL_PATH}?path=${encodeURIComponent(path)}`;

/** Where a link to an entity, device, area or integration goes in Home Assistant. */
const haHref = (ha) => {
  if (!ha) return null;
  if (ha.type === "entity") return `#notes-vault-entity=${ha.id}`;
  if (ha.type === "device") return `/config/devices/device/${encodeURIComponent(ha.id)}`;
  if (ha.type === "area") return `/config/areas/area/${encodeURIComponent(ha.id)}`;
  if (ha.type === "integration") return `/config/integrations/integration/${encodeURIComponent(ha.id)}`;
  return null;
};

/* -- Pictures ---------------------------------------------------------------------- */

const IMAGE_URL = "/api/notes_vault/images";
/** The names pictures are stored under. Any other embed is one of Obsidian's own. */
const PICTURE = /^[a-z0-9-]+-[0-9a-f]{10}\.(?:png|jpg|gif|webp|avif)$/;
/** Addresses are signed for a day, and asked for again well before that is up. */
const SIGNED_S = 86400;
const SIGNED_KEEP_MS = 12 * 3600 * 1000;

/** Signed addresses by picture: a browser sends no login along for an image. */
const pictureUrls = new Map();

const knownPicture = (name) => {
  const known = pictureUrls.get(name);
  return known?.url && Date.now() - known.at < SIGNED_KEEP_MS ? known.url : null;
};

const pictureUrl = (hass, name) => {
  const known = pictureUrls.get(name);
  if (known && Date.now() - known.at < SIGNED_KEEP_MS) return known.promise;
  const entry = { at: Date.now(), url: null };
  entry.promise = hass
    .callWS({ type: "auth/sign_path", path: `${IMAGE_URL}/${name}`, expires: SIGNED_S })
    .then(({ path }) => (entry.url = hass.hassUrl ? hass.hassUrl(path) : path))
    .catch((err) => {
      pictureUrls.delete(name);
      throw err;
    });
  pictureUrls.set(name, entry);
  return entry.promise;
};

/** What a camera makes. These say where they were taken: at home, to the metre. */
const PHOTO = /^image\/(?:jpeg|hei[cf])$/;
const MAX_PHOTO_SIDE = 2560;

/**
 * Redraw a photo, which leaves only the picture: no position, camera or time. It also
 * makes a few hundred KB of several MB, and a JPEG of an iPhone's HEIC where the browser
 * can read that. A screenshot stays as it is.
 */
const cleanPhoto = async (file) => {
  if (!PHOTO.test(file.type)) return file;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch (err) {
    throw new Error("This browser can't read that photo.");
  }
  const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close?.();
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("The photo could not be read."))), "image/jpeg", 0.88),
  );
};

const uploadPicture = async (hass, file, { signal } = {}) => {
  const photo = await cleanPhoto(file);
  signal?.throwIfAborted();
  const response = await hass.fetchWithAuth(`${IMAGE_URL}?name=${encodeURIComponent(file.name || "")}`, {
    method: "POST",
    body: photo,
    signal,
  });
  const result = await response.json().catch(() => ({}));
  signal?.throwIfAborted();
  if (!response.ok) throw new Error(result.message || "The picture could not be added.");
  return result.name;
};

/* -- Files ------------------------------------------------------------------------- */

const FILE_URL = "/api/notes_vault/files";
/** The names files are stored under: a longer hash, so a picture can be one too. */
const ATTACHED = /^[a-z0-9-]+-[0-9a-f]{16}(?:\.[a-z0-9]{1,10})?$/;
/** The server has the same limit. */
const LARGEST_FILE = 1024 ** 3;
const FILE_LINK = "#notes-vault-file=";
const FILE_KEEP_MS = 5 * 60 * 1000;

/** Files being uploaded, by this page. */
let uploads = 0;

const fileSizes = new Map();
/** The size of a file, or null once it's gone. */
const fileSize = (hass, name) => {
  const known = fileSizes.get(name);
  if (known && Date.now() - known.at < FILE_KEEP_MS) return known.promise;
  const entry = { at: Date.now() };
  entry.promise = hass
    .callWS({ type: "notes_vault/file", name })
    .then(({ size }) => size)
    .catch((err) => {
      fileSizes.delete(name);
      throw err;
    });
  fileSizes.set(name, entry);
  return entry.promise;
};

const formatSize = (bytes) => {
  const units = ["bytes", "KB", "MB", "GB"];
  let at = 0;
  let size = bytes;
  while (size >= 1024 && at < units.length - 1) {
    size /= 1024;
    at += 1;
  }
  return `${at && size < 10 ? size.toFixed(1) : Math.round(size)} ${units[at]}`;
};

const fileHref = (name, label) => `${FILE_LINK}${name}/${encodeURIComponent(label)}`;

/** Make a link the box a file is shown as. The size is no text, so it isn't copied. */
const drawFile = (hass, link) => {
  link.classList.add("nv-file");
  link.title = t("Download");
  link.draggable = false;
  fileSize(hass, link.getAttribute("href").slice(FILE_LINK.length).split("/")[0]).then(
    (size) => {
      link.dataset.size = size === null ? t("File not found") : formatSize(size);
      link.classList.toggle("nv-gone", size === null);
    },
    () => {},
  );
};

const downloadFile = async (hass, name, label) => {
  try {
    if ((await fileSize(hass, name)) === null) {
      toast("This file is no longer on the server.");
      return;
    }
    // The browser downloads it by itself, without the login a request from here has.
    const { path } = await hass.callWS({
      type: "auth/sign_path",
      path: `${FILE_URL}/${name}?name=${encodeURIComponent(label)}`,
      expires: 3600,
    });
    const link = document.createElement("a");
    link.href = hass.hassUrl ? hass.hassUrl(path) : path;
    link.download = label;
    link.hidden = true;
    document.body.append(link);
    link.click();
    link.remove();
  } catch (err) {
    toast(t("The file could not be downloaded: {error}", { error: said(err) }));
  }
};

/** Not with fetch, which can't tell how much of a file has been sent. */
const uploadFile = async (hass, file, { signal, onProgress }) => {
  if (file.size > LARGEST_FILE) throw new Error(t("{name} is too large. The limit is 1 GB.", { name: file.name }));
  uploads += 1;
  try {
    const { auth } = hass;
    if (auth.expired) await auth.refreshAccessToken();
    signal.throwIfAborted();
    const result = await new Promise((resolve, reject) => {
      const request = new XMLHttpRequest();
      request.open("POST", `${auth.data?.hassUrl || ""}${FILE_URL}?name=${encodeURIComponent(file.name || "")}`);
      request.setRequestHeader("Authorization", `Bearer ${auth.accessToken}`);
      request.responseType = "json";
      request.upload.addEventListener("progress", (ev) => onProgress(ev.loaded));
      request.addEventListener("load", () => {
        if (request.status === 200 && request.response?.name) resolve(request.response);
        // A proxy in front of Home Assistant often has a lower limit of its own.
        else if (request.status === 413 && !request.response?.message) reject(new Error(t("{name} is larger than the connection to Home Assistant allows. Try it on your home network.", { name: file.name })));
        else reject(new Error(request.response?.message || t("{name} could not be added.", { name: file.name })));
      });
      request.addEventListener("error", () => reject(new Error(t("{name} could not be added. The connection was lost, or the file can't be read.", { name: file.name }))));
      request.addEventListener("abort", () => reject(new DOMException("Stopped", "AbortError")));
      signal.addEventListener("abort", () => request.abort());
      request.send(file);
    });
    fileSizes.set(result.name, { at: Date.now(), promise: Promise.resolve(result.size) });
    return result.name;
  } finally {
    uploads -= 1;
  }
};

/** A file on its way would end up in a note that has moved. */
const checkUploads = () => {
  if (uploads) throw new Error("a file is still being added to a note. Try again when it's done.");
};

/* -- Markdown source scanning ------------------------------------------------------ */

/**
 * Find the block code and the task markers in Markdown source. Not a full parser:
 * whoever relies on `tasks` must check it against what was actually rendered.
 * Returns `code` as [from, to) ranges and `tasks` as the position of the character
 * between each task's brackets. `diagrams` is where each Mermaid block says it's one,
 * with what's before the fence on that line.
 */
const scanMarkdown = (text) => {
  const code = [];
  const tasks = [];
  const diagrams = [];
  let fence = null;
  let lists = [];
  let depth = 0;
  let comment = false;
  // Whether the line before is paragraph text, which indented code can't interrupt.
  let para = false;
  let offset = 0;
  for (const line of text.split("\n")) {
    const start = offset;
    const end = start + line.length;
    offset = end + 1;
    let rest = line;
    let quotes = 0;
    for (let m; (m = /^ {0,3}> ?/.exec(rest)) && (!fence || quotes < fence.quotes); quotes++) rest = rest.slice(m[0].length);
    if (fence) {
      // A fence inside a quote or a list item ends where that does, closed or not.
      const outdented = rest.trim() && /^[ \t]*/.exec(rest)[0].replace(/\t/g, "    ").length < fence.indent;
      if (quotes >= fence.quotes && !outdented) {
        code.push([start, end]);
        const close = /^[ \t]*(`{3,}|~{3,})[ \t\r]*$/.exec(rest);
        if (close && close[1][0] === fence.mark[0] && close[1].length >= fence.mark.length) fence = null;
        continue;
      }
      fence = null;
    }
    if (comment) {
      comment = !rest.includes("-->");
      continue;
    }
    if (quotes !== depth) {
      if (quotes > depth) para = false;
      depth = quotes;
      lists = [];
    }
    if (!rest.trim()) {
      para = false;
      continue;
    }
    const space = /^[ \t]*/.exec(rest)[0];
    let indent = space.replace(/\t/g, "    ").length;
    rest = rest.slice(space.length);
    while (lists.length && indent < lists[lists.length - 1]) lists.pop();
    if (indent - (lists[lists.length - 1] || 0) >= 4) {
      if (!para) code.push([start, end]);
      continue;
    }
    let item = false;
    for (let m; (m = /^([-+*]|\d{1,9}[.)])([ \t]+|\r?$)/.exec(rest)); ) {
      item = true;
      indent += m[1].length + (m[2].length > 4 ? 1 : m[2].length || 1);
      lists.push(indent);
      rest = rest.slice(m[0].length);
    }
    if (item && /^\[[ xX]\][ \t]+\S/.test(rest)) tasks.push(end - rest.length + 1);
    const open = /^(`{3,}(?=[^`]*$)|~{3,})/.exec(rest);
    if (open) {
      fence = { mark: open[1], quotes, indent: lists[lists.length - 1] || 0 };
      code.push([start, end]);
      if (/^\s*mermaid(?!\S)/i.test(rest.slice(open[0].length))) {
        diagrams.push({ from: end - rest.length + open[0].length, to: end, prefix: line.slice(0, line.length - rest.length) });
      }
    } else if (rest.startsWith("<!--")) {
      comment = !rest.includes("-->");
    }
    para = !!rest.trim() && !open && !/^(<!--|#{1,6}([ \t\r]|$)|([-*_=])([ \t]*\3)*[ \t\r]*$)/.test(rest);
  }
  return { code, tasks, diagrams };
};

/** Every stretch of code, blocks and `spans`, where nothing is to be rewritten. */
const codeRanges = (text) => {
  const ranges = scanMarkdown(text).code;
  // A span ends at a run of backticks as long as the one that opened it, within
  // the same paragraph. Blocks are blanked first so their backticks don't count.
  let plain = text;
  for (const [from, to] of ranges) plain = plain.slice(0, from) + " ".repeat(to - from) + plain.slice(to);
  for (const m of plain.matchAll(/(?<![\\`])(`+)(?!`)(?:(?!\n[ \t\r]*\n)[\s\S])*?(?<!`)\1(?!`)/g)) {
    ranges.push([m.index, m.index + m[0].length]);
  }
  return ranges;
};

/** `[[target#heading|label]]`, also with the `\|` a table needs. */
const WIKILINK = /(!?)\[\[((?:\\(?!\|)|[^\]|#^\\\n])+)(?:[#^](?:\\(?!\|)|[^\]|\\\n])*)?(?:\\?\|([^\]\n]*))?\]\]/g;

/** A name as literal Markdown text, whatever characters are in it. */
const escapeMd = (s) => String(s).trim().replace(/[\\`*_[\]<>|~&#!]/g, "\\$&");

/* -- Home Assistant's own elements ------------------------------------------------- */

/** Wait for something, but not forever. */
const within = async (ms, check) => {
  for (const end = Date.now() + ms; !check(); ) {
    if (Date.now() > end) throw new Error("timed out");
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
};

/**
 * What makes Home Assistant load one of its elements. From 2027.1 it loads each only
 * once one of its own pages needs it, so a note opened first would stay blank.
 */
const LOADERS = {
  "ha-markdown": async () => (await window.loadCardHelpers()).createCardElement({ type: "markdown", content: "" }),
  "ha-form": async () => {
    (await window.loadCardHelpers()).createCardElement({ type: "entities", entities: [] });
    await within(20000, () => customElements.get("hui-entities-card"));
    await customElements.get("hui-entities-card").getConfigElement();
  },
  "ha-expansion-panel": async () => {
    await loadElement("ha-form");
    const form = document.createElement("ha-form");
    Object.assign(form, { data: {}, schema: [{ type: "expandable", name: "", title: "", flatten: true, schema: [] }] });
    form.hass = document.querySelector("home-assistant")?.hass;
    form.style.display = "none";
    document.body.append(form);
    try {
      await within(20000, () => customElements.get("ha-expansion-panel"));
    } finally {
      form.remove();
    }
  },
  // The to-do page is the smallest one with that header.
  "ha-top-app-bar-fixed": async () => {
    const pages = document.createElement("partial-panel-resolver");
    await pages._getRoutes({ todo: { component_name: "todo", url_path: "todo" } }).routes.todo.load();
  },
};

const loadingElements = new Map();

/** Have Home Assistant load one of its elements, unless it has. */
const loadElement = (tag) => {
  if (customElements.get(tag)) return Promise.resolve();
  if (!loadingElements.has(tag)) {
    const job = within(20000, () => customElements.get(tag) || window.loadCardHelpers)
      .then(() => customElements.get(tag) || LOADERS[tag]())
      .catch((err) => console.warn(`Notes Vault could not load ${tag}`, err));
    loadingElements.set(tag, job);
  }
  return loadingElements.get(tag);
};

/** A link destination can't hold bare parentheses. */
const mdHref = (href) => href.replace(/\(/g, "%28").replace(/\)/g, "%29");

/**
 * Obsidian wikilinks mean nothing to Home Assistant's Markdown renderer. The server
 * resolves each target to the note behind it, and for generated notes to the entity,
 * device or area. In the panel every link opens its note; elsewhere links go to the
 * entity's dialog or the device or area page, and other notes open in the panel.
 */
/** An embed on a line of its own. In the middle of a line there's no room for a note. */
const EMBED_LINE = /^([ \t]*)!\[\[([^\]\n]+)\]\][ \t]*$/gm;
const BASE_FILE = /^([^#|]*\.base)(?:#([^|]+))?(?:\\?\||$)/;
/** Where a base goes, in a form that comes through Home Assistant's renderer. */
const BASE_LINK = "#notes-vault-base=";

/** Put the notes a note shows in it, as quotes under their name. `embeds` is the server's. */
const expandEmbeds = (text, embeds, depth = 0) => {
  if (!embeds || depth > 3 || !text.includes("![[")) return text;
  const code = codeRanges(text);
  return text.replace(EMBED_LINE, (match, indent, target, at) => {
    const embed = embeds[target];
    if (!embed || code.some(([from, to]) => at >= from && at < to)) return match;
    const [link, label] = target.split(/\\?\|/);
    const [name, ...parts] = link.split("#");
    const part = parts.join(" › ").replace(/^\^.*/, "");
    const title = label || [fileName(name) || fileName(embed.path), part].filter(Boolean).join(" › ");
    const head = `**[[${embed.path.replace(/\.md$/, "")}|${title.replace(/[[\]|]/g, " ")}]]**`;
    // A box to tick would have to change the other note.
    const body =
      embed.text === null
        ? `*${t("This part of the note is gone.")}*`
        : expandEmbeds(embed.text, embeds, depth + 1).replace(/^([\s>]*(?:[-*+]|\d+[.)])[ \t]+)\[([ xX])\](?=[ \t])/gm, (m, before, tick) => `${before}${tick === " " ? "☐" : "☑"}`);
    return ["", head, "", ...body.split("\n"), ""].map((line, i, all) => (i && i < all.length - 1 ? `${indent}> ${line}` : line)).join("\n");
  });
};

const renderWikilinks = (text, links, { inPanel, canBrowse, notePaths, missing, pictures, drawBases }) => {
  const code = codeRanges(text);
  return text.replace(WIKILINK, (match, bang, rawTarget, label, at) => {
    if (text[at - 1] === "\\" || code.some(([from, to]) => at >= from && at < to)) return match;
    const target = rawTarget.trim();
    if (!target) return match;
    if (bang && PICTURE.test(target)) {
      const url = knownPicture(target);
      if (!url) {
        pictures?.add(target);
        return "*Loading picture…*";
      }
      const width = /(?:^|\|)(\d{1,4})(?:x\d+)?$/.exec(label || "")?.[1];
      // With only the tag on a line, Markdown takes the lines below for HTML too.
      return `<img src="${escapeHtml(url)}" alt="Picture"${width ? ` width="${width}"` : ""}><!-- -->`;
    }
    if (bang && ATTACHED.test(target)) {
      const name = (label || "").trim() || target;
      return `[${escapeMd(name)}](${mdHref(fileHref(target, name))})`;
    }
    if (bang) {
      // An Obsidian Base only renders in Obsidian: say what's there instead.
      const base = /^(.*?)\.base(?:#(.+))?$/.exec(match.slice(3, -2).split(/\\?\|/)[0].trim());
      if (base && canBrowse && drawBases) return `[](${BASE_LINK}${encodeURIComponent(match.slice(3, -2)).replace(/[()]/g, escape)})`;
      if (base) {
        const name = base[2] || fileName(base[1]);
        return `> *${escapeMd(name)}*: ${t("a view of the vault, which only administrators can see.")}`;
      }
      return `*${escapeMd(label || fileName(target))}*`;
    }
    const shown = escapeMd(label || fileName(target));
    let link = links?.[target];
    // Links the server didn't resolve (in a template, say) may still name a note.
    if (!link && notePaths?.has(target)) link = { path: notePaths.get(target) };
    let href = null;
    if (link && inPanel) href = `#notes-vault-path=${encodeURIComponent(link.path)}`;
    else if (link) href = haHref(link) || (canBrowse ? panelHref(link.path) : null);
    else if (canBrowse && notePaths) {
      // Following a link to a note that doesn't exist yet creates it. Only once the
      // note list is in, so an existing note is never mistaken for a missing one.
      const path = `${target}.md`;
      href = inPanel ? `#notes-vault-path=${encodeURIComponent(path)}` : panelHref(path);
      missing?.add(mdHref(href));
    }
    return href ? `[${shown}](${mdHref(href)})` : `**${shown}**`;
  });
};

/* -- Callouts ---------------------------------------------------------------------- */

/** What marks a callout for `decorateMarkdown`, as Home Assistant keeps no classes. */
const CALLOUT_LINK = "#notes-vault-callout=";

/** [type, name, colour, icon, its other names], as Obsidian has them. */
const CALLOUTS = [
  ["note", "Note", "var(--info-color, #039be5)", "M14.06,9L15,9.94L5.92,19H5V18.08L14.06,9M17.66,3C17.41,3 17.15,3.1 16.96,3.29L15.13,5.12L18.88,8.87L20.71,7.04C21.1,6.65 21.1,6 20.71,5.63L18.37,3.29C18.17,3.09 17.92,3 17.66,3M14.06,6.19L3,17.25V21H6.75L17.81,9.94L14.06,6.19Z", []],
  ["info", "Info", "var(--info-color, #039be5)", "M11,9H13V7H11M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M11,17H13V11H11V17Z", []],
  ["tip", "Tip", "#00a5a5", "M12,2A7,7 0 0,1 19,9C19,11.38 17.81,13.47 16,14.74V17A1,1 0 0,1 15,18H9A1,1 0 0,1 8,17V14.74C6.19,13.47 5,11.38 5,9A7,7 0 0,1 12,2M9,21V20H15V21A1,1 0 0,1 14,22H10A1,1 0 0,1 9,21M12,4A5,5 0 0,0 7,9C7,11.05 8.23,12.81 10,13.58V16H14V13.58C15.77,12.81 17,11.05 17,9A5,5 0 0,0 12,4Z", ["hint", "important"]],
  ["success", "Success", "var(--success-color, #43a047)", "M21,7L9,19L3.5,13.5L4.91,12.09L9,16.17L19.59,5.59L21,7Z", ["check", "done"]],
  ["question", "Question", "#d9a400", "M11,18H13V16H11V18M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,6A4,4 0 0,0 8,10H10A2,2 0 0,1 12,8A2,2 0 0,1 14,10C14,12 11,11.75 11,15H13C13,12.75 16,12.5 16,10A4,4 0 0,0 12,6Z", ["help", "faq"]],
  ["warning", "Warning", "var(--warning-color, #ffa600)", "M12,2L1,21H23M12,6L19.53,19H4.47M11,10V14H13V10M11,16V18H13V16", ["caution", "attention"]],
  ["danger", "Danger", "var(--error-color, #db4437)", "M7,2H17L13.5,9H17L10,22V14H7V2M9,4V12H12V14.66L14,11H10.24L13.76,4H9Z", ["error"]],
  ["failure", "Failure", "var(--error-color, #db4437)", "M19,6.41L17.59,5L12,10.59L6.41,5L5,6.41L10.59,12L5,17.59L6.41,19L12,13.41L17.59,19L19,17.59L13.41,12L19,6.41Z", ["fail", "missing"]],
  ["bug", "Bug", "var(--error-color, #db4437)", "M20,8H17.19C16.74,7.2 16.12,6.5 15.37,6L17,4.41L15.59,3L13.42,5.17C12.96,5.06 12.5,5 12,5C11.5,5 11.05,5.06 10.59,5.17L8.41,3L7,4.41L8.62,6C7.87,6.5 7.26,7.21 6.81,8H4V10H6.09C6.03,10.33 6,10.66 6,11V12H4V14H6V15C6,15.34 6.03,15.67 6.09,16H4V18H6.81C8.47,20.87 12.14,21.84 15,20.18C15.91,19.66 16.67,18.9 17.19,18H20V16H17.91C17.97,15.67 18,15.34 18,15V14H20V12H18V11C18,10.66 17.97,10.33 17.91,10H20V8M16,15A4,4 0 0,1 12,19A4,4 0 0,1 8,15V11A4,4 0 0,1 12,7A4,4 0 0,1 16,11V15M14,10V12H10V10H14M10,14H14V16H10V14Z", []],
  ["todo", "To do", "var(--info-color, #039be5)", "M12 2C6.5 2 2 6.5 2 12S6.5 22 12 22 22 17.5 22 12 17.5 2 12 2M12 20C7.59 20 4 16.41 4 12S7.59 4 12 4 20 7.59 20 12 16.41 20 12 20M16.59 7.58L10 14.17L7.41 11.59L6 13L10 17L18 9L16.59 7.58Z", []],
  ["example", "Example", "#8e6bd8", "M7,5H21V7H7V5M7,13V11H21V13H7M4,4.5A1.5,1.5 0 0,1 5.5,6A1.5,1.5 0 0,1 4,7.5A1.5,1.5 0 0,1 2.5,6A1.5,1.5 0 0,1 4,4.5M4,10.5A1.5,1.5 0 0,1 5.5,12A1.5,1.5 0 0,1 4,13.5A1.5,1.5 0 0,1 2.5,12A1.5,1.5 0 0,1 4,10.5M7,19V17H21V19H7M4,16.5A1.5,1.5 0 0,1 5.5,18A1.5,1.5 0 0,1 4,19.5A1.5,1.5 0 0,1 2.5,18A1.5,1.5 0 0,1 4,16.5Z", []],
  ["abstract", "Summary", "#00a5a5", "M19,3H14.82C14.25,1.44 12.53,0.64 11,1.2C10.14,1.5 9.5,2.16 9.18,3H5A2,2 0 0,0 3,5V19A2,2 0 0,0 5,21H19A2,2 0 0,0 21,19V5A2,2 0 0,0 19,3M12,3A1,1 0 0,1 13,4A1,1 0 0,1 12,5A1,1 0 0,1 11,4A1,1 0 0,1 12,3M7,7H17V5H19V19H5V5H7V7M17,11H7V9H17V11M15,15H7V13H15V15Z", ["summary", "tldr"]],
  ["quote", "Quote", "var(--secondary-text-color, #727272)", "M14,17H17L19,13V7H13V13H16M6,17H9L11,13V7H5V13H8L6,17Z", ["cite"]],
];

const CALLOUT_LOOKS = {
  get types() {
    return CALLOUTS.map(([type, name]) => [type, t(name)]);
  },
  /** An unknown type looks like a note, under its own name. */
  of(written) {
    const wanted = written.split("|")[0].trim().toLowerCase();
    const found = CALLOUTS.find(([type, , , , others]) => type === wanted || others.includes(wanted));
    const [type, name, colour, icon] = found || CALLOUTS[0];
    return { type, colour, icon, name: wanted === type ? t(name) : wanted.charAt(0).toUpperCase() + wanted.slice(1) };
  },
};

/** What a diagram's code starts with, for `decorateMarkdown`. A comment to Mermaid. */
const DIAGRAM_MARK = "%% notes-vault-diagram";

/** The start of a line in quotes and list items, as the next line in them has it. */
const continued = (prefix) => prefix.replace(/[^\s>]/g, " ");

/**
 * Mark callouts and diagrams, in ways that come through Home Assistant's renderer.
 * It has its own versions of both, but knows fewer kinds of callout, drops their
 * titles, and draws no diagrams before 2027.1.
 */
const markBlocks = (text) => {
  const { code, diagrams } = scanMarkdown(text);
  const marks = diagrams.map(({ from, to, prefix }) => ({ from, to, insert: `\n${continued(prefix)}${DIAGRAM_MARK}` }));
  for (const m of text.matchAll(/^((?:[ \t]*(?:(?:[-+*]|\d{1,9}[.)])[ \t]+)*>)+[ \t]*)\[!([^\]\n]+)\]([+-]?)[ \t]*(.*)$/gm)) {
    if (code.some(([from, to]) => m.index >= from && m.index < to)) continue;
    const [whole, prefix, type, fold, title] = m;
    // Only at the start of its quote. Further down it's text.
    const above = /([^\n]*)\n$/.exec(text.slice(0, m.index))?.[1] ?? "";
    const quotes = (line) => /^[\s>]*/.exec(line)[0].split(">").length - 1;
    if (above.replace(/^[\s>]*/, "") && quotes(above) >= prefix.split(">").length - 1) continue;
    const link = `[](${mdHref(`${CALLOUT_LINK}${encodeURIComponent(type)}/${fold}`)})`;
    // The title is a paragraph of its own, whatever comes next. Text right below
    // without a > still belongs to the quote, and now has to say so.
    const end = m.index + whole.length;
    const lazy = /^\n[ \t]*(?![-+*>#`~|]|\d+[.)])\S/.test(text.slice(end, end + 200));
    const next = `\n${continued(prefix)}`;
    marks.push({ from: m.index, to: end + (lazy ? 1 : 0), insert: `${prefix}${link}${title}${next}${lazy ? next : ""}` });
  }
  marks.sort((a, b) => b.from - a.from);
  for (const { from, to, insert } of marks) text = text.slice(0, from) + insert + text.slice(to);
  return text;
};

/** Turn a marked quote into the callout. One that isn't at its quote's start is text. */
const drawCallout = (link) => {
  const [type, fold] = link.getAttribute("href").slice(CALLOUT_LINK.length).split("/");
  let written = type;
  try {
    written = decodeURIComponent(type);
  } catch (err) {
    // Not one of ours, but written in the note like that.
  }
  const title = link.parentElement;
  const quote = title.parentElement;
  if (quote?.localName !== "blockquote" || quote.firstElementChild !== title || title.firstChild !== link) {
    link.replaceWith(`[!${written}]${fold || ""} `);
    return;
  }
  const look = CALLOUT_LOOKS.of(written);
  const box = document.createElement(fold ? "details" : "div");
  box.className = "nv-callout";
  box.style.setProperty("--nv-callout", look.colour);
  if (fold === "+") box.open = true;
  const head = document.createElement(fold ? "summary" : "div");
  head.className = "nv-callout-title";
  head.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="${look.icon}"></path></svg><span></span>`;
  link.remove();
  if (title.textContent.trim() || title.querySelector("img")) head.lastChild.append(...title.childNodes);
  else head.lastChild.textContent = look.name;
  title.remove();
  box.append(head);
  if (quote.childElementCount) {
    const body = document.createElement("div");
    body.className = "nv-callout-body";
    body.append(...quote.childNodes);
    box.append(body);
  }
  quote.replaceWith(box);
};

/* -- Diagrams ---------------------------------------------------------------------- */

/** Drawn diagrams, so one that's rendered again, as after a save, doesn't flicker. */
const drawings = new Map();
const MAX_DRAWINGS = 50;
/** What the parts of a drawing are named after, until it's shown. */
const DRAWING_ID = "nv-diagram-id";
let drawingCount = 0;

const renderDiagram = async (source, fontFamily) => {
  const mermaid = await loadMermaid();
  mermaid.initialize({
    startOnLoad: false,
    // No scripts, no HTML in labels, and nothing a note says can loosen that.
    securityLevel: "strict",
    suppressErrorRendering: true,
    theme: "base",
    themeVariables: { fontFamily },
  });
  return mermaid.render(DRAWING_ID, source);
};

const showDrawing = (el, { svg, width }) => {
  // Names of its own each time: two that share them lose their arrows together.
  drawingCount += 1;
  el.innerHTML = svg.replaceAll(DRAWING_ID, `nv-diagram-${drawingCount}`);
  // Shrunk to fit, but not until it can't be read: then it scrolls.
  if (width) el.firstElementChild.style.minWidth = `${Math.round(width * 0.6)}px`;
  for (const link of el.querySelectorAll("a")) {
    const href = link.getAttribute("href") || link.getAttribute("xlink:href") || "";
    let url;
    try {
      url = new URL(href, location.href);
    } catch (err) {
      continue;
    }
    if (url.origin !== location.origin) {
      link.setAttribute("target", "_blank");
      link.setAttribute("rel", "noopener noreferrer");
      continue;
    }
    // The app follows links to its own pages, but only knows HTML ones.
    link.addEventListener("click", (ev) => {
      if (ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
      ev.preventDefault();
      ev.stopPropagation();
      navigate(url.pathname + url.search + url.hash);
    });
  }
};

/**
 * Draw a Mermaid diagram into an element. A mistake in it is explained there, below
 * what was drawn before, or with `code`, the element that shows its source.
 */
const drawDiagram = async (el, source, code) => {
  el.classList.add("nv-diagram");
  el._source = source;
  const font = getComputedStyle(document.body).fontFamily || "sans-serif";
  const key = `${font}\n${source}`;
  const drawn = drawings.get(key);
  if (drawn) {
    showDrawing(el, drawn);
    return;
  }
  if (!el.childElementCount) el.textContent = t("Drawing the diagram…");
  try {
    if (!source.trim()) throw new Error("There's nothing in it yet.");
    const result = await renderDiagram(source, font);
    drawings.set(key, result);
    if (drawings.size > MAX_DRAWINGS) drawings.delete(drawings.keys().next().value);
    // Unless it has changed since.
    if (el._source === source) showDrawing(el, result);
  } catch (err) {
    if (el._source !== source) return;
    const error = document.createElement("div");
    error.className = "nv-diagram-error";
    error.textContent = `${t("This diagram can't be drawn.")}\n${said(err)}`;
    const old = el.querySelector(":scope > svg");
    el.replaceChildren(...[old, error, code].filter(Boolean));
  }
};

/* -- Unsaved text ------------------------------------------------------------------ */

/** Drafts left behind by closing or switching away, by note path. */
const drafts = new Map();
/** Saves on their way, by target, so a reload doesn't read the file before them. */
const inflight = new Map();
/** The notes on the page. */
const liveNotes = new Set();
let pendingSaves = 0;

const track = (key, promise) => {
  inflight.set(key, promise);
  promise.finally(() => inflight.get(key) === promise && inflight.delete(key));
};

const dirty = (session) => !!session && session.draft !== session.base;

/** Home Assistant's own toast. The note may be gone, so it's fired on the app. */
const toast = (message) =>
  document
    .querySelector("home-assistant")
    ?.dispatchEvent(new CustomEvent("hass-notification", { detail: { message: t(message) }, bubbles: true, composed: true }));

const keepDraft = (session) => {
  if (!dirty(session)) return;
  const { key, draft, base, mtime, hash, exists, versionKept } = session;
  drafts.set(key, { draft, base, mtime, hash, exists, versionKept });
  toast("Unsaved note kept. Open it again to continue.");
  for (const note of liveNotes) note._draftsChanged(key);
};

window.addEventListener("beforeunload", (ev) => {
  if (!pendingSaves && !drafts.size && ![...liveNotes].some((note) => dirty(note._state.session)) && !uploads) return;
  ev.preventDefault();
  ev.returnValue = "";
});

const MODE_KEY = "notes-vault-editor-mode";
const MODES = ["formatted", "markdown"];
const readMode = () => {
  try {
    const mode = localStorage.getItem(MODE_KEY);
    return MODES.includes(mode) ? mode : "formatted";
  } catch (err) {
    return "formatted";
  }
};
const saveMode = (mode) => {
  if (!MODES.includes(mode)) return;
  try {
    localStorage.setItem(MODE_KEY, mode);
  } catch (err) {
    // Private mode: the choice just isn't remembered.
  }
};

/* -- Panel width -------------------------------------------------------------------- */

const WIDTH_KEY = "notes-vault-width";
/** How wide a note gets in the panel, narrowest first, as the button goes through them. */
const WIDTHS = ["normal", "wide", "full"];
const readWidth = () => {
  try {
    const width = localStorage.getItem(WIDTH_KEY);
    return WIDTHS.includes(width) ? width : "normal";
  } catch (err) {
    return "normal";
  }
};
const saveWidth = (width) => {
  try {
    localStorage.setItem(WIDTH_KEY, width);
  } catch (err) {
    // Private mode: the choice just isn't remembered.
  }
};

/* -- Reading view extras ----------------------------------------------------------- */

const MDI_COPY = "M19,21H8V7H19M19,5H8A2,2 0 0,0 6,7V21A2,2 0 0,0 8,23H19A2,2 0 0,0 21,21V7A2,2 0 0,0 19,5M16,1H4A2,2 0 0,0 2,3V17H4V3H16V1Z";

const PAPERCLIP = "M16.5,6V17.5A4,4 0 0,1 12.5,21.5A4,4 0 0,1 8.5,17.5V5A2.5,2.5 0 0,1 11,2.5A2.5,2.5 0 0,1 13.5,5V15.5A1,1 0 0,1 12.5,16.5A1,1 0 0,1 11.5,15.5V6H10V15.5A2.5,2.5 0 0,0 12.5,18A2.5,2.5 0 0,0 15,15.5V5A4,4 0 0,0 11,1A4,4 0 0,0 7,5V17.5A5.5,5.5 0 0,0 12.5,23A5.5,5.5 0 0,0 18,17.5V6H16.5Z";
const PAPERCLIP_URL = `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='${PAPERCLIP}'/%3E%3C/svg%3E")`;

/** The box a file is shown as, while reading and in the editor alike. */
const FILE_STYLE = `
  a.nv-file {
    display: inline-flex; align-items: center; gap: 8px; box-sizing: border-box; max-width: 100%;
    margin: 2px 0; padding: 6px 12px; border: 1px solid var(--divider-color); border-radius: 8px;
    color: var(--primary-text-color); background: var(--card-background-color, #fff);
    text-decoration: none; vertical-align: middle; cursor: pointer;
    white-space: normal; overflow-wrap: anywhere;
  }
  a.nv-file:hover, a.nv-file:focus-visible { background: var(--secondary-background-color); }
  a.nv-file::before {
    content: ""; flex: none; width: 18px; height: 18px; background: var(--primary-color);
    -webkit-mask: ${PAPERCLIP_URL} center / contain no-repeat; mask: ${PAPERCLIP_URL} center / contain no-repeat;
  }
  a.nv-file[data-size]::after {
    content: attr(data-size); flex: none; color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px);
  }
  a.nv-file.nv-gone { opacity: 0.7; border-style: dashed; }
  td a.nv-file, th a.nv-file { min-width: 160px; }
  @media (pointer: coarse) {
    a.nv-file { min-height: 44px; }
  }
`;

/** Diagrams in the theme's colours, which they follow without being drawn again. */
const DIAGRAM_STYLE = `
  .nv-diagram {
    overflow-x: auto; max-width: 100%; color: var(--secondary-text-color);
    --nv-back: var(--card-background-color, #fff);
    --mermaid-background: var(--nv-back);
    --mermaid-edgeLabelBackground: var(--nv-back);
    --mermaid-primaryColor: color-mix(in srgb, var(--primary-color) 15%, var(--nv-back));
    --mermaid-mainBkg: color-mix(in srgb, var(--primary-color) 15%, var(--nv-back));
    --mermaid-primaryBorderColor: var(--primary-color);
    --mermaid-primaryTextColor: var(--primary-text-color);
    --mermaid-textColor: var(--primary-text-color);
    --mermaid-lineColor: var(--secondary-text-color);
    --mermaid-doneTaskBkgColor: color-mix(in srgb, var(--secondary-text-color) 30%, var(--nv-back));
  }
  .nv-diagram > svg { display: block; margin: 0 auto; height: auto; background: none; }
  .nv-diagram a { cursor: pointer; }
  .nv-diagram-error {
    margin: 8px 0; padding: 8px 12px; border-inline-start: 4px solid var(--warning-color, #ffa600);
    color: var(--primary-text-color); white-space: pre; overflow-x: auto;
    font-family: var(--ha-font-family-code, monospace); font-size: var(--ha-font-size-s, 12px);
  }
`;

/** Styles for what's added inside ha-markdown's shadow root. */
/* -- Bases ------------------------------------------------------------------------- */

/** Views as last drawn, by note and base: the renderer draws a note again after a save. */
const drawnBases = new Map();
const BASE_KEEP_MS = 5000;
/** Up to here the groups of a view start open. */
const OPEN_ROWS = 60;

const cellHtml = (hass, value) => {
  if (value === null || value === undefined || value === "") return "";
  if (Array.isArray(value)) return value.map((item) => cellHtml(hass, item)).filter(Boolean).join(", ");
  if (typeof value === "boolean") return value ? "✓" : "–";
  if (typeof value === "number") return escapeHtml(value.toLocaleString(hass.locale?.language));
  if (typeof value === "string") return escapeHtml(value);
  if (value.error) return `<span class="nv-bad" title="${escapeHtml(value.error)}">⚠</span>`;
  if (value.type === "link") return value.path ? `<a href="${escapeHtml(panelHref(value.path))}">${escapeHtml(value.text)}</a>` : `<span class="nv-missing">${escapeHtml(value.text)}</span>`;
  if (value.type === "url") return /^https?:\/\//.test(value.href) ? `<a href="${escapeHtml(value.href)}" target="_blank" rel="noreferrer noopener">${escapeHtml(value.text)}</a>` : escapeHtml(value.text);
  if (value.type === "date") return escapeHtml(formatTime(hass, value.date));
  if (value.type === "image") return PICTURE.test(value.name) ? `<img alt="" data-base-picture="${escapeHtml(value.name)}">` : escapeHtml(value.name);
  return escapeHtml(value.text ?? "");
};

/** The rows of a view: a table, cards or a list. Any other kind is shown as a table. */
const rowsHtml = (hass, result, group) => {
  const { type, columns } = result;
  const heads = columns.map((column) => escapeHtml(t(column.name)));
  if (type === "cards" || type === "kanban") {
    const card = ({ cells }) => {
      const [first, ...rest] = cells.map((cell) => cellHtml(hass, cell));
      return `<div class="nv-base-card" data-row><div class="nv-base-title">${first}</div>${rest.map((html, i) => (html ? `<div><span class="nv-base-label">${heads[i + 1]}</span> ${html}</div>` : "")).join("")}</div>`;
    };
    return `<div class="nv-base-cards">${group.rows.map(card).join("")}</div>`;
  }
  if (type === "list") return `<ul>${group.rows.map(({ cells }) => `<li data-row>${cells.map((cell) => cellHtml(hass, cell)).filter(Boolean).join(" · ")}</li>`).join("")}</ul>`;
  const sums = group.summaries?.length
    ? `<tfoot><tr>${columns.map((column, i) => `<td>${group.summaries.filter((sum) => sum.column === i).map((sum) => `<span class="nv-base-label">${escapeHtml(t(sum.name))}</span> ${cellHtml(hass, sum.value)}`).join(" ")}</td>`).join("")}</tr></tfoot>`
    : "";
  return `<div class="nv-base-scroll"><table><thead><tr>${heads.map((head) => `<th>${head}</th>`).join("")}</tr></thead><tbody>${group.rows
    .map(({ cells }) => `<tr data-row>${cells.map((cell) => `<td>${cellHtml(hass, cell)}</td>`).join("")}</tr>`)
    .join("")}</tbody>${sums}</table></div>`;
};

const baseHtml = (hass, result, filter) => {
  const { views, view, groups, total, shown, grouped } = result;
  const pick =
    views.length > 1
      ? `<select aria-label="${t("View")}">${views.map((name) => `<option value="${escapeHtml(name)}"${name === view ? " selected" : ""}>${escapeHtml(t(name))}</option>`).join("")}</select>`
      : `<strong>${escapeHtml(t(view))}</strong>`;
  const search = shown > 10 ? `<input type="search" placeholder="${t("Filter")}" aria-label="${t("Filter")}" value="${escapeHtml(filter)}">` : "";
  const count = shown < total ? t("{shown} of {total}", { shown, total }) : t(total === 1 ? "1 entry" : "{count} entries", { count: total });
  const body = groups.map((group) => {
    const rows = rowsHtml(hass, result, group);
    if (!grouped) return rows;
    const name = cellHtml(hass, group.value) || t("None");
    return `<details${shown <= OPEN_ROWS ? " open" : ""}><summary>${name} <span class="nv-base-label">${group.rows.length}</span></summary>${rows}</details>`;
  });
  return `<div class="nv-base-bar">${pick}${search}<span class="nv-base-label">${count}</span></div>${body.join("") || `<p class="nv-base-label">${t("Nothing here.")}</p>`}`;
};

/** Hide the rows without the words typed, and open the groups that have some. */
const filterBase = (box, text) => {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const groups = new Map();
  for (const el of box.querySelectorAll("[data-row]")) {
    const content = el.textContent.toLowerCase();
    el.hidden = !words.every((word) => content.includes(word));
    const group = el.closest("details");
    if (group) groups.set(group, groups.get(group) || !el.hidden);
  }
  for (const [group, found] of groups) {
    group.hidden = !found;
    if (words.length) group.open = true;
  }
};

const drawBase = async (box, hass, target, note) => {
  const [, path, wanted = ""] = BASE_FILE.exec(target) || [null, target];
  const key = `${note}\n${target}`;
  const drawn = drawnBases.get(key) || { view: wanted, filter: "" };
  drawnBases.set(key, drawn);
  const show = () => {
    if (drawn.box !== box) return;
    box.innerHTML = drawn.error ? `<p class="nv-bad">${escapeHtml(t("This view can't be shown."))} ${escapeHtml(drawn.error)}</p>` : baseHtml(hass, drawn.result, drawn.filter);
    if (drawn.filter) filterBase(box, drawn.filter);
    for (const img of box.querySelectorAll("img[data-base-picture]")) pictureUrl(hass, img.dataset.basePicture).then((url) => (img.src = url), () => img.remove());
  };
  drawn.box = box;
  if (drawn.result || drawn.error) show();
  const load = async () => {
    const view = drawn.view;
    try {
      const result = await hass.callWS({ type: "notes_vault/base", path: path.trim(), view, this: note || "", language: hass.locale?.language || "en" });
      if (view !== drawn.view) return;
      Object.assign(drawn, { result, error: null, at: Date.now() });
    } catch (err) {
      Object.assign(drawn, { result: null, error: said(err), at: Date.now() });
    }
    show();
  };
  box.addEventListener("change", (ev) => {
    if (ev.target.tagName !== "SELECT") return;
    Object.assign(drawn, { view: ev.target.value, filter: "" });
    load();
  });
  box.addEventListener("input", (ev) => {
    if (ev.target.type !== "search") return;
    drawn.filter = ev.target.value;
    filterBase(box, drawn.filter);
  });
  // Home Assistant's shortcuts are listening too.
  box.addEventListener("keydown", (ev) => ev.stopPropagation());
  if (!drawn.at || Date.now() - drawn.at > BASE_KEEP_MS) await load();
};

/** Put a base where the renderer left its mark. */
const placeBase = (link, hass, note) => {
  const target = decodeURIComponent(link.getAttribute("href").slice(BASE_LINK.length));
  const box = document.createElement("div");
  box.className = "nv-base";
  box.innerHTML = `<p class="nv-base-label">${t("Loading the view…")}</p>`;
  const paragraph = link.parentElement;
  if (paragraph.tagName === "P" && paragraph.childElementCount === 1 && !paragraph.textContent.trim()) paragraph.replaceWith(box);
  else link.replaceWith(box);
  drawBase(box, hass, target, note);
};

const MD_STYLE = `
  .nv-base { margin: 16px 0; font-size: var(--ha-font-size-m, 14px); }
  .nv-base [hidden] { display: none !important; }
  .nv-base-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
  .nv-base-bar select, .nv-base-bar input {
    font: inherit; color: var(--primary-text-color); background: var(--card-background-color); padding: 6px 8px; min-width: 0;
    border: 1px solid var(--divider-color); border-radius: var(--ha-border-radius-md, 8px);
  }
  .nv-base-bar input { flex: 1 1 120px; max-width: 280px; }
  .nv-base-label { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); font-weight: normal; }
  .nv-base-scroll { overflow-x: auto; }
  .nv-base table { width: 100%; border-collapse: collapse; display: table; }
  .nv-base th, .nv-base td { text-align: start; vertical-align: top; padding: 6px 8px; border: 0; border-bottom: 1px solid var(--divider-color); overflow-wrap: anywhere; min-width: 5em; }
  .nv-base th { color: var(--secondary-text-color); font-weight: var(--ha-font-weight-medium, 500); white-space: nowrap; }
  .nv-base details { margin: 4px 0; }
  .nv-base summary { cursor: pointer; padding: 6px 0; font-weight: var(--ha-font-weight-medium, 500); }
  .nv-base-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 8px; }
  .nv-base-card { border: 1px solid var(--divider-color); border-radius: var(--ha-border-radius-md, 8px); padding: 10px 12px; overflow-wrap: anywhere; }
  .nv-base-title { font-weight: var(--ha-font-weight-medium, 500); }
  .nv-base img { max-width: 100%; max-height: 160px; }
  .nv-bad { color: var(--error-color); }
  ${FILE_STYLE}
  ${DIAGRAM_STYLE}
  .nv-diagram { margin: 16px 0; }
  .nv-callout {
    margin: 16px 0; padding: 10px 14px; border-inline-start: 4px solid var(--nv-callout); border-radius: 4px;
    background: color-mix(in srgb, var(--nv-callout) 10%, transparent);
  }
  .nv-callout-title { display: flex; align-items: flex-start; gap: 8px; font-weight: bold; line-height: 24px; }
  .nv-callout-title > span { min-width: 0; }
  .nv-callout-title > svg { flex: none; width: 20px; height: 20px; margin-top: 2px; fill: var(--nv-callout); background: none; }
  summary.nv-callout-title { cursor: pointer; }
  summary.nv-callout-title::-webkit-details-marker { display: none; }
  summary.nv-callout-title::after {
    content: ""; flex: none; width: 7px; height: 7px; margin: 6px 4px 0 auto;
    border: solid var(--secondary-text-color); border-width: 0 2px 2px 0; transform: rotate(45deg);
  }
  details[open] > summary.nv-callout-title::after { margin-top: 10px; transform: rotate(225deg); }
  .nv-callout-body { margin-top: 6px; }
  .nv-callout-body > :first-child { margin-top: 0; }
  .nv-callout-body > :last-child { margin-bottom: 0; }
  .nv-code, td.nv-cell, th.nv-cell { position: relative; }
  /* Room for the button, so it never covers the text. */
  td.nv-cell, th.nv-cell { padding-inline-end: 32px; }
  .nv-code > pre { padding-inline-end: 48px; }
  /* The note breaks words anywhere, which would squeeze cells to a letter wide on a
     phone. A table breaks at words, and scrolls sideways when it doesn't fit. */
  td, th { overflow-wrap: break-word; }
  /* For the same reason a picture in one keeps its size. */
  td img[width], th img[width] { max-width: none; }
  td img:not([width]), th img:not([width]) { max-width: 320px; }
  .nv-copy {
    position: absolute; top: 2px; inset-inline-end: 2px; display: inline-flex; padding: 4px;
    border: 1px solid var(--divider-color); border-radius: 4px; cursor: pointer; opacity: 0;
    color: var(--secondary-text-color); background: var(--card-background-color, #fff);
    user-select: none; -webkit-user-select: none;
  }
  .nv-code > .nv-copy { top: 8px; inset-inline-end: 8px; }
  .nv-copy svg { width: 16px; height: 16px; fill: currentColor; background: none; color: inherit; }
  .nv-code:hover > .nv-copy, .nv-cell:hover > .nv-copy, .nv-copy:focus-visible, .nv-copy.done { opacity: 1; }
  @media (hover: none) {
    .nv-copy { opacity: 0.7; }
  }
  @media (pointer: coarse) {
    .nv-copy { padding: 8px; }
    td.nv-cell, th.nv-cell { height: 38px; padding-inline-end: 42px; }
    .nv-code > pre { padding-inline-end: 56px; }
    input[type="checkbox"] { width: 20px; height: 20px; vertical-align: middle; }
  }
  input[type="checkbox"]:not([disabled]) { cursor: pointer; }
  a.nv-missing { opacity: 0.7; }
`;

/** Copy with a fallback, since plain http has no navigator.clipboard. */
const copyText = async (text, beside) => {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (err) {
    // Refused: try the old way.
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.cssText = "position:fixed;top:0;left:0;opacity:0";
  // Next to the button: anything outside an open dialog can't take focus.
  beside.parentNode.appendChild(area);
  area.select();
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch (err) {
    copied = false;
  }
  area.remove();
  beside.focus({ preventScroll: true });
  return copied;
};

const copyButton = (label, getText, announce) => {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "nv-copy";
  button.title = label;
  button.setAttribute("aria-label", label);
  // An icon only: text here would end up in what the reader selects and copies.
  const icon = (path) => `<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="${path}"></path></svg>`;
  button.innerHTML = icon(MDI_COPY);
  button.addEventListener("click", async (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    if (!(await copyText(getText(), button))) return;
    button.classList.add("done");
    button.innerHTML = icon(MDI_CHECK);
    button.title = t("Copied");
    announce(t("Copied"));
    clearTimeout(button._reset);
    button._reset = setTimeout(() => {
      button.classList.remove("done");
      button.innerHTML = icon(MDI_COPY);
      button.title = label;
      announce("");
    }, 1500);
  });
  return button;
};

/**
 * Add copy buttons and live checkboxes to rendered Markdown. Safe to run over and
 * over: whatever is already done is left alone, so watching for re-renders can't
 * loop. A structure it doesn't recognise just stays plain.
 */
const decorateMarkdown = (root, { hass, source, path, missing, onTick, announce }) => {
  const content = root.querySelector("ha-markdown-element");
  for (const img of root.querySelectorAll(`img[src*="${IMAGE_URL}/"]:not([data-np])`)) {
    img.dataset.np = "";
    const missing = () => {
      const note = document.createElement("em");
      note.textContent = t("Picture not found");
      img.replaceWith(note);
    };
    if (img.complete && !img.naturalWidth) missing();
    else img.addEventListener("error", missing);
  }
  if (!content) return;
  if (!root.querySelector("style.nv-style")) {
    const style = document.createElement("style");
    style.className = "nv-style";
    style.textContent = MD_STYLE;
    root.appendChild(style);
  }
  for (const link of content.querySelectorAll(`a[href^="${CALLOUT_LINK}"]`)) drawCallout(link);
  for (const link of content.querySelectorAll(`a[href^="${BASE_LINK}"]`)) placeBase(link, hass, path);
  for (const pre of content.querySelectorAll("pre")) {
    if (pre.parentElement.classList.contains("nv-code") || pre.closest(".nv-diagram")) continue;
    if (pre.textContent.startsWith(DIAGRAM_MARK)) {
      const diagram = document.createElement("div");
      const shown = pre.querySelector("code") || pre;
      shown.textContent = shown.textContent.slice(DIAGRAM_MARK.length + 1).replace(/\n$/, "");
      pre.replaceWith(diagram);
      drawDiagram(diagram, shown.textContent, pre);
      continue;
    }
    const wrap = document.createElement("div");
    wrap.className = "nv-code";
    pre.replaceWith(wrap);
    const code = () => (pre.querySelector("code") || pre).textContent.replace(/\n$/, "");
    wrap.append(pre, copyButton(t("Copy code"), code, announce));
  }
  for (const cell of content.querySelectorAll("td, th")) {
    if (cell.querySelector(":scope > .nv-copy") || !cell.textContent.trim() || cell.closest('table[role="presentation"], .nv-base')) continue;
    cell.classList.add("nv-cell");
    cell.appendChild(copyButton(t("Copy cell"), () => cell.textContent.trim(), announce));
  }
  for (const link of content.querySelectorAll("a[href]")) {
    const href = link.getAttribute("href");
    if (href.startsWith(FILE_LINK) && !link.classList.contains("nv-file")) drawFile(hass, link);
    if (missing.has(href)) link.classList.add("nv-missing");
  }

  if (!onTick) return;
  const boxes = () => [...content.querySelectorAll('input[type="checkbox"]')];
  const found = boxes();
  const note = source();
  const { tasks } = scanMarkdown(note);
  // Only when the boxes line up with the source, one for one and in the same
  // state. Anything else and ticking could change the wrong line.
  if (found.length !== tasks.length || found.some((box, i) => box.checked !== /x/i.test(note[tasks[i]]))) return;
  for (const box of found) {
    if (box.dataset.nv) continue;
    box.dataset.nv = "1";
    box.disabled = false;
    box.setAttribute("aria-label", box.parentElement.textContent.trim().slice(0, 80) || t("Task"));
    box.addEventListener("click", (ev) => ev.stopPropagation());
    box.addEventListener("change", () => onTick(boxes().indexOf(box), box.checked));
  }
};

/** More work than this to compare two texts, and what's between the changes counts as one. */
const MAX_COMPARED = 10_000_000;

/** The steps from one list to another, as [kind, item]: "same", "removed" or "added". */
const compare = (a, b) => {
  let start = 0;
  let end = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start += 1;
  while (end < a.length - start && end < b.length - start && a[a.length - 1 - end] === b[b.length - 1 - end]) end += 1;
  const n = a.length - start - end;
  const m = b.length - start - end;
  const steps = a.slice(0, start).map((item) => ["same", item]);
  let i = 0;
  let j = 0;
  if (n && m && n * m <= MAX_COMPARED) {
    // The longest common part of what's left of both, from each pair of places on.
    const width = m + 1;
    const common = new Uint32Array((n + 1) * width);
    for (let x = n - 1; x >= 0; x -= 1) {
      for (let y = m - 1; y >= 0; y -= 1) {
        common[x * width + y] =
          a[start + x] === b[start + y]
            ? common[(x + 1) * width + y + 1] + 1
            : Math.max(common[(x + 1) * width + y], common[x * width + y + 1]);
      }
    }
    while (i < n && j < m) {
      if (a[start + i] === b[start + j]) {
        steps.push(["same", a[start + i]]);
        i += 1;
        j += 1;
      } else if (common[(i + 1) * width + j] >= common[i * width + j + 1]) {
        steps.push(["removed", a[start + i]]);
        i += 1;
      } else {
        steps.push(["added", b[start + j]]);
        j += 1;
      }
    }
  }
  for (; i < n; i += 1) steps.push(["removed", a[start + i]]);
  for (; j < m; j += 1) steps.push(["added", b[start + j]]);
  return steps.concat(a.slice(a.length - end).map((item) => ["same", item]));
};

const words = (line) => line.match(/[\p{L}\p{N}\p{M}_]+|\s+|[^\p{L}\p{N}\p{M}_\s]/gu) || [];

/** Both sides of an edited line with the edit marked, or null if they're different lines. */
const markWords = (before, after) => {
  const steps = compare(before, after);
  const kept = steps.reduce((sum, [kind, word]) => sum + (kind === "same" ? word.trim().length : 0), 0);
  const length = (list) => list.join("").replace(/\s/g, "").length;
  if (!kept || kept * 2 < Math.min(length(before), length(after))) return null;
  const side = (changed) =>
    steps
      .filter(([kind]) => kind === "same" || kind === changed)
      .map(([kind, word]) => (kind === "same" ? escapeHtml(word) : `<mark>${escapeHtml(word)}</mark>`))
      .join("")
      .replaceAll("</mark><mark>", "");
  return [side("removed"), side("added")];
};

/** Unchanged lines shown around a change. */
const CONTEXT = 2;

/** What changed from one text to the next, line by line. */
const changesHtml = (before, after) => {
  const steps = compare(before.split("\n"), after.split("\n"));
  const line = (kind, html) => {
    const [sign, said] = { same: ["", ""], removed: ["−", t("Removed: ")], added: ["+", t("Added: ")] }[kind];
    return `<div class="line ${kind}"><span class="sign" aria-hidden="true">${sign}</span><span class="line-text">${said ? `<span class="said">${said}</span>` : ""}${html}</span></div>`;
  };
  let html = "";
  // Shared by all lines, so that a long note written anew doesn't hold up the page.
  let budget = MAX_COMPARED;
  for (let i = 0; i < steps.length; ) {
    let end = i;
    if (steps[i][0] === "same") {
      while (end < steps.length && steps[end][0] === "same") end += 1;
      const from = i ? i + CONTEXT : i;
      const to = end < steps.length ? end - CONTEXT : end;
      for (let k = i; k < end; k += 1) {
        // One line takes no more room than saying that it's left out.
        if (k === from && to - from > 1) {
          html += `<div class="skipped">${t("{count} unchanged lines", { count: to - from })}</div>`;
          k = to;
          if (k >= end) break;
        }
        html += line("same", escapeHtml(steps[k][1]));
      }
    } else {
      while (end < steps.length && steps[end][0] !== "same") end += 1;
      const of = (kind) => steps.slice(i, end).filter((step) => step[0] === kind).map((step) => step[1]);
      const removed = of("removed");
      const added = of("added");
      const left = removed.map(escapeHtml);
      const right = added.map(escapeHtml);
      // An edited line is found among the added ones by what it still has in common.
      const from = removed.map(words);
      const to = added.map(words);
      let next = 0;
      for (let x = 0; x < from.length && budget > 0; x += 1) {
        for (let y = next; y < to.length; y += 1) {
          budget -= (from[x].length + 1) * (to[y].length + 1);
          if (budget <= 0) break;
          const marked = markWords(from[x], to[y]);
          if (!marked) continue;
          [left[x], right[y]] = marked;
          next = y + 1;
          break;
        }
      }
      html += left.map((text) => line("removed", text)).join("") + right.map((text) => line("added", text)).join("");
    }
    i = end;
  }
  return `<div class="changes">${html}</div>`;
};

const STYLE = `
  ${FILE_STYLE}
  ${DIAGRAM_STYLE}
  /* Positioned, so .live stays in the note. Without it the page grows as tall as the note. */
  :host { display: block; position: relative; }
  ha-expansion-panel { margin-top: 16px; }
  .body { display: flex; flex-direction: column; gap: 8px; }
  .panel-body { padding: 0 16px 16px; }
  .path, .empty { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); }
  .empty { font-size: inherit; }
  .path { word-break: break-all; }
  ha-markdown { overflow-wrap: anywhere; }
  .editor { min-height: 96px; cursor: text; }
  :host(:not([variant="panel"])) .editor {
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-border-radius-md, 8px);
    padding: 8px 12px;
  }
  /* The toolbar sticks to the very top, over the padding of the panel's scroll area. */
  :host([variant="panel"]) .editor { min-height: 50vh; --notes-vault-bar-top: calc(-1 * var(--notes-vault-pad, 16px)); }
  .status { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; }
  .card-header.head { padding-block: 12px; }
  .head .title { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .head-actions, .head-row {
    display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 8px;
    font-family: var(--ha-font-family-body, inherit); font-size: var(--ha-font-size-m, 14px); letter-spacing: normal;
  }
  .log-entry { display: flex; gap: 8px; align-items: center; }
  .log-entry input {
    flex: 1; min-width: 0; font: inherit; color: inherit; background: transparent; padding: 8px;
    border: 1px solid var(--divider-color); border-radius: var(--ha-border-radius-md, 8px);
  }
  .conflicts { display: flex; flex-direction: column; gap: 12px; align-items: flex-start; }
  .conflicts fieldset {
    width: 100%; box-sizing: border-box; min-width: 0; margin: 0; padding: 8px 12px;
    display: flex; flex-direction: column; gap: 8px;
    border: 1px solid var(--divider-color); border-radius: var(--ha-border-radius-md, 8px);
  }
  .conflicts legend { font-weight: var(--ha-font-weight-medium, 500); }
  .pick { cursor: pointer; }
  .pick pre { margin: 4px 0 0 24px; white-space: pre-wrap; overflow-wrap: anywhere; font-family: var(--ha-font-family-code, monospace); font-size: var(--ha-font-size-s, 12px); }
  .live { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  [hidden] { display: none !important; }
  /* A long note is cut short in a card; the whole of it opens in a dialog. */
  .clamp { max-height: 18em; overflow: hidden; }
  .clamp.clamped {
    cursor: pointer;
    -webkit-mask-image: linear-gradient(to bottom, #000 calc(100% - 4em), transparent);
    mask-image: linear-gradient(to bottom, #000 calc(100% - 4em), transparent);
  }
  .dialog-body { display: flex; flex-direction: column; gap: 16px; }
  .actions, .card-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; align-items: center; gap: 8px; }
  @media (pointer: coarse) {
    ha-button { --ha-button-height: 40px; }
  }
  .card-actions .spacer, .actions .spacer { flex: 1; }
  ha-spinner { align-self: center; }
  ha-card + ha-card { margin-top: 16px; }
  .rows { display: flex; flex-direction: column; padding: 4px 0; }
  .versions { margin: 0 -16px; max-height: 60vh; overflow-y: auto; }
  .version { color: var(--secondary-text-color); }
  .changes { border: 1px solid var(--divider-color); border-radius: 8px; overflow: hidden; line-height: 1.5; }
  .line { display: flex; min-height: 1.5em; padding: 1px 8px 1px 0; }
  .sign { flex: none; width: 24px; text-align: center; user-select: none; -webkit-user-select: none; }
  .line-text { flex: 1; min-width: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
  .line.same { color: var(--secondary-text-color); }
  .line.added { --nv-change: var(--success-color, #43a047); }
  .line.removed { --nv-change: var(--error-color, #db4437); }
  .line.added, .line.removed {
    background: color-mix(in srgb, var(--nv-change) 14%, transparent); box-shadow: inset 3px 0 var(--nv-change);
  }
  .line mark { color: inherit; border-radius: 3px; background: color-mix(in srgb, var(--nv-change) 40%, transparent); }
  .line.removed mark { text-decoration: line-through; }
  .said { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .skipped {
    padding: 4px 24px; color: var(--secondary-text-color); background: var(--secondary-background-color);
    font-size: var(--ha-font-size-s, 12px);
  }
  .row {
    display: flex; align-items: center; gap: 16px; width: 100%; box-sizing: border-box;
    min-height: 48px; padding: 8px 16px; border: none; background: none; cursor: pointer;
    font: inherit; color: var(--primary-text-color); text-align: left;
  }
  .row:hover, .row:focus-visible { background: var(--secondary-background-color); outline: none; }
  .row.active { background: rgba(var(--rgb-primary-color), 0.12); color: var(--primary-color); }
  .row ha-icon, .row .icon { flex: none; color: var(--secondary-text-color); }
  .row .icon { width: 24px; height: 24px; fill: currentColor; }
  .row.active ha-icon, .row.active .icon { color: var(--primary-color); }
  .row .text { display: flex; flex-direction: column; min-width: 0; }
  .row .text > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row .sub { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); }
`;

/**
 * One clickable list row. Built from plain elements: Home Assistant's own list items
 * are internal and 2026.11 stopped registering `ha-list-item`.
 */
/** Drawn as they are: an open folder can have a thousand rows, and an element each to look
 * the icon up is most of the time it takes to show them. */
const ROW_ICONS = {
  "mdi:file-document-outline": "M6,2A2,2 0 0,0 4,4V20A2,2 0 0,0 6,22H18A2,2 0 0,0 20,20V8L14,2H6M6,4H13V9H18V20H6V4M8,12V14H16V12H8M8,16V18H13V16H8Z",
  "mdi:folder-open-outline": "M6.1,10L4,18V8H21A2,2 0 0,0 19,6H12L10,4H4A2,2 0 0,0 2,6V18A2,2 0 0,0 4,20H19C19.9,20 20.7,19.4 20.9,18.5L23.2,10H6.1M19,18H6L7.6,12H20.6L19,18Z",
  "mdi:folder-outline": "M20,18H4V8H20M20,6H12L10,4H4C2.89,4 2,4.89 2,6V18A2,2 0 0,0 4,20H20A2,2 0 0,0 22,18V8C22,6.89 21.1,6 20,6Z",
};
const rowIcon = (icon) =>
  ROW_ICONS[icon] ? `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${ROW_ICONS[icon]}"/></svg>` : `<ha-icon icon="${icon}"></ha-icon>`;

/** `drag` makes it a div: Firefox drags no buttons. The panel gives it a button's keys. */
const row = ({ attrs, icon, label, sub, active, indent = 0, drag = false }) => `
  <${drag ? `div role="button" tabindex="0" draggable="true"` : `button type="button"`} class="row${active ? " active" : ""}" ${attrs}${indent ? ` style="padding-left: min(${16 + indent * 20}px, 40%)"` : ""}>
    ${icon ? rowIcon(icon) : ""}
    <span class="text"><span>${label}</span>${sub != null ? `<span class="sub">${sub}</span>` : ""}</span>
  </${drag ? "div" : "button"}>`;

/** A moment as Home Assistant is set to write it. */
const formatTime = (hass, iso) => {
  const { language, time_format: format, time_zone: zone } = hass.locale || {};
  const options = { dateStyle: "medium", timeStyle: "short" };
  if (format === "12" || format === "24") options.hour12 = format === "12";
  if (zone === "server" && hass.config?.time_zone) options.timeZone = hass.config.time_zone;
  return new Date(iso).toLocaleString(format === "system" ? undefined : language, options);
};

/** Who or what made a change, as the log says it. */
const SOURCES = { ui: "Home Assistant UI", mcp: "Assistant", service: "Action", webdav: "Obsidian or WebDAV", home_assistant: "Home Assistant" };
const sources = (by) => (by || []).map((source) => t(SOURCES[source] || source)).join(", ");

const NOTE_FIELD = { name: "note", selector: { text: { multiline: true } } };
const BLANK = "__blank__";
const MDI_CHECK = "M21,7L9,19L3.5,13.5L4.91,12.09L9,16.17L19.59,5.59L21,7Z";


/**
 * The note editor. `setTarget({entity_id})`, `{device_id}`, `{area_id}` or `{path}`.
 * `variant` is `inline` (more-info dialog), `card` (pages and dashboards), `panel`, or
 * `dialog` (the whole note, opened from a card that cut it short).
 * Fires `notes-vault-open` with a path when a link to another note is followed in the
 * panel, and `notes-vault-changed` after a save or delete.
 */
class NotesVaultNote extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._target = null;
    this._state = { loading: true };
    this._unsub = null;
    // Capture phase: Home Assistant's textarea handles keys before they bubble out.
    this.shadowRoot.addEventListener(
      "keydown",
      (ev) => {
        if (!this._state.session) return;
        if (ev.key === "Enter" && (ev.metaKey || ev.ctrlKey)) {
          ev.preventDefault();
          ev.stopPropagation();
          if (this._autosaves) this._done();
          else this._save();
        } else if (ev.key === "Escape") {
          // The completion list closes first, and the panel has nothing to cancel.
          // A table cell or a picture is left before the editor is.
          if (this._editor?.inPart || this._autosaves || this.shadowRoot.querySelector(".cm-tooltip-autocomplete")) return;
          // Close the editor, not the dialog around it.
          ev.preventDefault();
          ev.stopPropagation();
          if (!this._state.saving) this._cancel();
        }
      },
      true,
    );
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("change", (ev) => ev.target.dataset?.pick && this._pick(ev.target));
    this.shadowRoot.addEventListener("keydown", (ev) => {
      if (!ev.target.closest?.(".log-entry")) return;
      // Home Assistant's shortcuts and dialogs listen further out.
      ev.stopPropagation();
      if (ev.key === "Enter") this._addEntry();
      else if (ev.key === "Escape") this._log();
    });
    // Where a press started, to tell a click from the end of a text selection.
    this.shadowRoot.addEventListener("pointerdown", (ev) => (this._press = [ev.clientX, ev.clientY]), true);
  }

  set hass(hass) {
    this._hass = hass;
    const form = this.shadowRoot.querySelector("ha-form");
    if (form) form.hass = hass;
  }

  get hass() {
    return this._hass || getHass();
  }

  get _variant() {
    return this.getAttribute("variant") || "card";
  }

  /** An editor open in the panel saves as you type, the way Obsidian does. Everywhere else has Save. */
  get _autosaves() {
    return this._variant === "panel" && !!this._state.session;
  }

  /** What unsaved text is filed under: the same note from any variant. */
  get _noteKey() {
    return this._state.path || this._targetKey;
  }

  setTarget(target) {
    const key = JSON.stringify(target);
    if (key === this._targetKey) return;
    // Anything typed into the note being left is saved or kept on the way out.
    this._leave();
    this._target = target;
    this._targetKey = key;
    this._state = { loading: true };
    this._render();
    this._load();
  }

  /** Let go of the open editor. Its text is saved (panel) or kept, never dropped. */
  _leave() {
    const session = this._state.session;
    this._starting = null;
    clearTimeout(this._timer);
    const editor = this._editor;
    if (session && editor?.uploading) {
      // Pictures still on their way go into the note first. The editor lives on
      // for that, out of sight.
      this._editor = null;
      this._editorHost = null;
      this._state = { ...this._state, session: undefined };
      const inPanel = this._variant === "panel";
      pendingSaves += 1;
      const finish = async () => {
        try {
          await editor.settled();
          session.draft = editor.getValue();
          editor.destroy();
          if (session.saving) await session.saving;
          if (!inPanel || !(await this._flush(session))) keepDraft(session);
        } finally {
          pendingSaves -= 1;
        }
      };
      track(session.targetKey, finish());
      return;
    }
    this._destroyEditor();
    if (!session) return;
    this._state = { ...this._state, session: undefined };
    if (this._variant === "panel") {
      // Saved against the session's own target, whatever this element shows next.
      track(session.targetKey, this._flush(session).then((ok) => ok || keepDraft(session)));
    } else if (session.saving) {
      track(session.targetKey, session.saving.then(() => keepDraft(session)));
    } else {
      keepDraft(session);
    }
  }

  connectedCallback() {
    liveNotes.add(this);
    loadElement("ha-markdown");
    this._subscribe();
    if (this._gone) {
      this._gone = false;
      this._load();
    }
  }

  disconnectedCallback() {
    // A move within the page disconnects and reconnects at once: nothing to do then.
    queueMicrotask(() => {
      if (this.isConnected || this._gone) return;
      this._gone = true;
      liveNotes.delete(this);
      this._leave();
      this._state = { loading: true };
      this._clampObserver?.disconnect();
      this._mdObserver?.disconnect();
      if (this._unsub) {
        this._unsub.then((unsub) => unsub()).catch(() => {});
        this._unsub = null;
      }
    });
  }

  async _subscribe() {
    const hass = this.hass;
    if (!hass || this._unsub || this._subscribing) return;
    this._subscribing = true;
    const info = await getInfo(hass);
    this._subscribing = false;
    // Only administrators may subscribe to arbitrary events.
    if (!info.can_edit || !this.isConnected) return;
    this._unsub = hass.connection
      .subscribeEvents((ev) => {
        if (!this._state.path || ev.data.path !== this._state.path) return;
        // A reading view follows every change, other tabs' included. An open editor
        // only follows changes made outside the UI, and only with nothing unsaved.
        if (!this._state.session) this._refresh();
        else if (ev.data.source !== "ui") this._follow();
      }, "notes_vault_updated")
      .catch(() => {});
  }

  /** Read the note. `edit` asks the panel to open the editor on it. */
  async _load({ edit = false, notice } = {}) {
    const hass = this.hass;
    const target = this._target;
    if (!hass || !target) return;
    try {
      await inflight.get(this._targetKey);
      const info = await getInfo(hass);
      if (!info.loaded) {
        this._state = { unavailable: true };
        setTimeout(() => this.isConnected && target === this._target && this._load({ edit, notice }), 10000);
      } else {
        this._hasHistory = info.history;
        const result = (await takeEarly(JSON.stringify(target))) || (await hass.callWS({ type: "notes_vault/get", ...target }));
        if (target !== this._target || this._state.session) return;
        this._state = { ...result, canEdit: info.can_edit, notice };
        // Notes open for reading. The panel goes straight to the editor for one
        // that doesn't exist yet, since that's one being created.
        if (this._variant === "panel" && info.can_edit && (edit || !result.exists) && !drafts.has(this._noteKey)) {
          await this._begin({ focus: !result.exists });
          return;
        }
      }
    } catch (err) {
      if (target !== this._target || this._state.session) return;
      this._state = { error: said(err) };
    }
    this._render();
  }

  /** Redraw a reading view if the file is no longer what's on screen. */
  async _refresh() {
    const target = this._target;
    const state = this._state;
    const busy = () => this._ticks?.pending && this._ticks.target === target;
    if (state.loading || state.past || busy()) return;
    try {
      const result = await this.hass.callWS({ type: "notes_vault/get", ...target });
      if (target !== this._target || state !== this._state || state.session || busy()) return;
      // Our own saves end up here too, and match what's already shown.
      if (result.note === state.note && result.exists === state.exists) {
        Object.assign(state, { mtime: result.mtime, hash: result.hash });
        return;
      }
      this._state = { ...result, canEdit: state.canEdit, notice: state.notice };
      this._render();
    } catch (err) {
      // Keep showing what there is.
    }
  }

  /** Take a change made outside the UI into an editor with nothing unsaved. */
  async _follow() {
    const session = this._state.session;
    const idle = () => session === this._state.session && !session.saving && !dirty(session) && !this._editor?.uploading;
    if (!this._autosaves || !idle() || this._state.finishing) return;
    let result;
    try {
      result = await this.hass.callWS({ type: "notes_vault/get", ...session.target });
    } catch (err) {
      return;
    }
    if (!idle()) return;
    if (result.hash === session.hash && result.exists === session.exists) {
      // Home Assistant only rewrote the properties.
      session.mtime = result.mtime;
      return;
    }
    const text = result.note || result.template?.body || "";
    Object.assign(session, { draft: text, base: text, mtime: result.mtime, hash: result.hash, exists: result.exists, conflict: false, error: undefined });
    Object.assign(this._state, result, { templates: undefined });
    this._editor?.setValue(text);
    this._render();
  }

  /**
   * Write a session's text to its own target. Resolves to the server's answer, or
   * null on failure. Nothing here reads what the element is showing now.
   */
  _write(session) {
    const note = session.draft;
    // The version being edited, so a save can't silently replace a change made
    // meanwhile by an assistant, Obsidian or another tab.
    const mtime = session.exists ? (session.mtime ?? null) : null;
    const message = { type: "notes_vault/set", note, mtime, hash: session.hash, ...session.target };
    if (session.exists) message.base = session.base;
    // The first save of an edit session keeps a copy of what it overwrites.
    if (!session.versionKept) message.keep_version = true;
    const hass = this.hass;
    pendingSaves += 1;
    const run = async () => {
      try {
        const result = await hass.callWS(message);
        const created = !session.exists;
        // The note had changed elsewhere, and the server kept both changes.
        const merged = !!result.note && trimLines(result.note) !== trimLines(note);
        Object.assign(session, { mtime: result.mtime, exists: result.exists ?? true, versionKept: true, error: undefined, conflict: null });
        if (merged && session.draft !== note) {
          // More was typed meanwhile. With the old hash the next save merges again,
          // from the text that was sent.
          session.base = note;
        } else {
          Object.assign(session, { base: merged ? result.note : note, hash: result.hash });
          if (merged) {
            session.draft = result.note;
            if (session === this._state.session) this._editor?.setValue(result.note);
            toast(t("Combined with a change made elsewhere"));
          }
        }
        this._saved(session, result, created);
        return result;
      } catch (err) {
        session.conflict = err.code === "changed" ? await this._compare(session) : null;
        session.error = session.conflict ? t(CONFLICT) : said(err);
        if (session === this._state.session) this._render();
        return null;
      } finally {
        pendingSaves -= 1;
      }
    };
    session.saving = run().finally(() => {
      session.saving = null;
      this._setStatus();
    });
    this._setStatus();
    return session.saving;
  }

  /** What an edit and a change made elsewhere disagree about. */
  async _compare(session) {
    const draft = session.draft;
    try {
      const found = await this.hass.callWS({ type: "notes_vault/merge", base: session.base ?? "", note: draft, ...session.target });
      return { ...found, draft, picks: {} };
    } catch (err) {
      return { chunks: [], draft, picks: {} };
    }
  }

  /** The places both changed, each with a choice. */
  _conflictBody(conflict) {
    const places = conflict.chunks.map((chunk, i) => ({ ...chunk, i })).filter((chunk) => "mine" in chunk);
    if (!places.length) return "";
    const pick = (i, which, label, text) => `
      <label class="pick">
        <span><input type="radio" name="pick-${i}" data-pick="${i}" value="${which}"${conflict.picks[i] === which ? " checked" : ""}> ${escapeHtml(t(label))}</span>
        ${text === undefined ? "" : `<pre>${escapeHtml(text) || `<em>${t("Deleted")}</em>`}</pre>`}
      </label>`;
    return `<div class="conflicts">${places
      .map(
        ({ i, mine, theirs }) => `
        <fieldset>
          <legend>${escapeHtml(this._placeName(conflict.chunks, i))}</legend>
          ${pick(i, "mine", "Yours", mine)}${pick(i, "theirs", "Changed elsewhere", theirs)}${mine && theirs ? pick(i, "both", "Keep both") : ""}
        </fieldset>`,
      )
      .join("")}
      ${this._button("resolve", "Use these", { appearance: "filled", disabled: places.some(({ i }) => !conflict.picks[i]) })}
    </div>`;
  }

  /** The heading above a place, to say where in the note it is. */
  _placeName(chunks, at) {
    const above = chunks.slice(0, at).map((chunk) => chunk.text ?? chunk.theirs).join("\n").split("\n");
    const heading = above.reverse().find((line) => /^#{1,6}\s+\S/.test(line));
    return heading ? heading.replace(/^#+\s+/, "") : t("At the top");
  }

  /** Take the choices, and save them over the version they were made for. */
  async _resolve() {
    const session = this._state.session;
    let conflict = session?.conflict;
    if (!conflict) return;
    if (session.draft !== conflict.draft) {
      // Typing went on below the choices, which don't know about that.
      session.conflict = await this._compare(session);
      if (session !== this._state.session) return;
      conflict = session.conflict;
    }
    if (!conflict.chunks.length || conflict.chunks.some((chunk, i) => "mine" in chunk && !conflict.picks[i])) {
      this._render();
      toast("Your text has changed since. Please choose again.");
      return;
    }
    const picked = ({ text, mine, theirs }, i) => (text !== undefined ? text : { mine, theirs, both: `${mine}\n${theirs}` }[conflict.picks[i]]);
    const text = conflict.chunks
      .map((chunk, i) => [picked(chunk, i), chunk.text !== undefined])
      .filter(([part, settled]) => part || settled)
      .map(([part]) => part)
      .join("\n");
    Object.assign(session, { draft: text, base: conflict.note, hash: conflict.hash, mtime: conflict.mtime, exists: conflict.exists, conflict: null, error: undefined });
    this._editor?.setValue(text);
    this._render();
    if (this._autosaves) await this._flush(session);
  }

  _pick(input) {
    const conflict = this._state.session?.conflict;
    if (!conflict) return;
    conflict.picks[input.dataset.pick] = input.value;
    const left = conflict.chunks.some((chunk, i) => "mine" in chunk && !conflict.picks[i]);
    this.shadowRoot.querySelector('[data-action="resolve"]')?.toggleAttribute("disabled", left);
  }

  /** The button for a line in the logbook: a field for it, below the note. */
  _log() {
    this._state.logging = !this._state.logging;
    this._render();
    // A panel that was only just drawn doesn't show what's in it yet, and what can't
    // be seen can't have the focus.
    setTimeout(() => this.shadowRoot.querySelector(".log-entry input")?.focus(), 60);
  }

  async _addEntry() {
    const state = this._state;
    const input = this.shadowRoot.querySelector(".log-entry input");
    const text = input?.value.trim();
    if (!text || input.disabled) return;
    input.disabled = true;
    try {
      await this.hass.callWS({ type: "notes_vault/log", text, ...this._target });
    } catch (err) {
      input.disabled = false;
      toast(t("Not added: {error}", { error: said(err) }));
      return;
    }
    toast(t("Added to the logbook"));
    if (state === this._state) this._load();
  }

  _saved(session, result, created) {
    if (session === this._state.session) {
      const { backlinks } = this._state;
      Object.assign(this._state, result, { backlinks: result.backlinks ?? backlinks });
      this.shadowRoot.querySelector("ha-alert.save-error")?.remove();
      this._editor?.refreshLinks();
    }
    if (created && this._variant === "panel") {
      // A note that has left the page can't reach the panel by bubbling.
      if (this.isConnected) this._fire("notes-vault-changed", { path: result.path });
      else window.dispatchEvent(new CustomEvent("notes-vault-tree"));
    }
  }

  /** Save until nothing is left unsaved. False if a save failed. */
  async _flush(session) {
    for (;;) {
      if (session.saving) await session.saving;
      else if (session.conflict) return false;
      else if (!dirty(session)) return true;
      else if (!(await this._write(session))) return false;
    }
  }

  /** The Save button, outside the panel. */
  async _save() {
    const session = this._state.session;
    if (!session || session.saving) return;
    if (this._editor?.uploading) {
      await this._editor.settled();
      if (session !== this._state.session || session.saving) return;
    }
    this._state.saving = true;
    session.error = undefined;
    this._render();
    const result = await this._write(session);
    if (session !== this._state.session) {
      if (result) this._fire("notes-vault-changed", { path: result.path });
      return;
    }
    this._state.saving = false;
    // Typing went on while it saved: stay, so that isn't lost.
    if (result && !dirty(session)) {
      this._destroyEditor();
      this._state = { ...result, canEdit: this._state.canEdit };
    }
    this._render();
    if (result) this._fire("notes-vault-changed", { path: result.path });
  }

  /** The panel's Done button: get everything saved, then back to reading. */
  async _done() {
    const session = this._state.session;
    if (!session || this._state.finishing) return;
    const state = this._state;
    state.finishing = true;
    clearTimeout(this._timer);
    this._setStatus();
    let result = null;
    try {
      // Again if more was typed while the note was being read back.
      do {
        await this._editor?.settled();
        if (!(await this._flush(session))) break;
        result = await this.hass.callWS({ type: "notes_vault/get", ...session.target });
      } while (this._state === state && state.session === session && dirty(session));
    } catch (err) {
      session.error = said(err);
      result = null;
    }
    if (this._state !== state || state.session !== session) return;
    state.finishing = false;
    if (!result || dirty(session)) {
      this._render();
      return;
    }
    clearTimeout(this._timer);
    this._destroyEditor();
    this._state = { ...result, canEdit: state.canEdit };
    this._render();
  }

  async _delete() {
    if (!this._state.confirmDelete) {
      this._state.confirmDelete = true;
      // Only the button: rendering the note again would send a long one back to the
      // top, with this button out of sight below.
      const button = this.shadowRoot.querySelector('[data-action="delete"]');
      if (button) {
        button.textContent = t("Delete for good");
        button.setAttribute("appearance", "filled");
      }
      return;
    }
    const state = this._state;
    const { path, session } = state;
    // No autosave may run alongside: it would bring the note back.
    clearTimeout(this._timer);
    state.deleting = true;
    try {
      if (session?.saving) await session.saving;
      await this.hass.callWS({ type: "notes_vault/delete", path });
      if (this._state === state) state.session = undefined;
      drafts.delete(path);
      this._fire("notes-vault-changed", { path, deleted: true });
    } catch (err) {
      Object.assign(state, { deleting: false, confirmDelete: false });
      if (session) session.error = said(err);
      else state.notice = t("Not deleted: {error}", { error: said(err) });
      this._render();
    }
  }

  /** The Edit button. Reads the note again first, so it starts from what's on disk. */
  async _edit() {
    const target = this._target;
    if (!this._state.canEdit || this._state.session || this._state.loading || this._starting === target) return;
    this._starting = target;
    try {
      await inflight.get(this._targetKey);
      const result = await this.hass.callWS({ type: "notes_vault/get", ...target });
      if (this._starting !== target || target !== this._target || this._state.session) return;
      this._state = { ...result, canEdit: this._state.canEdit };
      if (drafts.has(this._noteKey)) this._resume();
      else await this._begin({ focus: true });
    } catch (err) {
      if (target !== this._target) return;
      this._state.notice = t("Could not open the editor: {error}", { error: said(err) });
      this._render();
    } finally {
      if (this._starting === target) this._starting = null;
    }
  }

  /** Start an edit session on the note just read. */
  async _begin({ focus = true } = {}) {
    const state = this._state;
    const target = this._target;
    let draft = state.note || "";
    let templates;
    let templateName;
    // A new note on an entity, device or area starts from the template that fits it,
    // or the one it was pre-filled with, with the others on offer.
    if (!state.note) {
      const current = state.template;
      try {
        const result = await this.hass.callWS({ type: "notes_vault/template", ...target });
        templates = result.templates;
        const template = current || result.template;
        templateName = template?.name ?? BLANK;
        draft = template?.body ?? "";
      } catch (err) {
        if (current) draft = current.body;
      }
      if (this._state !== state || target !== this._target || state.session) return;
    }
    Object.assign(state, { templates, templateName, notice: undefined });
    // What's on disk, or the template a new note starts from: nothing to save yet.
    this._open({ draft, base: draft, mtime: state.mtime, hash: state.hash, exists: state.exists, versionKept: !state.exists }, focus);
  }

  _open(fields, focus) {
    this._focusOnMount = focus;
    this._state.session = { ...fields, target: this._target, targetKey: this._targetKey, key: this._noteKey, saving: null, conflict: false };
    this._state.saving = false;
    this._state.finishing = false;
    this._render();
    if (this._state.plain && focus) {
      // ha-form loads the text selector lazily; focus once it has rendered.
      setTimeout(() => this.shadowRoot.querySelector("ha-form")?.focus?.(), 200);
    }
  }

  /** Carry on with a kept draft, from the version it was based on so conflicts show. */
  _resume() {
    const key = this._noteKey;
    const kept = drafts.get(key);
    if (!kept || !this._state.canEdit || this._state.session) return;
    drafts.delete(key);
    this._open(kept, true);
    for (const note of liveNotes) note._draftsChanged(key);
    if (this._autosaves) this._changed(kept.draft);
  }

  _discard() {
    const key = this._noteKey;
    if (!this._state.confirmDiscard) {
      this._state.confirmDiscard = true;
      this._render();
      return;
    }
    drafts.delete(key);
    this._state.confirmDiscard = false;
    this._render();
    for (const note of liveNotes) note._draftsChanged(key);
  }

  _draftsChanged(key) {
    if (this._noteKey === key && !this._state.session && !this._state.loading) this._render();
  }

  /** A checkbox ticked while reading. Saved one after another, in order. */
  _tick(index, checked) {
    const state = this._state;
    if (!state.canEdit || !state.exists || state.session || !state.note) return;
    const at = scanMarkdown(state.note).tasks[index];
    if (at === undefined) return;
    const note = state.note.slice(0, at) + (checked ? "x" : " ") + state.note.slice(at + 1);
    state.note = note;
    const target = this._target;
    let job = this._ticks;
    if (!job?.pending || job.target !== target || job.failed) {
      job = this._ticks = { target, mtime: state.mtime ?? null, hash: state.hash, pending: 0, chain: Promise.resolve() };
    }
    const hass = this.hass;
    job.pending += 1;
    pendingSaves += 1;
    job.chain = job.chain.then(async () => {
      let problem;
      try {
        if (!job.failed) {
          const result = await hass.callWS({ type: "notes_vault/set", note, mtime: job.mtime, hash: job.hash, ...target });
          job.mtime = result.mtime;
          job.hash = result.hash;
          if (target === this._target && !this._state.session) Object.assign(this._state, { mtime: result.mtime, hash: result.hash });
        }
      } catch (err) {
        job.failed = true;
        problem =
          err.code === "changed"
            ? t("This note changed elsewhere, so the tick was not saved. This is the latest version.")
            : t("The tick was not saved: {error}", { error: said(err) });
      }
      job.pending -= 1;
      pendingSaves -= 1;
      if (!problem) {
        // A change from elsewhere may have been skipped while ticks were queued.
        if (!job.pending && !job.failed && target === this._target && !this._state.session) this._refresh();
        return;
      }
      if (target === this._target && this.isConnected) {
        // Not through _load: it would wait for this very chain.
        inflight.delete(this._targetKey);
        this._load({ notice: problem });
      } else {
        toast(problem);
      }
    });
    track(this._targetKey, job.chain);
  }

  /** Show the live-preview editor in its slot, creating it the first time. */
  _mountEditor(hadFocus) {
    const slot = this.shadowRoot.querySelector(".editor-slot");
    if (!slot) return;
    if (!this._editorHost) {
      const host = document.createElement("div");
      host.className = "editor";
      // Clicking the empty space below the text puts the cursor at the end.
      host.addEventListener("mousedown", (ev) => {
        if (ev.target !== host || !this._editor) return;
        ev.preventDefault();
        this._editor.focusEnd();
      });
      // Home Assistant's keyboard shortcuts ("e" for the entity search, "c" for
      // commands) only stand down for inputs and textareas, and can't see the
      // editor inside this shadow root. Keys typed into it stop here, after the
      // editor has handled them.
      host.addEventListener("keydown", (ev) => ev.stopPropagation());
      this._editorHost = host;
      loadEditor()
        .then((mod) => {
          if (host !== this._editorHost) return;
          this._editor = mod.createEditor({
            parent: host,
            root: this.shadowRoot,
            doc: this._state.session?.draft ?? "",
            resolveLink: (target) => this._resolveLink(target),
            listNotes: () => this._noteOptions(),
            // An editor kept for its uploads no longer speaks for this element.
            onChange: (text) => host === this._editorHost && this._changed(text),
            translate: t,
            hint: t("Start writing. Type [[ to link a note, an entity, a device or an area."),
            mode: readMode(),
            onModeChange: saveMode,
            uploadImage: this.hass.fetchWithAuth ? (file, options) => uploadPicture(this.hass, file, options) : undefined,
            imageUrl: (name) => pictureUrl(this.hass, name),
            attachFile: this.hass.fetchWithAuth ? (file, options) => uploadFile(this.hass, file, options) : undefined,
            drawFile: (link, name, label) => {
              link.textContent = label;
              link.setAttribute("href", fileHref(name, label));
              drawFile(this.hass, link);
            },
            drawDiagram,
            looks: CALLOUT_LOOKS,
            onError: toast,
          });
          if (this._focusOnMount) this._editor.focus();
          this._focusOnMount = false;
          // Links typed since the last save resolve against the note list.
          this._noteOptions().then(() => this._editor?.refreshLinks());
        })
        .catch(() => {
          // No editor (an old browser, a failed download): the plain text box.
          this._destroyEditor();
          this._state.plain = true;
          this._render();
        });
    }
    slot.replaceWith(this._editorHost);
    if (this._editor) {
      this._editor.view.requestMeasure();
      if (hadFocus) this._editor.focus();
    }
  }

  _destroyEditor() {
    this._editor?.destroy();
    this._editor = null;
    this._editorHost = null;
  }

  _changed(text) {
    const state = this._state;
    const session = state.session;
    if (!session) return;
    session.draft = text;
    if (dirty(session)) this.shadowRoot.querySelector(".template-menu")?.remove();
    if (state.confirmCancel) {
      state.confirmCancel = false;
      const cancel = this.shadowRoot.querySelector('[data-action="cancel"]');
      if (cancel) cancel.textContent = t("Cancel");
    }
    if (!this._autosaves || session.conflict || state.deleting) return;
    this._setStatus();
    clearTimeout(this._timer);
    this._timer = setTimeout(() => state.session === session && !state.deleting && this._flush(session), AUTOSAVE_MS);
  }

  _setStatus() {
    const status = this.shadowRoot.querySelector(".status");
    if (status) status.textContent = this._statusText();
    const done = this.shadowRoot.querySelector('[data-action="done"]');
    if (done) done.toggleAttribute("disabled", !!this._state.finishing);
  }

  _statusText() {
    const session = this._state.session;
    if (!session) return "";
    if (session.saving) return t("Saving…");
    if (dirty(session)) return t("Unsaved");
    return session.exists ? t("Saved") : "";
  }

  /** Save and stop editing, before the file moves. False if something can't be saved. */
  async settle() {
    await this._ticks?.chain;
    await inflight.get(this._targetKey);
    await this._done();
    return !this._state.session;
  }

  /** Throw away what's unsaved and load the note as it is now. */
  _reload() {
    clearTimeout(this._timer);
    this._destroyEditor();
    this._state = { loading: true };
    this._render();
    this._load({ edit: this._variant === "panel" });
  }

  /** Where a wikilink in the editor goes, and the name to show for it. */
  _resolveLink(target) {
    if (!target) return null;
    const inPanel = this._variant === "panel";
    const known = this._state.links?.[target];
    const path = known?.path || this._notePaths?.get(target);
    if (!path) {
      // A link to a note that doesn't exist yet creates it, as in Obsidian.
      const newPath = `${target}.md`;
      let href = null;
      if (inPanel) href = `#notes-vault-path=${encodeURIComponent(newPath)}`;
      else if (this._state.canEdit) href = panelHref(newPath);
      return { href, exists: false };
    }
    const href = inPanel
      ? `#notes-vault-path=${encodeURIComponent(path)}`
      : (known && haHref(known)) || panelHref(path);
    return { href, label: this._noteNames?.get(path), exists: true };
  }

  /**
   * The notes a `[[` can complete to. A link uses the file name when that's
   * unique in the vault, as Obsidian does, and the full path otherwise.
   */
  async _noteOptions() {
    const notes = await listNotes(this.hass);
    const counts = new Map();
    for (const note of notes) {
      const name = fileName(note.path);
      counts.set(name, (counts.get(name) || 0) + 1);
    }
    this._notePaths = new Map();
    this._noteNames = new Map();
    const options = notes.map((note) => {
      const full = note.path.replace(/\.md$/, "");
      const name = fileName(note.path);
      this._notePaths.set(full, note.path);
      if (!this._notePaths.has(name)) this._notePaths.set(name, note.path);
      if (note.name) this._noteNames.set(note.path, note.name);
      return {
        target: counts.get(name) > 1 ? full : name,
        label: note.name || name,
        detail: note.path.includes("/") ? note.path.slice(0, note.path.lastIndexOf("/")) : "",
      };
    });
    return options;
  }

  async _pickTemplate(name) {
    const state = this._state;
    const session = state.session;
    if (!session) return;
    let body = "";
    if (name !== BLANK) {
      const result = await this.hass.callWS({ type: "notes_vault/template", name, ...session.target });
      body = result.template?.body ?? "";
    }
    // Typed into while the template was fetched: leave the text alone.
    if (this._state !== state || state.session !== session || dirty(session) || this._editor?.uploading) return;
    state.templateName = name;
    // Another template is still an untouched note, not something to save.
    session.draft = session.base = body;
    this._editor?.setValue(body);
    this._render();
  }

  _cancel() {
    const state = this._state;
    if (dirty(state.session) && !state.confirmCancel) {
      state.confirmCancel = true;
      const cancel = this.shadowRoot.querySelector('[data-action="cancel"]');
      if (cancel) cancel.textContent = t("Discard changes");
      return;
    }
    this._destroyEditor();
    if (this._target.path && !state.exists) {
      // Nothing to go back to: the note was never saved.
      state.session = undefined;
      this._fire("notes-vault-changed", { path: state.path, deleted: true });
      return;
    }
    this._state = {
      ...state,
      session: undefined,
      saving: false,
      confirmCancel: false,
      templates: undefined,
      templateName: undefined,
    };
    this._render();
    // Changes made elsewhere while the editor was open weren't followed.
    this._refresh();
  }

  // -- Past versions ---------------------------------------------------------------

  /** Ask for something about the past versions, and show it unless they were left. */
  async _ask(past, message, before) {
    this._render();
    try {
      const ask = (more) => this.hass.callWS({ ...message, ...more, ...this._target });
      const [result, older] = await Promise.all([ask(), before && ask({ version: before.id })]);
      if (older) result.before = older.note;
      if (this._state.past !== past) return;
      Object.assign(past, result, { loading: false });
    } catch (err) {
      if (this._state.past !== past) return;
      Object.assign(past, { loading: false, error: said(err) });
    }
    this._render();
  }

  /** The History button: the versions of the note instead of the note. */
  async _history() {
    const state = this._state;
    if (state.past || state.session || !state.exists) return;
    // A tick still being saved belongs in it.
    await inflight.get(this._targetKey);
    if (state !== this._state || state.session) return;
    const past = (state.past = { loading: true });
    await this._ask(past, { type: "notes_vault/history" });
  }

  _showVersion(id) {
    const { versions } = this._state.past;
    const at = versions.findIndex((version) => version.id === id);
    // The first version has nothing to be compared with, so it's shown whole.
    const older = versions[at + 1];
    const past = (this._state.past = { versions, shown: versions[at], older, whole: !older, loading: true });
    this._ask(past, { type: "notes_vault/version", version: id }, older);
  }

  _versions() {
    const { versions } = this._state.past;
    this._state.past = { versions };
    this._render();
  }

  _showWhole() {
    this._state.past.whole = true;
    this._render();
  }

  _showChanges() {
    this._state.past.whole = false;
    this._render();
  }

  /** Back to the note, as it is by now. */
  _closeHistory() {
    this._state.past = null;
    this._render();
    this._refresh();
  }

  async _restore() {
    const state = this._state;
    const { past } = state;
    if (past?.note === undefined || past.restoring) return;
    past.restoring = true;
    past.error = undefined;
    this._render();
    pendingSaves += 1;
    try {
      // Only over the version that was being read, and with a copy of it in the trash.
      await this.hass.callWS({ type: "notes_vault/set", note: past.note, mtime: state.mtime ?? null, hash: state.hash, keep_version: true, ...this._target });
    } catch (err) {
      Object.assign(past, {
        restoring: false,
        error: err.code === "changed" ? t("Not restored: the note changed in the meantime. Close the history to see it as it is now.") : t("Not restored: {error}", { error: said(err) }),
      });
      if (this._state === state) this._render();
      return;
    } finally {
      pendingSaves -= 1;
    }
    toast(t("Restored the version from {time}", { time: formatTime(this.hass, past.time) }));
    if (this._state === state) this._load();
  }

  /** What the History button shows: the list, or one version. */
  _pastBody() {
    const { past } = this._state;
    const error = past.error ? `<ha-alert alert-type="error">${escapeHtml(past.error)}</ha-alert>` : "";
    if (past.shown) {
      const time = escapeHtml(formatTime(this.hass, past.shown.time));
      let text = "";
      if (past.loading) text = `<ha-spinner size="small"></ha-spinner>`;
      else if (past.note !== undefined) text = past.whole ? `<ha-markdown breaks></ha-markdown>` : changesHtml(past.before, past.note);
      const compared = past.whole ? "" : `. ${t("Changes since {time}:", { time: escapeHtml(formatTime(this.hass, past.older.time)) })}`;
      return `<div class="version">${past.shown.current ? t("Current version, from {time}", { time }) : t("Version from {time}", { time })}${compared}</div>${error}${text}`;
    }
    if (past.loading) return `<ha-spinner size="small"></ha-spinner>`;
    if (error) return error;
    if (!past.versions.length) return `<span class="empty">${t("No versions of this note have been logged yet.")}</span>`;
    const rows = past.versions.map(({ id, time, added, removed, current, by }) => {
      const changes = [added && t("{count} lines added", { count: added }), removed && t("{count} lines removed", { count: removed })].filter(Boolean).join(", ") || t("Lines moved");
      return row({
        attrs: `data-version="${escapeHtml(id)}"`,
        icon: "mdi:history",
        label: escapeHtml(formatTime(this.hass, time)),
        sub: escapeHtml([current && t("Current version"), changes, sources(by)].filter(Boolean).join(" · ")),
      });
    });
    return `<div class="rows versions">${rows.join("")}</div>`;
  }

  _rename() {
    this._fire("notes-vault-rename", { path: this._state.path });
  }

  _openInHa() {
    const href = haHref(this._state.ha);
    if (href?.startsWith("#notes-vault-entity=")) {
      this._fire("hass-more-info", { entityId: href.split("=")[1] });
    } else if (href) {
      navigate(href);
    }
  }

  _fire(type, detail) {
    this.dispatchEvent(new CustomEvent(type, { detail, bubbles: true, composed: true }));
  }

  _onClick(ev) {
    const path = ev.composedPath();
    const anchor = path.find((el) => el.tagName === "A");
    const href = anchor?.getAttribute("href") || "";
    const control = path.find((el) => el.dataset?.action);
    const action = control && !control.hasAttribute("disabled") ? control.dataset.action : null;
    const open = path.find((el) => el.dataset?.open)?.dataset.open;
    const version = path.find((el) => el.dataset?.version)?.dataset.version;
    const clamped = !anchor && path.some((el) => el.classList?.contains("clamped"));
    if (clamped) {
      // Not on a checkbox or button, nor at the end of dragging a selection.
      const interactive = path.some((el) => ["INPUT", "SELECT", "BUTTON", "HA-BUTTON", "SUMMARY"].includes(el.tagName));
      const dragged = this._press && Math.hypot(ev.clientX - this._press[0], ev.clientY - this._press[1]) > 5;
      const selection = this.shadowRoot.getSelection?.() ?? window.getSelection?.();
      if (!interactive && !dragged && (!selection || selection.isCollapsed)) this._showAll();
    } else if (href.startsWith("#notes-vault-entity=")) {
      ev.preventDefault();
      ev.stopPropagation();
      this._fire("hass-more-info", { entityId: href.slice("#notes-vault-entity=".length) });
    } else if (href.startsWith("#notes-vault-path=")) {
      ev.preventDefault();
      ev.stopPropagation();
      this._fire("notes-vault-open", { path: decodeURIComponent(href.slice("#notes-vault-path=".length)) });
    } else if (href.startsWith(FILE_LINK)) {
      ev.preventDefault();
      ev.stopPropagation();
      const [name, label] = href.slice(FILE_LINK.length).split("/");
      if (ATTACHED.test(name)) downloadFile(this.hass, name, decodeURIComponent(label || name));
    } else if (href.startsWith("/config/") || href.startsWith(`${PANEL_PATH}?`)) {
      // Close the more-info dialog if the note is in one, then go.
      ev.preventDefault();
      ev.stopPropagation();
      this._fire("hass-more-info", { entityId: null });
      navigate(href);
    } else if (version) {
      this._showVersion(version);
    } else if (open) {
      this._fire("notes-vault-open", { path: open });
    } else if (action && this[`_${action}`]) {
      this[`_${action}`]();
    }
  }

  /**
   * The template menu, offered while the note is still a template: the first
   * keystroke makes it yours, and switching then would throw the text away.
   */
  _templateMenu() {
    const s = this._state;
    if (!s.session || !s.templates?.length || dirty(s.session)) return "";
    if (!customElements.get("ha-dropdown")) return "";
    const blank = t("Blank");
    const items = [...s.templates, BLANK]
      .map(
        (t) =>
          // A tick on the current one only: a checkbox on every item reads as
          // "pick several".
          `<ha-dropdown-item value="${escapeHtml(t)}"><ha-svg-icon slot="icon" ${t === s.templateName ? `path="${MDI_CHECK}"` : ""}></ha-svg-icon>${escapeHtml(t === BLANK ? blank : t)}</ha-dropdown-item>`,
      )
      .join("");
    return `<ha-dropdown class="template-menu" placement="top-start"><ha-button slot="trigger" size="s" appearance="plain" with-caret>${t("Template")}</ha-button>${items}</ha-dropdown>`;
  }

  /** Cut a long note short, and offer the rest, once it has rendered and been measured. */
  _clamp() {
    const box = this.shadowRoot.querySelector(".clamp");
    if (!box) return;
    const check = () => {
      const over = box.scrollHeight > box.clientHeight + 4;
      box.classList.toggle("clamped", over);
      const button = this.shadowRoot.querySelector('[data-action="showAll"]');
      if (button) button.hidden = !over;
      // A bar holding only that button goes with it.
      const bar = this.shadowRoot.querySelector("[data-only-show]");
      if (bar) bar.hidden = !over;
    };
    // ha-markdown renders asynchronously, and images change the height later.
    this._clampObserver = new ResizeObserver(check);
    this._clampObserver.observe(box.firstElementChild);
    check();
  }

  /** The whole note in Home Assistant's own dialog, a bottom sheet on a phone. */
  _showAll() {
    if (!customElements.get("ha-adaptive-dialog")) {
      navigate(panelHref(this._state.path));
      return;
    }
    const dialog = document.createElement("ha-adaptive-dialog");
    dialog.headerTitle = this._state.frontmatter?.name || this.getAttribute("heading") || t("Notes");
    const note = document.createElement("notes-vault-note");
    note.setAttribute("variant", "dialog");
    dialog.appendChild(note);
    let closed = false;
    const close = () => {
      if (closed) return;
      closed = true;
      window.removeEventListener("location-changed", close);
      dialog.open = false;
      setTimeout(() => dialog.remove(), 400);
    };
    // The dialog sits outside Home Assistant's tree, where the more-info dialog and
    // the panel listen. Their events are sent on from here, and the dialog closes.
    for (const type of ["hass-more-info", "notes-vault-open"]) {
      dialog.addEventListener(type, (ev) => {
        ev.stopPropagation();
        close();
        this._fire(type, ev.detail);
      });
    }
    dialog.addEventListener("notes-vault-changed", (ev) => {
      ev.stopPropagation();
      this._load();
    });
    // Only the dialog's own: the template menu inside the note fires wa-hide too.
    for (const type of ["wa-hide", "closed"]) {
      dialog.addEventListener(type, (ev) => ev.target === dialog && close());
    }
    window.addEventListener("location-changed", close);
    document.body.appendChild(dialog);
    note.hass = this.hass;
    note.setTarget(this._target);
    dialog.open = true;
  }

  _button(action, label, { appearance = "plain", variant, disabled = false } = {}) {
    return `<ha-button size="s" appearance="${appearance}" ${variant ? `variant="${variant}"` : ""} data-action="${action}" ${disabled ? "disabled" : ""}>${escapeHtml(t(label))}</ha-button>`;
  }

  /** The buttons at the top of the note: Edit while reading, the way out while editing. */
  _headActions() {
    const s = this._state;
    if (s.loading || !s.canEdit) return "";
    if (s.session) {
      if (this._autosaves) {
        return (
          `<span class="status">${escapeHtml(this._statusText())}</span>` +
          this._button("done", "Done", { appearance: "filled", disabled: s.finishing })
        );
      }
      return (
        this._button("cancel", s.confirmCancel ? "Discard changes" : "Cancel", { disabled: s.saving }) +
        this._button("save", s.saving ? "Saving…" : "Save", { appearance: "filled", disabled: s.saving })
      );
    }
    if (s.error) return "";
    if (s.past) return this._button("closeHistory", "Close history");
    const hasText = s.note || (this._variant === "panel" && s.template?.body);
    return this._button("edit", hasText ? "Edit" : "Add note");
  }

  /** Messages above the note: a failed tick, or a draft left behind. */
  _notices() {
    const s = this._state;
    let html = s.notice ? `<ha-alert alert-type="warning">${escapeHtml(s.notice)}</ha-alert>` : "";
    if (!s.loading && !s.session && !s.past && s.canEdit && drafts.has(this._noteKey)) {
      const button = (action, label) => `<ha-button slot="action" size="s" appearance="plain" data-action="${action}">${t(label)}</ha-button>`;
      html += `<ha-alert alert-type="info">${t("You have an unsaved draft of this note.")}${button("resume", "Resume")}${button("discard", s.confirmDiscard ? "Discard for good" : "Discard")}</ha-alert>`;
    }
    return html;
  }

  _render() {
    const s = this._state;
    const hadFocus = this._editor?.hasFocus;
    this._clampObserver?.disconnect();
    this._mdObserver?.disconnect();
    if (s.unavailable) {
      this.shadowRoot.innerHTML = "";
      return;
    }
    const variant = this._variant;
    const inPanel = variant === "panel";
    const session = s.session;
    const title = inPanel
      ? s.frontmatter?.name || fileName(s.path || this._target?.path) || t("Notes")
      : this.getAttribute("heading") || t("Notes");

    let body;
    if (s.loading) {
      // A note left with an upload still running is shown once that's in it.
      const waiting = uploads && inflight.has(this._targetKey) ? `<span class="empty">${t("A file is still being added to this note…")}</span>` : "";
      body = `<ha-spinner size="small"></ha-spinner>${waiting}`;
    } else if (session) {
      const form = s.plain ? `<ha-form></ha-form>` : "";
      if (form) loadElement("ha-form");
      const editor = s.plain ? "" : `<div class="editor-slot"></div>`;
      const choices = session.conflict ? this._conflictBody(session.conflict) : "";
      const reload = session.conflict && !choices ? `<ha-button slot="action" size="s" data-action="reload">${t("Load the new version")}</ha-button>` : "";
      const error = session.error
        ? `<ha-alert class="save-error" alert-type="${session.conflict ? "warning" : "error"}">${escapeHtml(session.error)}${reload}</ha-alert>`
        : "";
      body = `${error}${choices}${form}${editor}`;
    } else if (s.error) {
      body = `<ha-alert alert-type="error">${escapeHtml(s.error)}</ha-alert>`;
    } else if (s.past) {
      body = this._pastBody();
    } else if (s.note || (inPanel && s.template?.body)) {
      const clamp = variant === "card" || variant === "inline";
      body = clamp ? `<div class="clamp"><ha-markdown breaks></ha-markdown></div>` : `<ha-markdown breaks></ha-markdown>`;
    } else {
      body = `<span class="empty">${t("No notes yet.")}</span>`;
    }
    const showPath = s.path && (inPanel || session || s.note);
    const path = showPath ? `<span class="path">${escapeHtml(s.path)}</span>` : "";

    const extra = [];
    let onlyShowAll = false;
    const menu = s.past ? "" : this._templateMenu();
    if (s.past) {
      if (s.past.shown) {
        extra.push(this._button("versions", "All versions"));
        if (s.past.older && s.past.note !== undefined) {
          extra.push(s.past.whole ? this._button("showChanges", "Show changes") : this._button("showWhole", "Show whole note"));
        }
        if (!s.past.shown.current && s.past.note !== undefined) {
          extra.push(this._button("restore", "Restore this version", { appearance: "filled", disabled: s.past.restoring }));
        }
      }
    } else if (!s.loading && (!s.error || session) && s.canEdit) {
      if (inPanel && s.ha) {
        const label = { entity: "Show entity", device: "Go to device", area: "Go to area", integration: "Go to integration" }[s.ha.type];
        extra.push(this._button("openInHa", label));
      }
      // Notes on things have a logbook. The user's own can be about anything.
      if (!session && !drafts.has(this._noteKey) && (s.ha || !this._target.path) && s.path) extra.push(this._button("log", "Add log entry"));
      if (s.exists && !session && this._hasHistory) extra.push(this._button("history", "History"));
      // Generated notes are named after what they're about, so only the user's
      // own notes can be renamed.
      if (inPanel && s.exists && !s.ha) extra.push(this._button("rename", "Rename or move"));
      if (inPanel && s.exists && !s.ha) {
        extra.push(
          this._button("delete", s.confirmDelete ? "Delete for good" : "Delete", {
            variant: "danger",
            appearance: s.confirmDelete ? "filled" : "plain",
          }),
        );
      }
      if (menu) extra.push(menu);
    }
    // Shown once the note turns out not to fit (see _clamp), to whoever reads it.
    if (!s.loading && !s.error && !session && !s.past && (variant === "card" || variant === "inline")) {
      onlyShowAll = !extra.length;
      extra.push(this._button("showAll", "Show all").replace("<ha-button", "<ha-button hidden"));
    }
    const actions = extra.join("");
    const only = onlyShowAll ? " data-only-show hidden" : "";

    const head = this._headActions();
    const headActions = head ? `<span class="head-actions">${head}</span>` : "";
    const titled = (attrs) =>
      `<div ${attrs}><span class="title" role="heading" aria-level="2">${escapeHtml(title)}</span>${headActions}</div>`;

    const entry =
      s.logging && !session && !s.past
        ? `<div class="log-entry"><input type="text" maxlength="2000" aria-label="${t("Log entry")}" placeholder="${t("What was done? The date is added.")}">${this._button("addEntry", "Add", { appearance: "filled" })}</div>`
        : "";
    const content = `<div class="body">${this._notices()}${path}${body}${entry}</div>`;
    // On Home Assistant's own pages the cards around it are outlined whatever the
    // theme says; a dashboard card follows the theme like any other.
    const outlined = this.hasAttribute("outlined") ? " outlined" : "";
    const card = `
      <ha-card${outlined}>
        ${titled('class="card-header head"')}
        <div class="card-content">${content}</div>
        ${actions ? `<div class="card-actions"${only}>${actions}</div>` : ""}
      </ha-card>`;

    let backlinks = "";
    if (inPanel && !s.past && s.backlinks?.length) {
      backlinks = `
        <ha-card header="${t("Linked mentions")}">
          <div class="rows">${s.backlinks
              .map((b) =>
                row({
                  attrs: `data-open="${escapeHtml(b.path)}"`,
                  label: escapeHtml(b.name || fileName(b.path)),
                  sub: escapeHtml(b.snippet),
                }),
              )
              .join("")}</div>
        </ha-card>`;
    }

    const bottom = actions ? `<div class="actions"${only}>${actions}</div>` : "";
    if (variant === "inline") loadElement("ha-expansion-panel");
    const markup =
      variant === "dialog"
        ? `<div class="dialog-body">${headActions ? `<div class="head-row">${head}</div>` : ""}${content}${bottom}</div>`
        : variant === "inline"
        ? `<ha-expansion-panel outlined expanded header="${escapeHtml(title)}">
             ${titled('slot="header" class="head"')}
             <div class="panel-body">${content}${bottom}</div>
           </ha-expansion-panel>`
        : `${card}${backlinks}`;
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>${markup}<span class="live" role="status"></span>`;

    // In the expansion panel's header the buttons must not also fold the panel,
    // which listens for clicks and keys on everything slotted there.
    const inHeader = this.shadowRoot.querySelector("ha-expansion-panel .head-actions");
    if (inHeader) {
      inHeader.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._onClick(ev);
      });
      inHeader.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") ev.stopPropagation();
      });
    }

    const md = this.shadowRoot.querySelector("ha-markdown");
    if (md) this._renderMarkdown(md);

    if (session && !s.plain) this._mountEditor(hadFocus);
    this.shadowRoot
      .querySelector(".template-menu")
      ?.addEventListener("wa-select", (ev) => this._pickTemplate(ev.detail.item.value));

    const form = this.shadowRoot.querySelector("ha-form");
    if (form) {
      form.hass = this.hass;
      form.schema = [NOTE_FIELD];
      form.data = { note: session?.draft ?? "" };
      form.disabled = !!s.saving;
      form.computeLabel = () => "";
      form.computeHelper = (field) =>
        field.name === "note" ? t("Markdown. Link with [[light.kitchen]] or [[Device name]].") : "";
      form.addEventListener("value-changed", (ev) => {
        this._changed(ev.detail.value.note ?? "");
        form.data = { note: this._state.session?.draft ?? "" };
      });
    }
  }

  _renderMarkdown(md) {
    const s = this._state;
    const inPanel = this._variant === "panel";
    md.hass = this.hass;
    // The panel shows a note as it is on disk, so an untouched template shows too.
    // Read each time: ticking a task changes the note without redrawing.
    const { past } = s;
    const source = () => past?.note ?? (s.note || (inPanel ? s.template?.body : "") || "");
    const missing = new Set();
    const pictures = new Set();
    const content = () =>
      markBlocks(renderWikilinks(past ? source() : expandEmbeds(source(), s.embeds), past?.links ?? s.links, { drawBases: true, inPanel, canBrowse: s.canEdit, notePaths: s.canEdit ? this._notePaths : null, missing, pictures }));
    md.content = content();
    if (pictures.size) {
      Promise.allSettled([...pictures].map((name) => pictureUrl(this.hass, name))).then(() => {
        if (md.isConnected) md.content = content();
      });
    }
    // The note list tells a missing note from one the server didn't resolve.
    if (s.canEdit && source().includes("[[")) {
      this._noteOptions().then(() => {
        if (!md.isConnected) return;
        const next = content();
        if (next !== md.content) md.content = next;
      });
    }
    this._clamp();

    const options = {
      hass: this.hass,
      // The note as it is now: ticking changes it without redrawing.
      source: () => past?.note ?? s.note,
      path: s.path,
      missing,
      onTick: !past && s.canEdit && s.exists && s.note ? (index, checked) => this._tick(index, checked) : null,
      announce: (message) => {
        const live = this.shadowRoot.querySelector(".live");
        if (live) live.textContent = message;
      },
    };
    const run = () => {
      try {
        decorateMarkdown(md.shadowRoot, options);
      } catch (err) {
        console.warn("Notes Vault could not decorate a note", err);
      }
    };
    // ha-markdown renders in its own shadow root, later, and may render again.
    const watch = () => {
      if (!md.isConnected || !md.shadowRoot) return false;
      this._mdObserver?.disconnect();
      this._mdObserver = new MutationObserver(run);
      this._mdObserver.observe(md.shadowRoot, { childList: true, subtree: true });
      run();
      return true;
    };
    if (!watch()) {
      customElements
        .whenDefined("ha-markdown")
        .then(() => md.updateComplete)
        .then(watch);
    }
  }
}

if (!customElements.get("notes-vault-note")) {
  customElements.define("notes-vault-note", NotesVaultNote);
}

/* -- Notes panel ------------------------------------------------------------------ */

const PANEL_STYLE = `
  :host { display: block; height: 100%; }
  .layout {
    display: flex;
    /* Less the notch and the home bar, which the app bar already keeps clear of. */
    height: calc(100vh - var(--header-height, 56px) - var(--safe-area-inset-top, 0px) - var(--safe-area-inset-bottom, 0px));
  }
  .sidebar {
    width: 320px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    border-right: 1px solid var(--divider-color);
    background: var(--card-background-color);
  }
  .sidebar ha-input-search { margin: 8px; }
  .list { flex: 1; overflow-y: auto; }
  .main {
    flex: 1; min-width: 0; overflow-y: auto; box-sizing: border-box;
    --notes-vault-pad: 16px; padding: var(--notes-vault-pad);
  }
  :host([narrow]) .main { --notes-vault-pad: 8px; }
  @media (pointer: coarse) {
    ha-button { --ha-button-height: 40px; }
  }
  .main > * { max-width: 900px; margin: 0 auto; }
  :host([width="wide"]) .main > notes-vault-note { max-width: 1400px; }
  :host([width="full"]) .main > notes-vault-note { max-width: none; }
  /* A small screen is all note already. */
  :host([narrow]) .width { display: none; }
  :host([narrow]) .sidebar { width: 100%; border-right: none; }
  :host([narrow]) .layout.showing-note .sidebar, :host([narrow]) .layout:not(.showing-note) .main { display: none; }
  .folder { display: flex; }
  .folder .row { flex: 1; min-width: 0; }
  /* With one pane a tap on a folder only opens it in the tree. This is the way to its page. */
  .options { display: none; }
  :host([narrow]) .options {
    display: flex; flex: none; align-items: center; justify-content: center; width: 48px; padding: 0;
    border: none; background: none; cursor: pointer; color: var(--secondary-text-color);
  }
  .options:hover, .options:focus-visible { background: var(--secondary-background-color); outline: none; }
  .empty { color: var(--secondary-text-color); padding: 32px 16px; text-align: center; }
  .secondary { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); word-break: break-all; }
  .card-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .card-actions .spacer { flex: 1; }
  ha-alert { display: block; margin-top: 8px; }
  .rows { display: flex; flex-direction: column; padding: 4px 0; }
  .row {
    display: flex; align-items: center; gap: 16px; width: 100%; box-sizing: border-box;
    min-height: 48px; padding: 8px 16px; border: none; background: none; cursor: pointer;
    font: inherit; color: var(--primary-text-color); text-align: left;
  }
  .row:hover, .row:focus-visible { background: var(--secondary-background-color); outline: none; }
  .row.active { background: rgba(var(--rgb-primary-color), 0.12); color: var(--primary-color); }
  .row ha-icon, .row .icon { flex: none; color: var(--secondary-text-color); }
  .row .icon { width: 24px; height: 24px; fill: currentColor; }
  .row.active ha-icon, .row.active .icon { color: var(--primary-color); }
  .row .text { display: flex; flex-direction: column; min-width: 0; }
  .row .text > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row .sub { color: var(--secondary-text-color); font-size: var(--ha-font-size-s, 12px); }
  .main ha-card + ha-card { margin-top: 16px; }
  .row.gone { opacity: 0.6; cursor: default; }
  .row.drop { background: rgba(var(--rgb-primary-color), 0.2); outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .top-level { flex: none; border-top: 1px solid var(--divider-color); }
  .top-level[hidden] { display: none; }
`;

/** The vault itself in a folder picker, which ignores an option with an empty value. */
const TOP_LEVEL = "/";

/** A row that opens a note, in the views below. */
const noteRow = (item, sub) => row({ attrs: `data-file="${escapeHtml(item.path)}"`, icon: "mdi:file-document-outline", label: escapeHtml(item.name || fileName(item.path)), sub });

/** What the panel shows besides notes and folders, by its name in the address. */
const VIEWS = {
  recent: {
    title: "Recently changed",
    draw: (hass, { changes }) => {
      const rows = changes.map((change) => {
        const what = { added: "New", deleted: "Deleted", renamed: "Renamed" }[change.change];
        const sub = escapeHtml([formatTime(hass, change.time), sources(change.by), what && t(what)].filter(Boolean).join(" · "));
        return change.exists
          ? noteRow(change, sub)
          : `<div class="row gone">${rowIcon("mdi:file-document-outline")}<span class="text"><span>${escapeHtml(change.name || fileName(change.path))}</span><span class="sub">${sub}</span></span></div>`;
      });
      return `<ha-card header="${t("Recently changed")}">${rows.length ? `<div class="rows">${rows.join("")}</div>` : `<div class="card-content">${t("Nothing has changed since the log was started.")}</div>`}</ha-card>`;
    },
  },
  review: {
    title: "Needs care",
    draw: (hass, found) => {
      const parts = [
        ["outdated", "Not checked for a long time", (item) => t("As of {date}", { date: item.date })],
        ["broken_links", "Links that lead nowhere", (item) => `[[${item.link}]]`],
        ["removed_from_home_assistant", "No longer in Home Assistant", (item) => item.path],
        ["without_a_note", "Nothing written yet", (item) => item.path],
      ];
      const cards = parts
        .filter(([key]) => found[key].count)
        .map(([key, title, sub]) => {
          const { count, notes } = found[key];
          const more = count > notes.length ? `<div class="card-content">${t("and {count} more", { count: count - notes.length })}</div>` : "";
          return `<ha-card header="${t(title)} (${count})"><div class="rows">${notes.map((item) => noteRow(item, escapeHtml(sub(item)))).join("")}</div>${more}</ha-card>`;
        });
      return cards.join("") || `<ha-card header="${t("Needs care")}"><div class="card-content">${t("Everything is in order.")}</div></ha-card>`;
    },
  },
};

const parentOf = (path) => (path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "");
const baseName = (path) => path.split("/").pop();

/** Less room than this and the list and the note take turns, as they do on a phone. */
const TWO_PANES = 720;

/**
 * The Notes panel: the vault as a tree on the left, the note or folder on the right.
 * `?path=` opens a note, `?folder=` a folder.
 */
class NotesVaultPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._notes = [];
    this._folders = [];
    this._locked = new Set();
    this._query = "";
    this._results = null;
    this._form = null;
    try {
      this._expanded = new Set(JSON.parse(localStorage.getItem("notes-vault-expanded") || "[]"));
    } catch (err) {
      this._expanded = new Set();
    }
    this._onLocation = () => this._syncFromUrl();
    this._onSaved = () => this._hass && this._loadTree();
    // Home Assistant's `narrow` is about the window. Its sidebar can leave far less.
    this._resize = new ResizeObserver(([entry]) => {
      const { width } = entry.contentRect;
      if (!width || width < TWO_PANES === !!this._tight) return;
      this._tight = width < TWO_PANES;
      this._renderNav();
    });
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._init();
    for (const el of this.shadowRoot.querySelectorAll("ha-menu-button, notes-vault-note, ha-form")) el.hass = hass;
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this._renderNav();
  }

  set route(route) {
    this._route = route;
    if (this._hass) this._syncFromUrl();
  }

  set panel(panel) {
    this._panel = panel;
  }

  connectedCallback() {
    window.addEventListener("location-changed", this._onLocation);
    window.addEventListener("popstate", this._onLocation);
    window.addEventListener("notes-vault-tree", this._onSaved);
    loadElement("ha-top-app-bar-fixed");
    loadElement("ha-form");
    this._resize.observe(this);
  }

  disconnectedCallback() {
    window.removeEventListener("location-changed", this._onLocation);
    window.removeEventListener("popstate", this._onLocation);
    window.removeEventListener("notes-vault-tree", this._onSaved);
    this._resize.disconnect();
  }

  _init() {
    this.shadowRoot.innerHTML = `
      <style>${PANEL_STYLE}</style>
      <ha-top-app-bar-fixed>
        <span slot="navigationIcon" class="nav"></span>
        <div slot="title">${t("Notes")}</div>
        <ha-icon-button slot="actionItems" label="${t("Recently changed")}" data-view="recent">
          <ha-icon icon="mdi:history"></ha-icon>
        </ha-icon-button>
        <ha-icon-button slot="actionItems" label="${t("Needs care")}" data-view="review">
          <ha-icon icon="mdi:clipboard-check-outline"></ha-icon>
        </ha-icon-button>
        <ha-icon-button slot="actionItems" class="width" data-action="width">
          <ha-icon icon="mdi:arrow-expand-horizontal"></ha-icon>
        </ha-icon-button>
        <ha-icon-button slot="actionItems" label="${t("New folder")}" data-action="newFolder">
          <ha-icon icon="mdi:folder-plus-outline"></ha-icon>
        </ha-icon-button>
        <ha-icon-button slot="actionItems" label="${t("New note")}" data-action="newNote">
          <ha-icon icon="mdi:note-plus-outline"></ha-icon>
        </ha-icon-button>
        <div class="layout">
          <div class="sidebar">
            <ha-input-search appearance="outlined" placeholder="${t("Search notes")}" with-clear></ha-input-search>
            <div class="list"></div>
            <div class="row top-level" data-folder="" hidden>
              <ha-icon icon="mdi:folder-home-outline"></ha-icon><span class="text"><span>${t("Move to top level")}</span></span>
            </div>
          </div>
          <div class="main"></div>
        </div>
      </ha-top-app-bar-fixed>`;
    const search = this.shadowRoot.querySelector("ha-input-search");
    search.addEventListener("input", (ev) => this._onSearch(ev.target.value ?? search.value));
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this._initDrag(this.shadowRoot.querySelector(".sidebar"));
    this.shadowRoot.addEventListener("notes-vault-open", (ev) => {
      ev.stopPropagation();
      this._go({ path: ev.detail.path });
    });
    this.shadowRoot.addEventListener("notes-vault-rename", (ev) => {
      ev.stopPropagation();
      this._renameForm(ev.detail.path, false);
    });
    this.shadowRoot.addEventListener("notes-vault-changed", (ev) => {
      ev.stopPropagation();
      if (ev.detail.deleted) this._go({ folder: parentOf(ev.detail.path) || null });
      this._loadTree();
    });
    this._setWidth(readWidth());
    this._renderNav();
    this._loadTree();
    this._syncFromUrl();
  }

  _setWidth(width) {
    this.setAttribute("width", width);
    const button = this.shadowRoot.querySelector(".width");
    button.label = t("Note width: {width}", { width: t(width) });
    button.setAttribute("label", button.label);
  }

  // -- Navigation ----------------------------------------------------------------

  _selection() {
    const params = new URLSearchParams(location.search);
    return { path: params.get("path"), folder: params.get("folder"), view: VIEWS[params.get("view")] ? params.get("view") : null };
  }

  _syncFromUrl() {
    if (!location.pathname.startsWith(PANEL_PATH)) return;
    const { path, folder, view } = this._selection();
    if (path !== (this._path ?? null) || folder !== (this._folder ?? null) || view !== (this._view ?? null) || this._form) {
      this._show({ path, folder, view });
    }
  }

  /** Open a note or a folder, and put it in the URL. */
  _go({ path = null, folder = null, view = null }) {
    let url = PANEL_PATH;
    if (path) url = panelHref(path);
    else if (folder) url = `${PANEL_PATH}?folder=${encodeURIComponent(folder)}`;
    else if (view) url = `${PANEL_PATH}?view=${view}`;
    history.pushState(null, "", url);
    this._show({ path, folder, view });
  }

  _show({ path, folder, view }) {
    this._view = path || folder ? null : view || null;
    this._path = path || null;
    this._folder = path ? null : folder || null;
    this._form = null;
    this._confirmDelete = false;
    // Reveal the selection in the tree: open its parents, not the folder itself,
    // which the user toggles.
    const target = parentOf(path || folder || "");
    const parts = target ? target.split("/") : [];
    parts.forEach((_p, i) => this._expanded.add(parts.slice(0, i + 1).join("/")));
    this._renderMain();
    // Picking a note in a folder that's open moves the mark, nothing else.
    if (this._drawnOpen === this._openFolders()) this._markSelected();
    else this._renderList();
    this._renderNav();
  }

  _renderNav() {
    const onePane = !!(this._narrow || this._tight);
    this.toggleAttribute("narrow", onePane);
    const nav = this.shadowRoot.querySelector(".nav");
    if (!nav) return;
    this.shadowRoot.querySelector("ha-top-app-bar-fixed").narrow = !!this._narrow;
    const showBack = onePane && (this._path || this._folder || this._form || this._view);
    nav.innerHTML = showBack
      ? `<ha-icon-button label="${t("Back")}" data-action="back"><ha-icon icon="mdi:arrow-left"></ha-icon></ha-icon-button>`
      : `<ha-menu-button></ha-menu-button>`;
    const menu = nav.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
    this.shadowRoot.querySelector(".layout")?.classList.toggle("showing-note", !!showBack);
  }

  // -- Data ----------------------------------------------------------------------

  async _loadTree() {
    try {
      const result = await this._hass.callWS({ type: "notes_vault/tree" });
      // Every save asks for the list again, and hardly any changes it.
      const seen = JSON.stringify(result);
      if (seen === this._treeSeen && !this._treeError) return;
      this._treeSeen = seen;
      this._notes = result.notes;
      this._folders = result.folders;
      this._locked = new Set(result.locked);
      this._treeError = null;
    } catch (err) {
      this._notes = [];
      this._treeSeen = null;
      this._treeError = said(err);
    }
    this._indexTree();
    this._renderList();
    if (this._folder && !this._form) this._renderMain();
    // What was found may have gone or moved.
    if (this._query.trim()) this._onSearch(this._query);
  }

  /** Sort everything into its folder once, rather than for each folder drawn. */
  _indexTree() {
    const { compare } = new Intl.Collator();
    const folders = new Set(this._folders);
    this._names = new Map();
    this._files = new Map();
    for (const note of this._notes) {
      const parent = parentOf(note.path);
      if (note.name) this._names.set(note.path, note.name);
      if (!this._files.has(parent)) this._files.set(parent, []);
      this._files.get(parent).push(note);
      for (let f = parent; f && !folders.has(f); f = parentOf(f)) folders.add(f);
    }
    const label = (n) => n.name || fileName(n.path);
    for (const files of this._files.values()) files.sort((a, b) => compare(label(a), label(b)));
    this._sortedFolders = [...folders].sort(compare);
    this._subfolders = new Map();
    for (const folder of this._sortedFolders) {
      const parent = parentOf(folder);
      if (!this._subfolders.has(parent)) this._subfolders.set(parent, []);
      this._subfolders.get(parent).push(folder);
    }
  }

  _allFolders() {
    return this._sortedFolders || [];
  }

  _isLocked(folder) {
    return [...this._locked].some((l) => l === folder || l.startsWith(`${folder}/`));
  }

  // -- Main pane -----------------------------------------------------------------

  _renderMain() {
    const main = this.shadowRoot.querySelector(".main");
    if (!main) return;
    if (this._form) {
      this._renderForm(main);
      return;
    }
    if (this._folder) {
      this._renderFolder(main);
      return;
    }
    if (this._view) {
      this._renderView(main);
      return;
    }
    if (!this._path) {
      main.innerHTML = `<div class="empty">${t("Pick a note, or create one.")}</div>`;
      return;
    }
    let note = main.querySelector("notes-vault-note");
    if (!note) {
      main.innerHTML = "";
      note = document.createElement("notes-vault-note");
      note.setAttribute("variant", "panel");
      main.appendChild(note);
    }
    note.hass = this._hass;
    note.setTarget({ path: this._path });
  }

  /** What changed lately, or what needs care. Asked for each time it's opened. */
  async _renderView(main) {
    const view = this._view;
    const asked = (this._viewAsked = {});
    main.innerHTML = `<ha-card header="${t(VIEWS[view].title)}"><div class="card-content"><ha-spinner size="small"></ha-spinner></div></ha-card>`;
    let html;
    try {
      html = VIEWS[view].draw(this._hass, await this._hass.callWS({ type: `notes_vault/${view}` }));
    } catch (err) {
      html = `<ha-card header="${t(VIEWS[view].title)}"><div class="card-content"><ha-alert alert-type="error">${escapeHtml(said(err))}</ha-alert></div></ha-card>`;
    }
    if (this._viewAsked === asked && this._view === view && !this._form) main.innerHTML = html;
  }

  _renderFolder(main) {
    const folder = this._folder;
    const prefix = `${folder}/`;
    const notes = this._notes.filter((n) => n.path.startsWith(prefix)).length;
    const folders = this._allFolders().filter((f) => f.startsWith(prefix)).length;
    const locked = this._isLocked(folder);
    const empty = !notes && !folders;
    const count = [notes && t(notes === 1 ? "1 note" : "{count} notes", { count: notes }), folders && t(folders === 1 ? "1 folder" : "{count} folders", { count: folders })]
      .filter(Boolean)
      .join(", ");
    main.innerHTML = `
      <ha-card header="${escapeHtml(baseName(folder))}">
        <div class="card-content">
          <div class="secondary">${escapeHtml(folder)}</div>
          <p>${escapeHtml(count || t("Empty folder."))}</p>
          ${locked ? `<ha-alert alert-type="info">${t("Home Assistant writes the generated notes here. Change where they go in the integration's options.")}</ha-alert>` : ""}
          ${!locked && !empty && this._confirmDelete ? `<ha-alert alert-type="warning">${t("Only empty folders can be deleted here. Move or delete what's inside first.")}</ha-alert>` : ""}
        </div>
        <div class="card-actions">
          <ha-button size="s" appearance="plain" data-action="newNote">${t("New note here")}</ha-button>
          <ha-button size="s" appearance="plain" data-action="newFolder">${t("New folder here")}</ha-button>
          <span class="spacer"></span>
          ${locked ? "" : `<ha-button size="s" appearance="plain" data-action="renameFolder">${t("Rename or move")}</ha-button>`}
          ${locked ? "" : `<ha-button size="s" appearance="${this._confirmDelete && empty ? "filled" : "plain"}" variant="danger" data-action="deleteFolder">${t(this._confirmDelete && empty ? "Delete for good" : "Delete")}</ha-button>`}
        </div>
      </ha-card>`;
  }

  /** One form for new notes, new folders and renames. */
  _renderForm(main) {
    const f = this._form;
    main.innerHTML = `
      <ha-card header="${escapeHtml(t(f.title))}">
        <div class="card-content">
          <ha-form></ha-form>
          ${f.error ? `<ha-alert alert-type="error">${escapeHtml(f.error)}</ha-alert>` : ""}
        </div>
        <div class="card-actions">
          <span class="spacer"></span>
          <ha-button size="s" appearance="plain" data-action="cancelForm">${t("Cancel")}</ha-button>
          <ha-button size="s" appearance="filled" data-action="submitForm">${escapeHtml(t(f.submit))}</ha-button>
        </div>
      </ha-card>`;
    const form = main.querySelector("ha-form");
    const folders = this._allFolders().filter((x) => !f.excludeFolder || (x !== f.excludeFolder && !x.startsWith(`${f.excludeFolder}/`)));
    form.hass = this._hass;
    form.schema = [
      { name: "name", required: true, selector: { text: {} } },
      {
        name: "folder",
        selector: {
          select: {
            mode: "dropdown",
            custom_value: true,
            options: [{ value: TOP_LEVEL, label: t("Top level") }, ...folders.map((x) => ({ value: x, label: x }))],
          },
        },
      },
    ];
    form.data = f.data;
    form.computeLabel = (field) => t({ name: "Name", folder: "Folder" }[field.name]);
    form.addEventListener("value-changed", (ev) => {
      f.data = ev.detail.value;
      form.data = f.data;
    });
    form.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") this._submitForm();
    });
    // ha-form renders its fields asynchronously; focus the name once they exist.
    form.updateComplete?.then(() =>
      setTimeout(() => {
        const field = form.shadowRoot?.querySelector("ha-selector")?.shadowRoot?.querySelector("*");
        (field?.focus ? field : form).focus?.();
      }, 150),
    );
  }

  _openForm(form) {
    form.data.folder ||= TOP_LEVEL;
    this._form = form;
    this._renderMain();
    this._renderNav();
  }

  _currentFolder() {
    if (this._folder) return this._folder;
    if (this._path) return parentOf(this._path);
    return "";
  }

  _renameForm(path, isFolder) {
    this._openForm({
      title: isFolder ? "Rename or move folder" : "Rename or move note",
      submit: "Save",
      data: { name: isFolder ? baseName(path) : baseName(path).replace(/\.md$/, ""), folder: parentOf(path) },
      excludeFolder: isFolder ? path : null,
      run: async ({ name, folder }) => {
        checkUploads();
        await Promise.allSettled([...inflight.values()]);
        const to = [folder, isFolder ? name : `${name.replace(/\.md$/, "")}.md`].filter(Boolean).join("/");
        const here = isFolder ? { folder: path } : { path };
        if (to === path) {
          this._go(here);
          return;
        }
        if ([...drafts.keys()].some((key) => key === path || key.startsWith(`${path}/`))) {
          throw new Error("There are changes that aren't saved. Open the note to sort them out first.");
        }
        const result = await this._hass.callWS({ type: "notes_vault/move", path, to });
        await this._loadTree();
        this._go(isFolder ? { folder: result.path } : { path: result.path });
      },
    });
  }

  async _submitForm() {
    const f = this._form;
    const name = (f.data.name || "").trim();
    if (!name) return;
    try {
      const folder = (f.data.folder || "").replace(/^\/+|\/+$/g, "");
      await f.run({ ...f.data, name, folder });
    } catch (err) {
      f.error = said(err);
      this._renderMain();
    }
  }

  // -- Search --------------------------------------------------------------------

  _onSearch(value) {
    this._query = value || "";
    clearTimeout(this._searchTimer);
    if (!this._query.trim()) {
      this._results = null;
      this._renderList();
      return;
    }
    this._searchTimer = setTimeout(async () => {
      const query = this._query;
      const result = await this._hass.callWS({ type: "notes_vault/search", query });
      if (query === this._query) {
        this._results = result.results;
        this._renderList();
      }
    }, 250);
  }

  // -- Clicks --------------------------------------------------------------------

  async _onClick(ev) {
    const path = ev.composedPath();
    const action = path.find((el) => el.dataset?.action)?.dataset.action;
    const folder = path.find((el) => el.hasAttribute?.("data-folder"))?.dataset.folder;
    const file = path.find((el) => el.hasAttribute?.("data-file"))?.dataset.file;
    const options = path.find((el) => el.hasAttribute?.("data-options"))?.dataset.options;
    const view = path.find((el) => el.hasAttribute?.("data-view"))?.dataset.view;
    if (view) {
      this._go({ view });
    } else if (action === "width") {
      const width = WIDTHS[(WIDTHS.indexOf(this.getAttribute("width")) + 1) % WIDTHS.length];
      saveWidth(width);
      this._setWidth(width);
      // On a window with no room to spare nothing else would show for it.
      toast(t("Note width: {width}", { width: t(width) }));
    } else if (action === "newNote") {
      this._openForm({
        title: "New note",
        submit: "Create",
        data: { name: "", folder: this._currentFolder() },
        run: async ({ name, folder: parent }) => {
          const target = [parent, `${name.replace(/\.md$/, "")}.md`].filter(Boolean).join("/");
          this._go({ path: target });
        },
      });
    } else if (action === "newFolder") {
      this._openForm({
        title: "New folder",
        submit: "Create",
        data: { name: "", folder: this._currentFolder() },
        run: async ({ name, folder: parent }) => {
          const result = await this._hass.callWS({
            type: "notes_vault/mkdir",
            path: [parent, name].filter(Boolean).join("/"),
          });
          await this._loadTree();
          this._go({ folder: result.path });
        },
      });
    } else if (action === "renameFolder") {
      this._renameForm(this._folder, true);
    } else if (action === "deleteFolder") {
      if (!this._confirmDelete) {
        this._confirmDelete = true;
        this._renderMain();
        return;
      }
      const folder = this._folder;
      const prefix = `${folder}/`;
      if (this._notes.some((n) => n.path.startsWith(prefix)) || this._allFolders().some((f) => f.startsWith(prefix))) return;
      await this._hass.callWS({ type: "notes_vault/delete", path: folder });
      this._confirmDelete = false;
      await this._loadTree();
      this._go({ folder: parentOf(folder) || null });
    } else if (action === "submitForm") {
      this._submitForm();
    } else if (action === "cancelForm") {
      this._form = null;
      this._renderMain();
      this._renderNav();
    } else if (action === "back") {
      this._go({});
    } else if (options) {
      this._go({ folder: options });
    } else if (folder !== undefined) {
      if (this._expanded.has(folder)) this._expanded.delete(folder);
      else this._expanded.add(folder);
      this._saveExpanded();
      // With one pane its page would cover what was just opened.
      if (this.hasAttribute("narrow")) this._renderList();
      else this._go({ folder });
    } else if (file) {
      this._go({ path: file });
    }
  }

  _saveExpanded() {
    try {
      localStorage.setItem("notes-vault-expanded", JSON.stringify([...this._expanded]));
    } catch (err) {
      // Private mode: the tree just won't remember.
    }
  }

  // -- Dragging ------------------------------------------------------------------

  /** Notes and folders in the tree drag onto another folder, or onto the top level. */
  _initDrag(sidebar) {
    const topLevel = sidebar.querySelector(".top-level");
    const mark = (el) => {
      for (const old of sidebar.querySelectorAll(".drop")) if (old !== el) old.classList.remove("drop");
      el?.classList.add("drop");
    };
    const targetOf = (ev) => {
      const el = this._drag && ev.target.closest("[data-folder]");
      return el && this._canMove(this._drag, el.dataset.folder) ? el : null;
    };
    sidebar.addEventListener("keydown", (ev) => {
      if ((ev.key !== "Enter" && ev.key !== " ") || !ev.target.matches("div.row[role=button]")) return;
      ev.preventDefault();
      if (!ev.repeat) ev.target.click();
    });
    sidebar.addEventListener("dragstart", (ev) => {
      const el = ev.target.closest?.("[draggable=true]");
      if (!el) return;
      const { file, folder } = el.dataset;
      this._drag = { path: file ?? folder, isFolder: file === undefined };
      ev.dataTransfer.effectAllowed = "move";
      // A type of its own, so nothing is pasted where text can be dropped.
      ev.dataTransfer.setData("application/x-notes-vault", this._drag.path);
      // Not at once: Chrome gives up on a drag when the page changes as it starts.
      setTimeout(() => {
        topLevel.hidden = !this._drag || !parentOf(this._drag.path);
      });
    });
    sidebar.addEventListener("dragover", (ev) => {
      const el = targetOf(ev);
      mark(el);
      if (!el) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = "move";
    });
    sidebar.addEventListener("dragleave", (ev) => {
      // By position: moving between two rows fires this too, not always saying where to.
      const box = sidebar.getBoundingClientRect();
      const inside = ev.clientX > box.left && ev.clientX < box.right && ev.clientY > box.top && ev.clientY < box.bottom;
      if (!inside) mark(null);
    });
    sidebar.addEventListener("drop", (ev) => {
      const el = targetOf(ev);
      if (!el) return;
      ev.preventDefault();
      this._moveTo(this._drag, el.dataset.folder);
    });
    sidebar.addEventListener("dragend", () => {
      this._drag = null;
      topLevel.hidden = true;
      mark(null);
      this._renderList();
    });
  }

  _canMove({ path, isFolder }, folder) {
    if (parentOf(path) === folder) return false;
    return !isFolder || (folder !== path && !folder.startsWith(`${path}/`));
  }

  async _moveTo({ path, isFolder }, folder) {
    const to = [folder, baseName(path)].filter(Boolean).join("/");
    /** Where something is after the move, or null if it isn't part of it. */
    const moved = (p) => {
      if (p === path) return to;
      return isFolder && p?.startsWith(`${path}/`) ? to + p.slice(path.length) : null;
    };
    try {
      checkUploads();
    } catch (err) {
      toast(t("Not moved: {error}", { error: said(err) }));
      return;
    }
    const note = moved(this._path) && this.shadowRoot.querySelector(".main notes-vault-note");
    // Nothing typed or ticked in it until it's open from its new place.
    if (note) note.inert = true;
    try {
      // A save still to come would write a note back where it was: the open one's, or
      // that of one just left, whose pictures may still be uploading.
      const settled = !note || (await note.settle());
      await Promise.allSettled([...inflight.values()]);
      if (!settled || [...drafts.keys()].some(moved)) {
        toast("Not moved: there are changes that aren't saved. Open the note to sort them out first.");
        return;
      }
      await this._hass.callWS({ type: "notes_vault/move", path, to });
      this._expanded = new Set([...this._expanded].map((f) => moved(f) ?? f));
      if (folder) this._expanded.add(folder);
      this._saveExpanded();
      toast(folder ? t("Moved to {folder}", { folder }) : t("Moved to the top level"));
      const openPath = moved(this._path);
      const openFolder = moved(this._folder);
      await this._loadTree();
      if (openPath && moved(this._path) === openPath) this._go({ path: openPath });
      else if (openFolder && moved(this._folder) === openFolder) this._go({ folder: openFolder });
    } catch (err) {
      toast(t("Not moved: {error}", { error: said(err) }));
    } finally {
      if (note) note.inert = false;
    }
  }

  // -- Tree ----------------------------------------------------------------------

  _renderList() {
    const list = this.shadowRoot.querySelector(".list");
    // Not under a drag, which ends without a word if its row goes. Drawn after it.
    if (!list || this._drag) return;
    this._drawnOpen = this._openFolders();
    if (this._treeError) {
      list.innerHTML = `<ha-alert alert-type="error">${escapeHtml(this._treeError)}</ha-alert>`;
      return;
    }
    if (this._results) {
      list.innerHTML = this._results.length
        ? `<div class="rows">${this._results
            .map((r) =>
              row({
                attrs: `data-file="${escapeHtml(r.path)}"`,
                icon: "mdi:file-document-outline",
                label: escapeHtml(this._displayName(r.path)),
                sub: escapeHtml(r.snippet || r.path),
                active: r.path === this._path,
              }),
            )
            .join("")}</div>`
        : `<div class="empty">${t("No notes match.")}</div>`;
      return;
    }
    list.innerHTML = `<div class="rows">${this._treeRows("", 0).join("")}</div>`;
  }

  _openFolders() {
    return [...this._expanded].sort().join("\n");
  }

  /** Show which row is the one that's open. */
  _markSelected() {
    for (const el of this.shadowRoot.querySelectorAll(".list .row")) {
      const { file, folder } = el.dataset;
      el.classList.toggle("active", file !== undefined ? file === this._path : folder === this._folder);
    }
  }

  _displayName(path) {
    return this._names?.get(path) || fileName(path);
  }

  /** Rows for one folder level: subfolders first, then notes, sorted by name. */
  _treeRows(folder, depth) {
    const folders = this._subfolders?.get(folder) || [];
    const files = this._files?.get(folder) || [];
    const rows = [];
    // By mouse only: on a touch screen a long press would start a drag.
    const mouse = window.matchMedia("(pointer: fine)").matches;
    for (const full of folders) {
      const open = this._expanded.has(full);
      const name = escapeHtml(baseName(full));
      const button = row({
        attrs: `data-folder="${escapeHtml(full)}" aria-expanded="${open}"`,
        icon: open ? "mdi:folder-open-outline" : "mdi:folder-outline",
        label: name,
        active: full === this._folder,
        indent: depth,
        drag: mouse && !this._isLocked(full),
      });
      rows.push(`
        <div class="folder">${button}
          <button type="button" class="options" data-options="${escapeHtml(full)}" aria-label="${t("Options for {name}", { name })}">
            <ha-icon icon="mdi:dots-vertical"></ha-icon>
          </button>
        </div>`);
      if (open) rows.push(...this._treeRows(full, depth + 1));
    }
    const label = (n) => n.name || fileName(n.path);
    for (const note of files) {
      rows.push(
        row({
          attrs: `data-file="${escapeHtml(note.path)}"`,
          icon: "mdi:file-document-outline",
          label: escapeHtml(label(note)),
          active: note.path === this._path,
          indent: depth,
          // Generated notes have a name of their own, and a place that goes with it.
          drag: mouse && !note.name,
        }),
      );
    }
    return rows;
  }
}

if (!customElements.get("notes-vault-panel")) {
  customElements.define("notes-vault-panel", NotesVaultPanel);
}

/* -- Dashboard card ------------------------------------------------------------- */

class NotesVaultCard extends HTMLElement {
  setConfig(config) {
    const keys = ["entity", "device_id", "area_id"].filter((k) => config[k]);
    if (keys.length !== 1) {
      throw new Error("Set exactly one of entity, device_id or area_id");
    }
    this._config = config;
    if (!this._note) {
      this._note = document.createElement("notes-vault-note");
      this._note.setAttribute("variant", "card");
      this.appendChild(this._note);
    }
    this._note.setAttribute("heading", config.title || t("Notes"));
    this._note.setTarget(
      config.entity ? { entity_id: config.entity } : config.device_id ? { device_id: config.device_id } : { area_id: config.area_id },
    );
  }

  set hass(hass) {
    if (this._note) this._note.hass = hass;
  }

  getCardSize() {
    return 3;
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states)[0];
    return { entity };
  }
}

if (!customElements.get("notes-vault-card")) {
  customElements.define("notes-vault-card", NotesVaultCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "notes-vault-card",
    name: "Notes Vault",
    description: "Shows and edits the note of an entity, device or area.",
  });
}

/* -- Injection into the Home Assistant UI --------------------------------------- */

/** Breadth-first search through shadow roots, bounded so a miss stays cheap. */
const deepFind = (root, selector, maxNodes = 4000) => {
  const queue = [root];
  let seen = 0;
  while (queue.length && seen < maxNodes) {
    const node = queue.shift();
    const scope = node.shadowRoot || node;
    const hit = scope.querySelector?.(selector);
    if (hit) return hit;
    for (const child of scope.querySelectorAll?.("*") || []) {
      seen += 1;
      if (child.shadowRoot) queue.push(child.shadowRoot.host === child ? child : child.shadowRoot);
    }
  }
  return null;
};

const ensureNote = (container, before, target, variant, style) => {
  let note = container.querySelector(":scope > notes-vault-note");
  if (!note) {
    note = document.createElement("notes-vault-note");
    note.setAttribute("variant", variant);
    if (variant === "card") note.setAttribute("outlined", "");
    if (style) note.setAttribute("style", style);
    if (before) container.insertBefore(note, before);
    else container.appendChild(note);
  }
  note.hass = getHass();
  note.setTarget(target);
};

/** The entity and the page that last got their notes. */
const shownFor = { entity: null, page: null };

const injectMoreInfo = (ha) => {
  const dialog = ha.shadowRoot?.querySelector("ha-more-info-dialog");
  const info = dialog?.shadowRoot?.querySelector("ha-more-info-info");
  const content = info?.shadowRoot?.querySelector("div.content");
  if (!content || !info.entityId) return;
  ensureNote(content, null, { entity_id: info.entityId }, "inline");
  shownFor.entity = info.entityId;
};

/** The entity of an automation or scene, found by the config ID in the editor URL. */
const entityByConfigId = (hass, domain, id) =>
  Object.values(hass.states).find((s) => s.entity_id.startsWith(`${domain}.`) && s.attributes.id === id)
    ?.entity_id;

/** Line the notes up with the editors' own cards. */
const EDITOR_STYLE = "margin: 8px 8px 24px";

/**
 * Pages that get a notes section. `target` turns the URL into the object the note
 * is about, `place` finds where the section goes: a container and the element to
 * insert before (null appends).
 */
const PAGES = [
  {
    path: /^\/config\/devices\/device\/([^/]+)/,
    tag: "ha-config-device-page",
    variant: "card",
    target: (id) => ({ device_id: id }),
    // Right below the device's own info card.
    place: (root) => {
      const column = root.querySelector(".column");
      return column && [column, column.querySelector(":scope > ha-device-info-card")?.nextElementSibling];
    },
  },
  {
    path: /^\/config\/areas\/area\/([^/]+)/,
    tag: "ha-config-area-page",
    variant: "card",
    target: (id) => ({ area_id: id }),
    // At the top of the first column.
    place: (root) => {
      const column = root.querySelector(".column");
      return column && [column, column.querySelector(":scope > ha-card")];
    },
  },
  {
    path: /^\/config\/automation\/edit\/([^/]+)/,
    tag: "ha-automation-editor",
    variant: "inline",
    style: EDITOR_STYLE,
    target: (id, hass) => {
      const entityId = entityByConfigId(hass, "automation", id);
      return entityId && { entity_id: entityId };
    },
    // Below the triggers, conditions and actions.
    place: (root) => {
      const editor = root.querySelector("manual-automation-editor, blueprint-automation-editor");
      return editor && [editor.parentElement, null];
    },
  },
  {
    path: /^\/config\/script\/edit\/([^/]+)/,
    tag: "ha-script-editor",
    variant: "inline",
    style: EDITOR_STYLE,
    target: (id, hass) => (hass.states[`script.${id}`] ? { entity_id: `script.${id}` } : null),
    place: (root) => {
      const editor = root.querySelector("manual-script-editor, blueprint-script-editor");
      return editor && [editor.parentElement, null];
    },
  },
  {
    path: /^\/config\/scene\/edit\/([^/]+)/,
    tag: "ha-scene-editor",
    variant: "inline",
    style: EDITOR_STYLE,
    target: (id, hass) => {
      const entityId = entityByConfigId(hass, "scene", id);
      return entityId && { entity_id: entityId };
    },
    // After the last section of the scene editor.
    place: (root) => {
      const sections = root.querySelectorAll("ha-config-section");
      const last = sections[sections.length - 1];
      return last && [last.parentElement, null];
    },
  },
];

let pageCache = { path: null, page: null };

const injectPage = (ha) => {
  const path = location.pathname;
  let match = null;
  const spec = PAGES.find((p) => (match = path.match(p.path)));
  if (!spec) {
    pageCache = { path: null, page: null };
    return;
  }
  const target = spec.target(decodeURIComponent(match[1]), ha.hass);
  if (!target) return;
  let page = pageCache.path === path && pageCache.page?.isConnected ? pageCache.page : null;
  if (!page) {
    page = deepFind(ha, spec.tag);
    pageCache = { path, page };
  }
  const spot = page?.shadowRoot && spec.place(page.shadowRoot);
  if (!spot) return;
  ensureNote(spot[0], spot[1] || null, target, spec.variant, spec.style);
  shownFor.page = path;
};

const tick = () => {
  const ha = document.querySelector("home-assistant");
  if (!ha?.hass) return;
  try {
    injectMoreInfo(ha);
    injectPage(ha);
  } catch (err) {
    // Log once: a frontend change must not turn into an error every tick.
    if (!window.__notesVaultWarned) {
      window.__notesVaultWarned = true;
      console.warn("Notes Vault could not attach to this page", err);
    }
  }
};

/**
 * Home Assistant says when a dialog or page is about to open, but not when it's drawn.
 * So look often for a moment, until the notes are in it. The slow check stays for
 * whatever this misses.
 */
let rush;
const hurry = (every, done) => {
  clearInterval(rush);
  const until = Date.now() + 4000;
  rush = setInterval(() => {
    tick();
    if (done() || Date.now() > until) clearInterval(rush);
  }, every);
};

const onMoreInfo = (ev) => {
  const entity = ev.detail?.entityId;
  if (!entity) return;
  askEarly(getHass(), { entity_id: entity });
  shownFor.entity = null;
  hurry(40, () => shownFor.entity === entity);
};

const onNavigate = () => {
  const path = location.pathname;
  let match = null;
  const spec = PAGES.find((p) => (match = path.match(p.path)));
  const hass = getHass();
  if (!spec || !hass) return;
  const target = spec.target(decodeURIComponent(match[1]), hass);
  if (target) askEarly(hass, target);
  shownFor.page = null;
  // Looking for a page goes through much of what's on screen, so less often.
  hurry(120, () => shownFor.page === path);
};

if (!window.__notesVaultStarted) {
  window.__notesVaultStarted = true;
  setInterval(tick, POLL_MS);
  window.addEventListener("hass-more-info", onMoreInfo);
  window.addEventListener("location-changed", onNavigate);
  window.addEventListener("popstate", onNavigate);
  console.info(`%c NOTES-VAULT %c ${VERSION} `, "background:#7c3aed;color:#fff;border-radius:3px 0 0 3px", "background:#ddd;color:#333;border-radius:0 3px 3px 0");
}
