const DEFAULT_API_URL =
  window.location.protocol === "http:" || window.location.protocol === "https:"
    ? window.location.port === "5500"
      ? "http://127.0.0.1:8000"
      : window.location.origin
    : "http://127.0.0.1:8000";
const DATABASE_NAME = "folio-ats-local";
const DATABASE_VERSION = 1;
const USERS_STORAGE_KEY = "folio-ats-users";
const ACTIVE_USER_KEY = "folio-ats-active-user";
const LEGACY_PROFILE_KEY = "master";

const elements = {
  analysisForm: document.querySelector("#analysis-form"),
  profileCard: document.querySelector(".profile-card"),
  apiBaseUrl: document.querySelector("#api-base-url"),
  checkApiButton: document.querySelector("#check-api-button"),
  connectionDot: document.querySelector("#connection-dot"),
  connectionLabel: document.querySelector("#connection-label"),
  profileFile: document.querySelector("#profile-file"),
  profileJson: document.querySelector("#profile-json"),
  profileState: document.querySelector("#profile-state"),
  profileUserSelect: document.querySelector("#profile-user-select"),
  addProfileUser: document.querySelector("#add-profile-user"),
  cvDocxFile: document.querySelector("#cv-docx-file"),
  cvImportState: document.querySelector("#cv-import-state"),
  cvImportReview: document.querySelector("#cv-import-review"),
  cvImportUnclassified: document.querySelector("#cv-import-unclassified"),
  jobDocxFile: document.querySelector("#job-docx-file"),
  jobImportState: document.querySelector("#job-import-state"),
  profileHeadline: document.querySelector("#profile-headline"),
  profileSummary: document.querySelector("#profile-summary"),
  profileSkills: document.querySelector("#profile-skills"),
  experiencesList: document.querySelector("#experiences-list"),
  educationList: document.querySelector("#education-list"),
  certificationsList: document.querySelector("#certifications-list"),
  languagesList: document.querySelector("#languages-list"),
  additionalList: document.querySelector("#additional-list"),
  saveProfileButton: document.querySelector("#save-profile-button"),
  clearProfileButton: document.querySelector("#clear-profile-button"),
  applyProfileJsonButton: document.querySelector("#apply-profile-json"),
  downloadProfileJsonButton: document.querySelector("#download-profile-json"),
  jobTitle: document.querySelector("#job-title"),
  companyName: document.querySelector("#company-name"),
  jobDescription: document.querySelector("#job-description"),
  descriptionCount: document.querySelector("#description-count"),
  requiredSkills: document.querySelector("#required-skills"),
  analyzeButton: document.querySelector("#analyze-button"),
  loadingPanel: document.querySelector("#loading-panel"),
  loadingTitle: document.querySelector("#loading-title"),
  loadingMessage: document.querySelector("#loading-message"),
  alertMessage: document.querySelector("#alert-message"),
  resultsStale: document.querySelector("#results-stale"),
  resultsSection: document.querySelector("#results-section"),
  resultJobLabel: document.querySelector("#result-job-label"),
  scoreRing: document.querySelector("#score-ring"),
  scoreValue: document.querySelector("#score-value"),
  matchedCount: document.querySelector("#matched-count"),
  missingCount: document.querySelector("#missing-count"),
  matchedKeywords: document.querySelector("#matched-keywords"),
  missingKeywords: document.querySelector("#missing-keywords"),
  summaryText: document.querySelector("#summary-text"),
  summarySource: document.querySelector("#summary-source"),
  summarySourceLabel: document.querySelector("#summary-source-label"),
  summaryEmpty: document.querySelector("#summary-empty"),
  achievementList: document.querySelector("#achievement-list"),
  achievementsEmpty: document.querySelector("#achievements-empty"),
  selectedCount: document.querySelector("#selected-count"),
  adaptedJson: document.querySelector("#adapted-json"),
  exportButton: document.querySelector("#export-button"),
  fullName: document.querySelector("#full-name"),
  email: document.querySelector("#email"),
  phone: document.querySelector("#phone"),
  location: document.querySelector("#location"),
  linkedin: document.querySelector("#linkedin"),
  portfolio: document.querySelector("#portfolio"),
  github: document.querySelector("#github"),
  saveExportHistory: document.querySelector("#save-export-history"),
  historySection: document.querySelector("#history-section"),
  historyList: document.querySelector("#history-list"),
  historyEmpty: document.querySelector("#history-empty"),
  clearHistoryButton: document.querySelector("#clear-history-button"),
};

const state = {
  profile: null,
  adaptedMaster: null,
  result: null,
  entrySequence: 0,
  otros: [],
};

function createId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

const TOP_LEVEL_KEYS = [
  "datos_personales",
  "resumen",
  "experiencia",
  "educacion",
  "habilidades",
  "idiomas",
  "certificaciones",
  "secciones_adicionales",
];
const PERSONAL_FIELDS = [
  "nombre_completo",
  "titular",
  "email",
  "telefono",
  "ubicacion",
  "linkedin",
  "github",
  "portafolio",
];
const PERSONAL_KEYS = new Set([...PERSONAL_FIELDS, "otros"]);
const ENTRY_FIELDS = {
  experiencia: {
    id: "id",
    strings: [
      "puesto",
      "empresa",
      "ubicacion",
      "fecha_inicio",
      "fecha_fin",
    ],
    booleans: ["actual"],
    lists: ["logros", "tecnologias"],
  },
  educacion: {
    id: "id",
    strings: ["institucion", "titulo", "area", "fecha_inicio", "fecha_fin"],
    booleans: [],
    lists: ["detalles"],
  },
  certificaciones: {
    id: "id",
    strings: ["nombre", "emisor", "fecha"],
    booleans: [],
    lists: ["detalles"],
  },
  idiomas: {
    id: null,
    strings: ["idioma", "nivel"],
    booleans: [],
    lists: [],
  },
  secciones_adicionales: {
    id: "id",
    strings: ["titulo"],
    booleans: [],
    lists: ["contenido"],
  },
};

const entryDefinitions = {
  experiencia: {
    label: "Experiencia",
    list: elements.experiencesList,
    key: "experiencia",
    addButton: document.querySelector("#add-experience"),
    fields: [
      { name: "puesto", label: "Puesto" },
      { name: "empresa", label: "Empresa" },
      { name: "ubicacion", label: "Ubicación" },
      { name: "fecha_inicio", label: "Fecha de inicio", placeholder: "Ej. ene 2021" },
      { name: "fecha_fin", label: "Fecha de término", placeholder: "Ej. dic 2023" },
      { name: "tecnologias", label: "Tecnologías", placeholder: "Python, SQL" },
      {
        name: "logros",
        label: "Logros y responsabilidades (uno por línea)",
        multiline: true,
        fullWidth: true,
      },
    ],
  },
  educacion: {
    label: "Educación",
    list: elements.educationList,
    key: "educacion",
    addButton: document.querySelector("#add-education"),
    fields: [
      { name: "institucion", label: "Institución" },
      { name: "titulo", label: "Título" },
      { name: "area", label: "Área de estudio" },
      { name: "fecha_inicio", label: "Fecha de inicio" },
      { name: "fecha_fin", label: "Fecha de término" },
      {
        name: "detalles",
        label: "Detalles (uno por línea)",
        multiline: true,
        fullWidth: true,
      },
    ],
  },
  certificaciones: {
    label: "Certificación",
    list: elements.certificationsList,
    key: "certificaciones",
    addButton: document.querySelector("#add-certification"),
    fields: [
      { name: "nombre", label: "Nombre" },
      { name: "emisor", label: "Emisor" },
      { name: "fecha", label: "Fecha" },
      {
        name: "detalles",
        label: "Detalles (uno por línea)",
        multiline: true,
        fullWidth: true,
      },
    ],
  },
  idiomas: {
    label: "Idioma",
    list: elements.languagesList,
    key: "idiomas",
    addButton: document.querySelector("#add-language"),
    fields: [
      { name: "idioma", label: "Idioma" },
      { name: "nivel", label: "Nivel", placeholder: "Ej. Intermedio B2" },
    ],
  },
  secciones_adicionales: {
    label: "Sección adicional",
    list: elements.additionalList,
    key: "secciones_adicionales",
    addButton: document.querySelector("#add-additional"),
    fields: [
      { name: "titulo", label: "Título de la sección", placeholder: "Ej. Proyectos" },
      {
        name: "contenido",
        label: "Contenido (una línea por elemento)",
        multiline: true,
        fullWidth: true,
      },
    ],
  },
};

const savedApiUrl = localStorage.getItem("folio-ats-api-url");
elements.apiBaseUrl.value = savedApiUrl || DEFAULT_API_URL;

function cleanText(value) {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed || null;
}

function cleanStringArray(value) {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => (typeof item === "string" ? item.trim() : ""))
    .filter(Boolean);
}

function splitList(value, separator = /[\n,;]+/) {
  return String(value || "")
    .split(separator)
    .map((part) => part.trim())
    .filter(Boolean);
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function emptyProfile() {
  return {
    datos_personales: {
      nombre_completo: null,
      titular: null,
      email: null,
      telefono: null,
      ubicacion: null,
      linkedin: null,
      github: null,
      portafolio: null,
      otros: [],
    },
    resumen: null,
    experiencia: [],
    educacion: [],
    habilidades: [],
    idiomas: [],
    certificaciones: [],
    secciones_adicionales: [],
  };
}

function looksLegacyProfile(raw) {
  return Boolean(
    raw &&
      typeof raw === "object" &&
      !Array.isArray(raw) &&
      !("datos_personales" in raw) &&
      ("headline" in raw ||
        "summary" in raw ||
        "experiences" in raw ||
        "skills" in raw ||
        "languages" in raw),
  );
}

function legacyYear(value) {
  return value === null || value === undefined || value === "" ? null : String(value);
}

function convertLegacyProfile(raw) {
  const profile = emptyProfile();
  profile.resumen = cleanText(raw.summary);
  profile.habilidades = cleanStringArray(raw.skills);
  profile.experiencia = (Array.isArray(raw.experiences) ? raw.experiences : []).map(
    (item) => ({
      id: typeof item.id === "string" ? item.id : "",
      puesto: cleanText(item.role),
      empresa: cleanText(item.company),
      ubicacion: null,
      fecha_inicio: cleanText(item.start_date),
      fecha_fin: cleanText(item.end_date),
      actual: Boolean(item.is_current),
      logros: cleanStringArray(item.bullets),
      tecnologias: cleanStringArray(item.skills_used),
    }),
  );
  profile.educacion = (Array.isArray(raw.education) ? raw.education : []).map(
    (item) => ({
      id: typeof item.id === "string" ? item.id : "",
      institucion: cleanText(item.institution),
      titulo: cleanText(item.degree),
      area: cleanText(item.field),
      fecha_inicio: legacyYear(item.start_year),
      fecha_fin: legacyYear(item.end_year),
      detalles: [],
    }),
  );
  profile.idiomas = (Array.isArray(raw.languages) ? raw.languages : []).map((item) => ({
    idioma: cleanText(item.language) || "",
    nivel: cleanText(item.proficiency),
  })).filter((item) => item.idioma);
  profile.certificaciones = (Array.isArray(raw.certifications) ? raw.certifications : [])
    .map((item) => ({
      id: "",
      nombre: cleanText(item.name) || "",
      emisor: null,
      fecha: null,
      detalles: [],
    }))
    .filter((item) => item.nombre);
  const projectLines = (Array.isArray(raw.projects) ? raw.projects : []).flatMap((item) => {
      const lines = [];
      if (cleanText(item.name)) lines.push(cleanText(item.name));
      if (cleanText(item.description)) lines.push(cleanText(item.description));
      lines.push(...cleanStringArray(item.highlights));
      if (Array.isArray(item.tech_stack) && item.tech_stack.length) {
        lines.push(item.tech_stack.join(", "));
      }
      if (Array.isArray(item.links)) {
        item.links.forEach((link) => {
          if (link?.label && link?.url) lines.push(`${link.label}: ${link.url}`);
        });
      }
      return lines;
    });
  if (projectLines.length) {
    profile.secciones_adicionales.push({
      id: "",
      titulo: "Proyectos",
      contenido: projectLines,
    });
  }
  profile.datos_personales.titular = cleanText(raw.headline);
  return profile;
}

function normalizeProfile(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return emptyProfile();
  if (looksLegacyProfile(raw)) return normalizeProfile(convertLegacyProfile(raw));
  const profile = emptyProfile();
  const personal =
    raw.datos_personales && typeof raw.datos_personales === "object"
      ? raw.datos_personales
      : {};
  PERSONAL_FIELDS.forEach((field) => {
    profile.datos_personales[field] = cleanText(personal[field]);
  });
  profile.datos_personales.otros = Array.isArray(personal.otros)
    ? personal.otros
        .filter((item) => item && typeof item === "object")
        .map((item) => ({
          etiqueta: cleanText(item.etiqueta) || "",
          valor: cleanText(item.valor) || "",
        }))
        .filter((item) => item.etiqueta || item.valor)
    : [];
  profile.resumen = cleanText(raw.resumen);
  profile.habilidades = cleanStringArray(raw.habilidades);
  profile.experiencia = (Array.isArray(raw.experiencia) ? raw.experiencia : []).map(
    (item) => ({
      id: typeof item?.id === "string" ? item.id : "",
      puesto: cleanText(item?.puesto),
      empresa: cleanText(item?.empresa),
      ubicacion: cleanText(item?.ubicacion),
      fecha_inicio: cleanText(item?.fecha_inicio),
      fecha_fin: cleanText(item?.fecha_fin),
      actual: Boolean(item?.actual),
      logros: cleanStringArray(item?.logros),
      tecnologias: cleanStringArray(item?.tecnologias),
    }),
  );
  profile.educacion = (Array.isArray(raw.educacion) ? raw.educacion : []).map((item) => ({
    id: typeof item?.id === "string" ? item.id : "",
    institucion: cleanText(item?.institucion),
    titulo: cleanText(item?.titulo),
    area: cleanText(item?.area),
    fecha_inicio: cleanText(item?.fecha_inicio),
    fecha_fin: cleanText(item?.fecha_fin),
    detalles: cleanStringArray(item?.detalles),
  }));
  profile.certificaciones = (
    Array.isArray(raw.certificaciones) ? raw.certificaciones : []
  )
    .map((item) => ({
      id: typeof item?.id === "string" ? item.id : "",
      nombre: cleanText(item?.nombre) || "",
      emisor: cleanText(item?.emisor),
      fecha: cleanText(item?.fecha),
      detalles: cleanStringArray(item?.detalles),
    }))
    .filter((item) => item.nombre);
  profile.idiomas = (Array.isArray(raw.idiomas) ? raw.idiomas : [])
    .map((item) => ({
      idioma: cleanText(item?.idioma) || "",
      nivel: cleanText(item?.nivel),
    }))
    .filter((item) => item.idioma);
  profile.secciones_adicionales = (
    Array.isArray(raw.secciones_adicionales) ? raw.secciones_adicionales : []
  )
    .map((item) => ({
      id: typeof item?.id === "string" ? item.id : "",
      titulo: cleanText(item?.titulo) || "",
      contenido: cleanStringArray(item?.contenido),
    }))
    .filter((item) => item.titulo || item.contenido.length);
  return profile;
}

function setStep(activeStep, completedSteps = []) {
  document.querySelectorAll(".step-item").forEach((item) => {
    const stepNumber = Number(item.dataset.step);
    item.classList.toggle("is-current", stepNumber === activeStep);
    item.classList.toggle("is-complete", completedSteps.includes(stepNumber));
    if (stepNumber === activeStep) {
      item.setAttribute("aria-current", "step");
    } else {
      item.removeAttribute("aria-current");
    }
  });
}

function setApiStatus(message, status) {
  elements.connectionLabel.textContent = message;
  elements.connectionDot.classList.toggle("is-online", status === "online");
  elements.connectionDot.classList.toggle("is-offline", status === "offline");
}

function scrollToElement(element, block = "start") {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  element.scrollIntoView({
    behavior: reduceMotion ? "auto" : "smooth",
    block,
  });
}

function getApiBaseUrl() {
  const rawUrl = elements.apiBaseUrl.value.trim() || DEFAULT_API_URL;
  let parsedUrl;
  try {
    parsedUrl = new URL(rawUrl);
  } catch {
    throw new Error("La URL de la API no es válida.");
  }
  if (!["http:", "https:"].includes(parsedUrl.protocol)) {
    throw new Error("La URL de la API debe comenzar con http:// o https://.");
  }
  const baseUrl = parsedUrl.href.replace(/\/+$/, "");
  localStorage.setItem("folio-ats-api-url", baseUrl);
  return baseUrl;
}

function openDatabase() {
  if (!window.indexedDB) {
    return Promise.reject(new Error("Este navegador no permite guardar el historial local."));
  }
  return new Promise((resolve, reject) => {
    const request = window.indexedDB.open(DATABASE_NAME, DATABASE_VERSION);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains("profiles")) {
        database.createObjectStore("profiles", { keyPath: "id" });
      }
      if (!database.objectStoreNames.contains("history")) {
        database.createObjectStore("history", { keyPath: "id" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () =>
      reject(request.error || new Error("No se pudo abrir el almacenamiento local."));
    request.onblocked = () =>
      reject(new Error("Cierra otras pestañas de la aplicación e inténtalo de nuevo."));
  });
}

const database = openDatabase();

function readRecord(storeName, key) {
  return database.then(
    (db) =>
      new Promise((resolve, reject) => {
        const transaction = db.transaction(storeName, "readonly");
        const request = transaction.objectStore(storeName).get(key);
        request.onsuccess = () => resolve(request.result);
        request.onerror = () =>
          reject(request.error || new Error("No se pudo leer el almacenamiento local."));
        transaction.onerror = () =>
          reject(transaction.error || new Error("No se pudo leer el almacenamiento local."));
      }),
  );
}

function readAllRecords(storeName) {
  return database.then(
    (db) =>
      new Promise((resolve, reject) => {
        const transaction = db.transaction(storeName, "readonly");
        const request = transaction.objectStore(storeName).getAll();
        request.onsuccess = () => resolve(request.result);
        request.onerror = () =>
          reject(request.error || new Error("No se pudo leer el almacenamiento local."));
        transaction.onerror = () =>
          reject(transaction.error || new Error("No se pudo leer el almacenamiento local."));
      }),
  );
}

function writeRecord(storeName, record) {
  return database.then(
    (db) =>
      new Promise((resolve, reject) => {
        const transaction = db.transaction(storeName, "readwrite");
        transaction.objectStore(storeName).put(record);
        transaction.oncomplete = () => resolve();
        transaction.onerror = () =>
          reject(transaction.error || new Error("No se pudo guardar en el almacenamiento local."));
        transaction.onabort = () =>
          reject(transaction.error || new Error("Se canceló el guardado local."));
      }),
  );
}

function deleteRecord(storeName, key) {
  return database.then(
    (db) =>
      new Promise((resolve, reject) => {
        const transaction = db.transaction(storeName, "readwrite");
        transaction.objectStore(storeName).delete(key);
        transaction.oncomplete = () => resolve();
        transaction.onerror = () =>
          reject(transaction.error || new Error("No se pudo borrar del almacenamiento local."));
        transaction.onabort = () =>
          reject(transaction.error || new Error("Se canceló el guardado local."));
      }),
  );
}

function clearStore(storeName) {
  return database.then(
    (db) =>
      new Promise((resolve, reject) => {
        const transaction = db.transaction(storeName, "readwrite");
        transaction.objectStore(storeName).clear();
        transaction.oncomplete = () => resolve();
        transaction.onerror = () =>
          reject(transaction.error || new Error("No se pudo borrar el almacenamiento local."));
      }),
  );
}

function profileKey(userId) {
  return `master:${userId}`;
}

function loadUsers() {
  let stored;
  try {
    stored = JSON.parse(localStorage.getItem(USERS_STORAGE_KEY) || "[]");
  } catch {
    stored = [];
  }
  const valid = Array.isArray(stored)
    ? stored.filter(
        (item) =>
          item &&
          typeof item.id === "string" &&
          item.id &&
          typeof item.name === "string" &&
          item.name.trim(),
      )
    : [];
  if (valid.length) return valid;
  const fallback = [{ id: createId(), name: "Perfil principal" }];
  localStorage.setItem(USERS_STORAGE_KEY, JSON.stringify(fallback));
  return fallback;
}

let users = loadUsers();
let activeUserId = localStorage.getItem(ACTIVE_USER_KEY);
if (!users.some((user) => user.id === activeUserId)) {
  activeUserId = users[0].id;
  localStorage.setItem(ACTIVE_USER_KEY, activeUserId);
}

function persistUsers() {
  localStorage.setItem(USERS_STORAGE_KEY, JSON.stringify(users));
}

function renderUserSelector() {
  elements.profileUserSelect.replaceChildren();
  users.forEach((user) => {
    const option = document.createElement("option");
    option.value = user.id;
    option.textContent = user.name;
    elements.profileUserSelect.append(option);
  });
  elements.profileUserSelect.value = activeUserId;
}

function setProfileState(message, status = "") {
  elements.profileState.textContent = message;
  elements.profileState.className = `profile-state${status ? ` ${status}` : ""}`;
}

function createField(definition, value = "") {
  const id = `profile-${definition.name}-${++state.entrySequence}`;
  const wrapper = document.createElement("div");
  wrapper.className = `field-group${definition.fullWidth ? " full-width" : ""}`;
  const label = document.createElement("label");
  label.htmlFor = id;
  label.textContent = definition.label;
  const control = definition.multiline
    ? document.createElement("textarea")
    : document.createElement("input");
  control.id = id;
  control.name = definition.name;
  control.dataset.profileField = definition.name;
  if (definition.multiline) {
    control.rows = 3;
  } else {
    control.type = "text";
  }
  if (definition.placeholder) control.placeholder = definition.placeholder;
  if (Array.isArray(value)) {
    const commaSeparated = definition.name === "tecnologias";
    control.value = value.join(commaSeparated ? ", " : "\n");
  } else {
    control.value = value ?? "";
  }
  wrapper.append(label, control);
  return { wrapper, control };
}

function createEntryCard(kind, value = {}) {
  const definition = entryDefinitions[kind];
  const card = document.createElement("fieldset");
  card.className = "entry-card";
  card.dataset.entryKind = kind;
  if (value.id) card.dataset.entryId = value.id;
  const legend = document.createElement("legend");
  legend.textContent = `${definition.label} ${definition.list.children.length + 1}`;
  card.append(legend);
  const grid = document.createElement("div");
  grid.className = "entry-grid";
  definition.fields.forEach((field) => {
    const { wrapper, control } = createField(field, value[field.name]);
    grid.append(wrapper);
  });
  card.append(grid);
  const tools = document.createElement("div");
  tools.className = "entry-tools";
  if (kind === "experiencia") {
    const currentLabel = document.createElement("label");
    currentLabel.className = "entry-current";
    const currentInput = document.createElement("input");
    currentInput.type = "checkbox";
    currentInput.name = "actual";
    currentInput.dataset.profileField = "actual";
    currentInput.checked = Boolean(value.actual);
    const currentText = document.createElement("span");
    currentText.textContent = "Trabajo actual";
    currentLabel.append(currentInput, currentText);
    tools.append(currentLabel);
  } else {
    const spacer = document.createElement("span");
    spacer.setAttribute("aria-hidden", "true");
    tools.append(spacer);
  }
  const removeButton = document.createElement("button");
  removeButton.type = "button";
  removeButton.className = "entry-remove";
  removeButton.dataset.removeEntry = "true";
  removeButton.textContent = `Quitar ${definition.label.toLowerCase()}`;
  tools.append(removeButton);
  card.append(tools);
  return card;
}

function updateEmptyEntryState() {
  Object.entries(entryDefinitions).forEach(([kind, definition]) => {
    let empty = definition.list.querySelector(".entry-empty");
    const hasEntries = definition.list.querySelector(".entry-card");
    if (!hasEntries && !empty) {
      empty = document.createElement("p");
      empty.className = "entry-empty";
      const labels = {
        experiencia: "experiencia",
        educacion: "estudios",
        certificaciones: "certificaciones",
        idiomas: "idiomas",
        secciones_adicionales: "secciones adicionales",
      };
      empty.textContent = `Todavía no has añadido ${labels[kind]}.`;
      definition.list.append(empty);
    } else if (hasEntries && empty) {
      empty.remove();
    }
  });
}

function fillContactFields(personal) {
  elements.fullName.value = personal.nombre_completo || "";
  elements.email.value = personal.email || "";
  elements.phone.value = personal.telefono || "";
  elements.location.value = personal.ubicacion || "";
  elements.linkedin.value = personal.linkedin || "";
  elements.portfolio.value = personal.portafolio || "";
  elements.github.value = personal.github || "";
}

function readPersonalFromFields() {
  return {
    nombre_completo: cleanText(elements.fullName.value),
    titular: cleanText(elements.profileHeadline.value),
    email: cleanText(elements.email.value),
    telefono: cleanText(elements.phone.value),
    ubicacion: cleanText(elements.location.value),
    linkedin: cleanText(elements.linkedin.value),
    github: cleanText(elements.github.value),
    portafolio: cleanText(elements.portfolio.value),
    otros: clone(state.otros || []),
  };
}

function renderProfileForm(rawProfile = {}) {
  const profile = normalizeProfile(rawProfile);
  elements.profileHeadline.value = profile.datos_personales.titular || "";
  elements.profileSummary.value = profile.resumen || "";
  elements.profileSkills.value = profile.habilidades.join(", ");
  fillContactFields(profile.datos_personales);
  state.otros = clone(profile.datos_personales.otros || []);
  Object.entries(entryDefinitions).forEach(([kind, definition]) => {
    definition.list.replaceChildren();
    const entries = Array.isArray(profile[definition.key]) ? profile[definition.key] : [];
    entries.forEach((entry) => definition.list.append(createEntryCard(kind, entry)));
  });
  updateEmptyEntryState();
  elements.profileJson.value = JSON.stringify(profile, null, 2);
}

function getFieldValue(card, name) {
  const field = card.querySelector(`[data-profile-field="${name}"]`);
  return field ? field.value : "";
}

function optionalText(value) {
  return cleanText(value);
}

function buildEntry(kind, card) {
  const id = card.dataset.entryId || "";
  if (kind === "experiencia") {
    const actual = Boolean(card.querySelector('[data-profile-field="actual"]')?.checked);
    return {
      id,
      puesto: optionalText(getFieldValue(card, "puesto")),
      empresa: optionalText(getFieldValue(card, "empresa")),
      ubicacion: optionalText(getFieldValue(card, "ubicacion")),
      fecha_inicio: optionalText(getFieldValue(card, "fecha_inicio")),
      fecha_fin: actual ? null : optionalText(getFieldValue(card, "fecha_fin")),
      actual,
      logros: splitList(getFieldValue(card, "logros"), /\r?\n/),
      tecnologias: splitList(getFieldValue(card, "tecnologias"), /[\n,;]+/),
    };
  }
  if (kind === "educacion") {
    return {
      id,
      institucion: optionalText(getFieldValue(card, "institucion")),
      titulo: optionalText(getFieldValue(card, "titulo")),
      area: optionalText(getFieldValue(card, "area")),
      fecha_inicio: optionalText(getFieldValue(card, "fecha_inicio")),
      fecha_fin: optionalText(getFieldValue(card, "fecha_fin")),
      detalles: splitList(getFieldValue(card, "detalles"), /\r?\n/),
    };
  }
  if (kind === "certificaciones") {
    return {
      id,
      nombre: optionalText(getFieldValue(card, "nombre")) || "",
      emisor: optionalText(getFieldValue(card, "emisor")),
      fecha: optionalText(getFieldValue(card, "fecha")),
      detalles: splitList(getFieldValue(card, "detalles"), /\r?\n/),
    };
  }
  if (kind === "idiomas") {
    return {
      idioma: optionalText(getFieldValue(card, "idioma")) || "",
      nivel: optionalText(getFieldValue(card, "nivel")),
    };
  }
  return {
    id,
    titulo: optionalText(getFieldValue(card, "titulo")) || "",
    contenido: splitList(getFieldValue(card, "contenido"), /\r?\n/),
  };
}

function buildProfile() {
  const profile = {
    datos_personales: readPersonalFromFields(),
    resumen: optionalText(elements.profileSummary.value),
    habilidades: splitList(elements.profileSkills.value),
    experiencia: [...elements.experiencesList.querySelectorAll(".entry-card")].map((card) =>
      buildEntry("experiencia", card),
    ),
    educacion: [...elements.educationList.querySelectorAll(".entry-card")].map((card) =>
      buildEntry("educacion", card),
    ),
    certificaciones: [
      ...elements.certificationsList.querySelectorAll(".entry-card"),
    ].map((card) => buildEntry("certificaciones", card)),
    idiomas: [...elements.languagesList.querySelectorAll(".entry-card")].map((card) =>
      buildEntry("idiomas", card),
    ),
    secciones_adicionales: [
      ...elements.additionalList.querySelectorAll(".entry-card"),
    ].map((card) => buildEntry("secciones_adicionales", card)),
  };
  // Filtrar entradas completamente vacías para no ensuciar el JSON.
  profile.experiencia = profile.experiencia.filter((item) =>
    Boolean(item.puesto || item.empresa || item.logros.length || item.tecnologias.length || item.fecha_inicio || item.fecha_fin || item.ubicacion),
  );
  profile.educacion = profile.educacion.filter((item) =>
    Boolean(item.institucion || item.titulo || item.area || item.detalles.length || item.fecha_inicio || item.fecha_fin),
  );
  profile.certificaciones = profile.certificaciones.filter((item) =>
    Boolean(item.nombre || item.emisor || item.fecha || item.detalles.length),
  );
  profile.idiomas = profile.idiomas.filter((item) => Boolean(item.idioma));
  profile.secciones_adicionales = profile.secciones_adicionales.filter((item) =>
    Boolean(item.titulo || item.contenido.length),
  );

  const personal = profile.datos_personales;
  const hasContent =
    Boolean(personal.nombre_completo) ||
    Boolean(personal.titular) ||
    Boolean(personal.email) ||
    personal.otros.length > 0 ||
    Boolean(profile.resumen) ||
    profile.habilidades.length > 0 ||
    profile.experiencia.length > 0 ||
    profile.educacion.length > 0 ||
    profile.certificaciones.length > 0 ||
    profile.idiomas.length > 0 ||
    profile.secciones_adicionales.length > 0;
  if (!hasContent) {
    elements.profileHeadline.focus();
    throw new Error("Añade al menos un dato, habilidad, experiencia, estudio o sección.");
  }
  state.profile = profile;
  elements.profileJson.value = JSON.stringify(profile, null, 2);
  return profile;
}

function assertKnownFields(value, allowedFields, label) {
  if (!value || Array.isArray(value) || typeof value !== "object") {
    throw new Error(`${label} debe ser un objeto.`);
  }
  const unknownFields = Object.keys(value).filter((key) => !allowedFields.has(key));
  if (unknownFields.length) {
    throw new Error(
      `${label} contiene campos que esta versión no reconoce: ${unknownFields.join(", ")}.`,
    );
  }
}

function parseProfile(rawProfile) {
  if (!rawProfile.trim()) {
    throw new Error("Completa tu perfil o importa un archivo JSON.");
  }
  let parsed;
  try {
    parsed = JSON.parse(rawProfile);
  } catch {
    throw new Error("El perfil no es JSON válido. Revisa las comas y las comillas.");
  }
  if (looksLegacyProfile(parsed)) {
    return normalizeProfile(parsed);
  }
  assertKnownFields(parsed, new Set(TOP_LEVEL_KEYS), "El perfil");
  TOP_LEVEL_KEYS.forEach((key) => {
    if (!(key in parsed)) throw new Error(`Al perfil le falta la sección «${key}».`);
  });
  assertKnownFields(parsed.datos_personales, PERSONAL_KEYS, "datos_personales");
  PERSONAL_KEYS.forEach((key) => {
    if (!(key in parsed.datos_personales)) {
      throw new Error(`A datos_personales le falta el campo «${key}».`);
    }
  });
  if (
    parsed.resumen !== null &&
    parsed.resumen !== undefined &&
    typeof parsed.resumen !== "string"
  ) {
    throw new Error("El resumen debe ser texto o null.");
  }
  ["habilidades"].forEach((key) => {
    if (!Array.isArray(parsed[key]) || parsed[key].some((item) => typeof item !== "string")) {
      throw new Error(`«${key}» debe ser una lista de texto.`);
    }
  });
  if (!Array.isArray(parsed.datos_personales.otros)) {
    throw new Error("datos_personales.otros debe ser una lista.");
  }
  Object.entries(ENTRY_FIELDS).forEach(([key, definition]) => {
    if (!Array.isArray(parsed[key])) throw new Error(`«${key}» debe ser una lista.`);
    const allowed = new Set([
      ...(definition.id ? [definition.id] : []),
      ...definition.strings,
      ...definition.booleans,
      ...definition.lists,
    ]);
    parsed[key].forEach((entry, index) => {
      assertKnownFields(entry, allowed, `${key} ${index + 1}`);
      definition.strings.forEach((field) => {
        if (
          entry[field] !== undefined &&
          entry[field] !== null &&
          typeof entry[field] !== "string"
        ) {
          throw new Error(`${key} ${index + 1}: «${field}» debe ser texto o null.`);
        }
      });
      definition.booleans.forEach((field) => {
        if (entry[field] !== undefined && typeof entry[field] !== "boolean") {
          throw new Error(`${key} ${index + 1}: «${field}» debe ser booleano.`);
        }
      });
      definition.lists.forEach((field) => {
        if (
          entry[field] !== undefined &&
          (!Array.isArray(entry[field]) ||
            entry[field].some((item) => typeof item !== "string"))
        ) {
          throw new Error(`${key} ${index + 1}: «${field}» debe ser una lista de texto.`);
        }
      });
    });
  });
  return normalizeProfile(parsed);
}

function showError(message) {
  elements.alertMessage.textContent = message;
  elements.alertMessage.hidden = false;
  elements.alertMessage.focus?.();
}

function clearError() {
  elements.alertMessage.textContent = "";
  elements.alertMessage.hidden = true;
}

function invalidateResult() {
  const hadResult = Boolean(state.result);
  state.result = null;
  state.adaptedMaster = null;
  elements.resultsSection.hidden = true;
  elements.exportButton.disabled = true;
  elements.adaptedJson.value = "";
  elements.resultsStale.hidden = !hadResult;
  if (hadResult) setStep(1);
}

function setBusy(isBusy, title, message) {
  elements.loadingPanel.hidden = !isBusy;
  elements.loadingPanel.setAttribute("aria-busy", String(isBusy));
  elements.loadingTitle.textContent = title;
  elements.loadingMessage.textContent = message;
  elements.analyzeButton.disabled = isBusy;
  elements.analyzeButton.classList.toggle("is-loading", isBusy);
  elements.exportButton.disabled = isBusy || !state.result;
}

function buildJobDescription() {
  const jobTitle = elements.jobTitle.value.trim();
  const rawDescription = elements.jobDescription.value.trim();
  if (!jobTitle) {
    elements.jobTitle.focus();
    throw new Error("Escribe el nombre del puesto.");
  }
  if (!rawDescription) {
    elements.jobDescription.focus();
    throw new Error("Pega la descripción de la vacante.");
  }
  const skillLines = elements.requiredSkills.value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const requiredSkills = skillLines.length > 1
    ? skillLines.flatMap((line) => splitList(line, /[;]+/))
    : splitList(elements.requiredSkills.value);
  return {
    job_title: jobTitle,
    company_name: elements.companyName.value.trim() || null,
    raw_description: rawDescription,
    required_skills: requiredSkills,
  };
}

function getProfile() {
  return buildProfile();
}

async function readError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  const detail = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || "Error de validación").join(" ");
  }
  return `La API respondió con el estado ${response.status}.`;
}

async function postJson(path, payload) {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(await readError(response));
  return response;
}

async function checkApiConnection() {
  setApiStatus("Comprobando API…", "checking");
  try {
    const response = await fetch(`${getApiBaseUrl()}/health`);
    if (!response.ok) throw new Error(`Estado HTTP ${response.status}`);
    const health = await response.json();
    setApiStatus(
      health.status === "ok" ? "API conectada" : "API no disponible",
      health.status === "ok" ? "online" : "offline",
    );
  } catch {
    setApiStatus("API sin conexión", "offline");
  }
}

function appendTokens(listElement, values, emptyMessage) {
  listElement.replaceChildren();
  if (!values.length) {
    const emptyItem = document.createElement("li");
    emptyItem.className = "empty-list-item";
    emptyItem.textContent = emptyMessage;
    listElement.append(emptyItem);
    return;
  }
  values.forEach((value) => {
    const item = document.createElement("li");
    item.textContent = value;
    listElement.append(item);
  });
}

function renderAdaptedJson() {
  if (!state.result) {
    elements.adaptedJson.value = "";
    return;
  }
  elements.adaptedJson.value = JSON.stringify(state.result.cv_adaptado, null, 2);
}

function createAdaptedAchievementItem(experienceIndex, bulletIndex, rank) {
  const adapted = state.result.cv_adaptado;
  const adaptedExperience = adapted.experiencia[experienceIndex];
  const adaptedText = adaptedExperience.logros[bulletIndex] || "";
  const sourceText =
    state.profile?.experiencia?.[experienceIndex]?.logros?.[bulletIndex] || "";

  const itemElement = document.createElement("li");
  itemElement.className = "achievement-item";
  const rankElement = document.createElement("span");
  rankElement.className = "achievement-rank";
  rankElement.setAttribute("aria-label", `Logro ${rank + 1}`);
  rankElement.textContent = String(rank + 1).padStart(2, "0");

  const copy = document.createElement("div");
  copy.className = "achievement-copy";
  const role = document.createElement("p");
  role.className = "achievement-role";
  [adaptedExperience.puesto, adaptedExperience.empresa].filter(Boolean).forEach((value) => {
    const label = document.createElement("span");
    label.textContent = value;
    role.append(label);
  });
  const sourceLabel = document.createElement("span");
  sourceLabel.className = "source-label";
  sourceLabel.textContent = "Texto fuente original";
  const sourceParagraph = document.createElement("p");
  sourceParagraph.className = "achievement-source";
  sourceParagraph.textContent = sourceText;
  const draftLabel = document.createElement("label");
  draftLabel.className = "source-label";
  draftLabel.textContent = "Propuesta adaptada · puedes editar";
  const draftText = document.createElement("textarea");
  draftText.className = "achievement-draft";
  draftText.rows = 3;
  draftText.maxLength = 20000;
  draftText.value = adaptedText;
  draftLabel.htmlFor = `achievement-draft-${rank}`;
  draftText.id = `achievement-draft-${rank}`;
  draftText.setAttribute("aria-label", `Propuesta adaptada para: ${sourceText}`);
  draftText.addEventListener("input", () => {
    state.result.cv_adaptado.experiencia[experienceIndex].logros[bulletIndex] =
      draftText.value;
    renderAdaptedJson();
  });
  copy.append(role, sourceLabel, sourceParagraph, draftLabel, draftText);
  itemElement.append(rankElement, copy);
  return itemElement;
}

function renderAchievements() {
  elements.achievementList.replaceChildren();
  const adapted = state.result.cv_adaptado;
  let total = 0;
  (adapted.experiencia || []).forEach((experience, experienceIndex) => {
    (experience.logros || []).forEach((_, bulletIndex) => {
      elements.achievementList.append(
        createAdaptedAchievementItem(experienceIndex, bulletIndex, total),
      );
      total += 1;
    });
  });
  elements.selectedCount.textContent = `${total} ${total === 1 ? "logro" : "logros"}`;
  elements.achievementsEmpty.hidden = total > 0;
  renderAdaptedJson();
}

function renderResult(payload, job) {
  if (!payload?.cv_adaptado || !payload?.informe) {
    throw new Error("La API devolvió una respuesta incompleta.");
  }
  state.result = payload;
  if (!state.profile) state.profile = getProfile();
  if (!state.adaptedMaster) state.adaptedMaster = clone(state.profile);

  const report = payload.informe;
  const score = Math.max(0, Math.min(100, Number(report.puntaje_afinidad) || 0));
  elements.scoreValue.textContent = String(Math.round(score));
  elements.scoreRing.style.setProperty("--score-angle", `${score * 3.6}deg`);
  elements.scoreRing.setAttribute("aria-label", `Afinidad estimada: ${Math.round(score)} por ciento`);
  elements.resultJobLabel.textContent = job.company_name
    ? `${job.job_title} · ${job.company_name}`
    : job.job_title;

  const matched = Array.isArray(report.palabras_clave_coincidentes)
    ? report.palabras_clave_coincidentes
    : [];
  const missing = Array.isArray(report.palabras_clave_faltantes)
    ? report.palabras_clave_faltantes
    : [];
  elements.matchedCount.textContent = String(matched.length);
  elements.missingCount.textContent = String(missing.length);
  appendTokens(elements.matchedKeywords, matched, "Sin coincidencias detectadas.");
  appendTokens(elements.missingKeywords, missing, "No hay palabras faltantes.");

  const summary = payload.cv_adaptado.resumen || "";
  elements.summaryText.value = summary;
  elements.summaryText.hidden = false;
  elements.summaryEmpty.hidden = Boolean(summary);
  const sourceSummary = state.profile?.resumen || "";
  elements.summarySource.textContent = sourceSummary;
  elements.summarySource.hidden = !sourceSummary;
  elements.summarySourceLabel.hidden = !sourceSummary;
  elements.resultsSection.querySelectorAll(".warning-note").forEach((node) => node.remove());
  if (Array.isArray(report.advertencias) && report.advertencias.length) {
    const note = document.createElement("p");
    note.className = "field-hint warning-note";
    note.textContent = `Advertencias: ${report.advertencias.join(" ")}`;
    elements.summaryEmpty.after(note);
  }

  renderAchievements();
  elements.resultsSection.hidden = false;
  elements.exportButton.disabled = false;
  setStep(2, [1]);
  scrollToElement(elements.resultsSection);
}

async function analyzeJob() {
  clearError();
  try {
    const profile = getProfile();
    const job = buildJobDescription();
    invalidateResult();
    state.adaptedMaster = clone(profile);
    elements.resultsStale.hidden = true;
    setBusy(
      true,
      "Adaptando el JSON Maestro",
      "La IA reescribe solo el resumen y los logros; el resto del CV se conserva intacto.",
    );
    scrollToElement(elements.loadingPanel, "nearest");
    const response = await postJson("/api/cv/tailor", {
      master_cv: profile,
      job_description: job,
    });
    const payload = await response.json();
    renderResult(payload, job);
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo analizar la vacante.");
  } finally {
    setBusy(false, "", "");
  }
}

function syncContactIntoAdapted() {
  if (!state.result) return;
  state.result.cv_adaptado.datos_personales = readPersonalFromFields();
  renderAdaptedJson();
}

function reconcileAdapted(master, adapted) {
  // El servidor solo permite editar resumen y logros. Reconstruimos el resto
  // desde el maestro para que la exportación nunca falle por datos no editables.
  const reconciled = clone(master);
  if (adapted?.resumen) reconciled.resumen = adapted.resumen;
  const byId = new Map();
  (adapted?.experiencia || []).forEach((experience) => {
    if (experience?.id) byId.set(experience.id, experience);
  });
  reconciled.experiencia = (master.experiencia || []).map((masterExperience, index) => {
    const candidate = byId.get(masterExperience.id) || adapted?.experiencia?.[index];
    if (!candidate || !Array.isArray(candidate.logros)) {
      return clone(masterExperience);
    }
    const logros = (masterExperience.logros || []).map((original, bulletIndex) => {
      const text = candidate.logros[bulletIndex];
      return typeof text === "string" && text.trim() ? text : original;
    });
    return { ...clone(masterExperience), logros };
  });
  return reconciled;
}

function buildExportPayload() {
  const profile = getProfile();
  if (!profile.datos_personales.nombre_completo) {
    elements.fullName.focus();
    throw new Error("Escribe el nombre que aparecerá en el CV.");
  }
  if (!profile.datos_personales.email || !elements.email.checkValidity()) {
    elements.email.focus();
    throw new Error("Escribe un correo de contacto válido.");
  }
  if (!state.result) {
    throw new Error("Primero analiza la vacante para revisar el resultado.");
  }
  // Se envía el mismo perfil maestro con el que se adaptó, no uno reconstruido
  // desde el formulario: así los campos no editables coinciden exactamente.
  const master = clone(state.adaptedMaster || state.profile || profile);
  master.datos_personales = clone(profile.datos_personales);
  const adapted = reconcileAdapted(master, state.result.cv_adaptado);
  adapted.datos_personales = clone(profile.datos_personales);
  state.result.cv_adaptado = clone(adapted);
  renderAdaptedJson();
  const format = document.querySelector('input[name="export-format"]:checked').value;
  return {
    master_cv: master,
    cv_adaptado: adapted,
    format,
  };
}

function triggerDownload(file, filename) {
  const downloadUrl = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = downloadUrl;
  link.download = filename;
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
}

function formatHistoryDate(value) {
  return new Intl.DateTimeFormat("es-MX", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function recordUserId(record) {
  return record.userId || users[0]?.id;
}

function renderHistory(records) {
  records.sort((first, second) => second.createdAt - first.createdAt);
  elements.historyList.replaceChildren();
  elements.historySection.hidden = false;
  elements.historyEmpty.hidden = records.length > 0;
  elements.clearHistoryButton.disabled = records.length === 0;
  records.forEach((record) => {
    const item = document.createElement("li");
    item.className = "history-item";
    const copy = document.createElement("div");
    copy.className = "history-item-copy";
    const title = document.createElement("strong");
    title.textContent = record.company
      ? `${record.jobTitle} · ${record.company}`
      : record.jobTitle;
    const metadata = document.createElement("span");
    metadata.textContent = `${record.format.toUpperCase()} · ${formatHistoryDate(record.createdAt)} · Afinidad ${record.score}%`;
    copy.append(title, metadata);
    const actions = document.createElement("div");
    actions.className = "history-item-actions";
    const downloadButton = document.createElement("button");
    downloadButton.type = "button";
    downloadButton.className = "button button-secondary add-entry-button";
    downloadButton.textContent = "Descargar";
    downloadButton.addEventListener("click", () => triggerDownload(record.file, record.fileName));
    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "entry-remove";
    deleteButton.textContent = "Borrar";
    deleteButton.setAttribute("aria-label", `Borrar CV de ${record.jobTitle}`);
    deleteButton.addEventListener("click", async () => {
      try {
        await deleteRecord("history", record.id);
        await refreshHistory();
      } catch (error) {
        showError(error instanceof Error ? error.message : "No se pudo borrar este CV.");
      }
    });
    actions.append(downloadButton, deleteButton);
    item.append(copy, actions);
    elements.historyList.append(item);
  });
}

async function refreshHistory() {
  const records = await readAllRecords("history");
  const visible = records.filter((record) => recordUserId(record) === activeUserId);
  renderHistory(visible);
}

async function exportCv() {
  clearError();
  if (!state.result) {
    showError("Primero analiza la vacante para revisar el resultado.");
    return;
  }
  try {
    const payload = buildExportPayload();
    setStep(3, [1, 2]);
    setBusy(
      true,
      "Preparando tu archivo",
      `Renderizando el JSON adaptado en ${payload.format.toUpperCase()} sin volver a llamar a la IA.`,
    );
    const response = await postJson("/api/cv/export", payload);
    const file = await response.blob();
    const fileName = `CV_Adaptado_ATS.${payload.format}`;
    triggerDownload(file, fileName);
    setApiStatus("CV descargado", "online");
    elements.loadingTitle.textContent = "Descarga lista";
    elements.loadingMessage.textContent = "El archivo se generó con el JSON adaptado completo.";
    if (elements.saveExportHistory.checked) {
      const createdAt = Date.now();
      const record = {
        id: createId(),
        userId: activeUserId,
        file,
        fileName,
        format: payload.format,
        jobTitle: elements.jobTitle.value.trim(),
        company: elements.companyName.value.trim() || null,
        score: Math.round(Number(state.result.informe?.puntaje_afinidad) || 0),
        createdAt,
      };
      try {
        await writeRecord("history", record);
        await refreshHistory();
      } catch (error) {
        throw new Error(`El CV se descargó, pero no se pudo guardar en el historial: ${error.message}`);
      }
    }
  } catch (error) {
    setStep(2, [1]);
    showError(error instanceof Error ? error.message : "No se pudo exportar el CV.");
  } finally {
    setBusy(false, "", "");
  }
}

async function saveProfile() {
  clearError();
  try {
    const profile = buildProfile();
    const key = profileKey(activeUserId);
    await writeRecord("profiles", {
      id: key,
      userId: activeUserId,
      profile,
      updatedAt: Date.now(),
    });
    setProfileState("Perfil guardado en este navegador para este usuario.", "is-ready");
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo guardar el perfil.");
  }
}

async function loadActiveUserProfile() {
  if (state.result) {
    // No pisar un CV ya importado o adaptado si la carga inicial termina tarde.
    return;
  }
  try {
    const record = await readRecord("profiles", profileKey(activeUserId));
    if (record?.profile) {
      const profile = normalizeProfile(record.profile);
      renderProfileForm(profile);
      state.profile = profile;
      setProfileState("Perfil guardado cargado desde este navegador.", "is-ready");
    } else {
      renderProfileForm(emptyProfile());
      state.profile = null;
      setProfileState("Aún no has guardado un perfil para este usuario.", "");
    }
  } catch (error) {
    setProfileState("No se pudo abrir el almacenamiento local.", "is-error");
    showError(error instanceof Error ? error.message : "No se pudo abrir el almacenamiento local.");
  }
}

async function clearSavedProfile() {
  if (!window.confirm("¿Borrar el perfil guardado de este usuario en este navegador?")) return;
  try {
    await deleteRecord("profiles", profileKey(activeUserId));
    renderProfileForm(emptyProfile());
    state.profile = null;
    invalidateResult();
    setProfileState("Perfil guardado borrado para este usuario.", "");
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo borrar el perfil.");
  }
}

async function clearHistory() {
  if (!window.confirm("¿Borrar permanentemente los CV guardados de este usuario en este navegador?")) return;
  try {
    const records = await readAllRecords("history");
    for (const record of records) {
      if (recordUserId(record) === activeUserId) {
        await deleteRecord("history", record.id);
      }
    }
    await refreshHistory();
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo borrar el historial.");
  }
}

function importedLineText(line) {
  return String(line?.text || "").trim();
}

function applyImportedProfile(rawProfile) {
  const profile = normalizeProfile(rawProfile);
  renderProfileForm(profile);
  invalidateResult();
  state.profile = profile;
  const content = [
    profile.datos_personales.nombre_completo,
    profile.datos_personales.titular,
    profile.datos_personales.email,
    profile.resumen,
    ...profile.habilidades,
    ...profile.experiencia.flatMap((item) => [item.puesto, item.empresa, ...item.logros]),
    ...profile.educacion.flatMap((item) => [item.institucion, item.titulo]),
    ...profile.certificaciones.map((item) => item.nombre),
    ...profile.secciones_adicionales.flatMap((item) => [item.titulo, ...item.contenido]),
  ].some(Boolean);
  if (!content) {
    setProfileState("Perfil importado sin contenido profesional. Revisa el archivo.", "is-error");
    return;
  }
  setProfileState("Perfil importado. Revisa la información y guárdalo para conservarlo.", "is-ready");
}

const PROFILE_EXTENSIONS = /\.(pdf|docx|txt|md|markdown)$/i;

function contentTypeForFile(file) {
  const extension = file.name.toLowerCase().split(".").pop();
  const map = {
    pdf: "application/pdf",
    docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    txt: "text/plain",
    md: "text/markdown",
    markdown: "text/markdown",
  };
  return map[extension] || file.type || "application/octet-stream";
}

async function importCv(event) {
  const fileInput = event.currentTarget;
  const [file] = fileInput.files;
  if (!file) return;
  clearError();
  if (!PROFILE_EXTENSIONS.test(file.name)) {
    setProfileState(
      "Selecciona un archivo .pdf, .docx, .txt o .md. Los archivos .doc antiguos no son compatibles.",
      "is-error",
    );
    fileInput.value = "";
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    setProfileState("El documento supera el límite de 10 MB.", "is-error");
    fileInput.value = "";
    return;
  }
  if (
    hasCurrentProfileContent() &&
    !window.confirm(
      "La importación reemplazará el contenido actual del formulario, pero no guardará cambios hasta que pulses «Guardar perfil». ¿Continuar?",
    )
  ) {
    fileInput.value = "";
    return;
  }
  elements.cvImportState.textContent = "Extrayendo bloques y preparando el JSON Maestro en el motor local…";
  elements.cvImportState.className = "profile-state";
  elements.cvDocxFile.disabled = true;
  try {
    const response = await fetch(
      `${getApiBaseUrl()}/api/cv/import?filename=${encodeURIComponent(file.name)}`,
      {
        method: "POST",
        headers: { "Content-Type": contentTypeForFile(file) },
        body: file,
      },
    );
    if (!response.ok) throw new Error(await readError(response));
    const payload = await response.json();
    const extraction = payload.extraccion || {};
    const warnings = Array.isArray(extraction.advertencias) ? extraction.advertencias : [];
    elements.cvImportUnclassified.textContent = warnings.join("\n");
    elements.cvImportReview.hidden = warnings.length === 0;
    elements.cvImportReview.open = warnings.length > 0;
    applyImportedProfile(payload.master_cv);
    const sectionList = [
      payload.master_cv?.experiencia?.length ? "experiencia" : null,
      payload.master_cv?.educacion?.length ? "educación" : null,
      payload.master_cv?.habilidades?.length ? "habilidades" : null,
      payload.master_cv?.idiomas?.length ? "idiomas" : null,
      payload.master_cv?.certificaciones?.length ? "certificaciones" : null,
      payload.master_cv?.secciones_adicionales?.length ? "secciones adicionales" : null,
    ].filter(Boolean);
    elements.cvImportState.textContent =
      `CV importado (${extraction.formato || "archivo"}). Secciones detectadas: ${sectionList.join(", ") || "datos personales"}. Revisa y corrige antes de guardar.`;
    elements.cvImportState.className = "profile-state is-ready";
  } catch (error) {
    elements.cvImportState.textContent = "No se pudo importar el CV.";
    elements.cvImportState.className = "profile-state is-error";
    showError(error instanceof Error ? error.message : "No se pudo importar el CV.");
  } finally {
    elements.cvDocxFile.disabled = false;
    fileInput.value = "";
  }
}

async function importJobDocx(event) {
  const fileInput = event.currentTarget;
  const [file] = fileInput.files;
  if (!file) return;
  clearError();
  if (!PROFILE_EXTENSIONS.test(file.name)) {
    elements.jobImportState.textContent =
      "Selecciona un archivo .pdf, .docx, .txt o .md. Los archivos .doc antiguos no son compatibles.";
    elements.jobImportState.className = "profile-state is-error";
    fileInput.value = "";
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    elements.jobImportState.textContent = "El documento supera el límite de 10 MB.";
    elements.jobImportState.className = "profile-state is-error";
    fileInput.value = "";
    return;
  }
  if (
    (elements.jobTitle.value.trim() ||
      elements.companyName.value.trim() ||
      elements.jobDescription.value.trim()) &&
    !window.confirm("La importación reemplazará los datos actuales de la vacante. ¿Continuar?")
  ) {
    fileInput.value = "";
    return;
  }
  elements.jobImportState.textContent = "Leyendo la vacante en el motor local…";
  elements.jobDocxFile.disabled = true;
  try {
    const response = await fetch(
      `${getApiBaseUrl()}/api/job/import?filename=${encodeURIComponent(file.name)}`,
      {
        method: "POST",
        headers: { "Content-Type": contentTypeForFile(file) },
        body: file,
      },
    );
    if (!response.ok) throw new Error(await readError(response));
    const preview = await response.json();
    if (preview.raw_description.length > Number(elements.jobDescription.maxLength)) {
      throw new Error(
        "La vacante supera el límite de 30 000 caracteres de la interfaz. No se modificaron los campos.",
      );
    }
    elements.jobTitle.value = preview.job_title || "";
    elements.companyName.value = preview.company_name || "";
    elements.jobDescription.value = preview.raw_description;
    elements.requiredSkills.value = (preview.required_skills || []).join("\n");
    elements.descriptionCount.textContent =
      `${elements.jobDescription.value.length.toLocaleString("es-MX")} / 30 000`;
    invalidateResult();
    elements.jobImportState.textContent = preview.job_title
      ? "Vacante importada. Revisa el puesto y el texto completo antes de analizar."
      : "Texto importado; no se detectó el título del puesto. Complétalo y revisa la descripción.";
    elements.jobImportState.className = "profile-state is-ready";
  } catch (error) {
    elements.jobImportState.textContent = "No se pudo importar la vacante.";
    elements.jobImportState.className = "profile-state is-error";
    showError(error instanceof Error ? error.message : "No se pudo importar la vacante.");
  } finally {
    elements.jobDocxFile.disabled = false;
    fileInput.value = "";
  }
}

function hasCurrentProfileContent() {
  return Boolean(
    elements.profileHeadline.value.trim() ||
      elements.profileSummary.value.trim() ||
      elements.profileSkills.value.trim() ||
      elements.fullName.value.trim() ||
      elements.email.value.trim() ||
      elements.profileCard.querySelector(".entry-card"),
  );
}

async function initializeLocalData() {
  try {
    renderUserSelector();
    const legacy = await readRecord("profiles", LEGACY_PROFILE_KEY);
    if (legacy?.profile) {
      const key = profileKey(activeUserId);
      const existing = await readRecord("profiles", key);
      if (!existing) {
        const converted = normalizeProfile(legacy.profile);
        await writeRecord("profiles", {
          id: key,
          userId: activeUserId,
          profile: converted,
          updatedAt: legacy.updatedAt || Date.now(),
        });
      }
    }
    await loadActiveUserProfile();
    await refreshHistory();
  } catch (error) {
    setProfileState("No se pudo abrir el almacenamiento local.", "is-error");
    showError(error instanceof Error ? error.message : "No se pudo abrir el almacenamiento local.");
  }
}

async function switchProfileUser(nextUserId) {
  if (nextUserId === activeUserId) return;
  if (
    hasCurrentProfileContent() &&
    !window.confirm(
      "Cambiar de perfil descartará los cambios no guardados del perfil actual. ¿Continuar?",
    )
  ) {
    elements.profileUserSelect.value = activeUserId;
    return;
  }
  activeUserId = nextUserId;
  localStorage.setItem(ACTIVE_USER_KEY, activeUserId);
  clearError();
  invalidateResult();
  await loadActiveUserProfile();
  await refreshHistory();
}

async function addProfileUser() {
  const currentName = users.find((user) => user.id === activeUserId)?.name || "";
  const rawName = window.prompt(
    "Nombre del nuevo perfil local:",
    `Perfil ${users.length + 1}`,
  );
  if (rawName === null) return;
  const name = rawName.trim();
  if (!name) {
    showError("El nombre del perfil no puede estar vacío.");
    return;
  }
  if (hasCurrentProfileContent() && !window.confirm(
    `Crear «${name}» descartará los cambios no guardados del perfil actual${currentName ? ` (${currentName})` : ""}. ¿Continuar?`,
  )) {
    return;
  }
  const user = { id: createId(), name };
  users.push(user);
  persistUsers();
  activeUserId = user.id;
  localStorage.setItem(ACTIVE_USER_KEY, activeUserId);
  renderUserSelector();
  invalidateResult();
  clearError();
  await loadActiveUserProfile();
  await refreshHistory();
}

Object.entries(entryDefinitions).forEach(([kind, definition]) => {
  if (!definition.addButton) return;
  definition.addButton.addEventListener("click", () => {
    definition.list.append(createEntryCard(kind));
    updateEmptyEntryState();
    setProfileState("Tienes cambios sin guardar.", "");
    invalidateResult();
  });
  definition.list.addEventListener("click", (event) => {
    const removeButton = event.target.closest("[data-remove-entry]");
    if (!removeButton) return;
    removeButton.closest(".entry-card").remove();
    updateEmptyEntryState();
    setProfileState("Tienes cambios sin guardar.", "");
    invalidateResult();
  });
});

elements.profileCard.addEventListener("input", (event) => {
  if (event.target === elements.profileJson) return;
  setProfileState("Tienes cambios sin guardar.", "");
  invalidateResult();
});

[elements.fullName, elements.email, elements.phone, elements.location, elements.linkedin, elements.portfolio, elements.github].forEach(
  (input) => {
    input.addEventListener("input", () => {
      setProfileState("Tienes cambios sin guardar.", "");
      syncContactIntoAdapted();
    });
  },
);

elements.saveProfileButton.addEventListener("click", saveProfile);
elements.clearProfileButton.addEventListener("click", clearSavedProfile);
elements.clearHistoryButton.addEventListener("click", clearHistory);
elements.applyProfileJsonButton.addEventListener("click", () => {
  clearError();
  try {
    applyImportedProfile(parseProfile(elements.profileJson.value));
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo cargar el perfil JSON.");
  }
});
elements.downloadProfileJsonButton.addEventListener("click", () => {
  clearError();
  try {
    const profile = buildProfile();
    const jsonFile = new Blob([JSON.stringify(profile, null, 2)], {
      type: "application/json",
    });
    triggerDownload(jsonFile, "master_cv.json");
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo exportar el perfil.");
  }
});
elements.cvDocxFile.addEventListener("change", importCv);
elements.jobDocxFile.addEventListener("change", importJobDocx);
elements.profileUserSelect.addEventListener("change", (event) => {
  switchProfileUser(event.currentTarget.value);
});
elements.addProfileUser.addEventListener("click", addProfileUser);
elements.profileFile.addEventListener("change", async (event) => {
  const [file] = event.currentTarget.files;
  if (!file) return;
  clearError();
  try {
    const profile = parseProfile(await file.text());
    applyImportedProfile(profile);
    document.querySelector(".json-details").open = true;
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo leer el archivo JSON.");
  }
  event.currentTarget.value = "";
});
elements.analysisForm.addEventListener("submit", (event) => {
  event.preventDefault();
  analyzeJob();
});
[elements.jobTitle, elements.companyName, elements.jobDescription, elements.requiredSkills].forEach(
  (input) => input.addEventListener("input", invalidateResult),
);
elements.jobDescription.addEventListener("input", () => {
  elements.descriptionCount.textContent =
    `${elements.jobDescription.value.length.toLocaleString("es-MX")} / 30 000`;
});
elements.summaryText.addEventListener("input", () => {
  if (state.result) {
    state.result.cv_adaptado.resumen = elements.summaryText.value || null;
    renderAdaptedJson();
  }
});
elements.exportButton.addEventListener("click", exportCv);
elements.checkApiButton.addEventListener("click", checkApiConnection);
elements.apiBaseUrl.addEventListener("change", () => {
  clearError();
  invalidateResult();
  checkApiConnection();
});

setStep(1);
updateEmptyEntryState();
checkApiConnection();
initializeLocalData();
