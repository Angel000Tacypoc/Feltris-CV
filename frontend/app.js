const DEFAULT_API_URL =
  window.location.protocol === "http:" || window.location.protocol === "https:"
    ? window.location.port === "5500"
      ? "http://127.0.0.1:8000"
      : window.location.origin
    : "http://127.0.0.1:8000";
const DATABASE_NAME = "folio-ats-local";
const DATABASE_VERSION = 1;
const PROFILE_KEY = "master";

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
  cvDocxFile: document.querySelector("#cv-docx-file"),
  cvImportState: document.querySelector("#cv-import-state"),
  cvImportReview: document.querySelector("#cv-import-review"),
  cvImportUnclassified: document.querySelector("#cv-import-unclassified"),
  jobDocxFile: document.querySelector("#job-docx-file"),
  jobImportState: document.querySelector("#job-import-state"),
  profileHeadline: document.querySelector("#profile-headline"),
  profileYears: document.querySelector("#profile-years"),
  profileSummary: document.querySelector("#profile-summary"),
  profileIndustry: document.querySelector("#profile-industry"),
  profileSkills: document.querySelector("#profile-skills"),
  experiencesList: document.querySelector("#experiences-list"),
  educationList: document.querySelector("#education-list"),
  certificationsList: document.querySelector("#certifications-list"),
  projectsList: document.querySelector("#projects-list"),
  languagesList: document.querySelector("#languages-list"),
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
  summaryEvidencePanel: document.querySelector("#summary-evidence-panel"),
  summaryEvidence: document.querySelector("#summary-evidence"),
  summaryEmpty: document.querySelector("#summary-empty"),
  achievementList: document.querySelector("#achievement-list"),
  achievementsEmpty: document.querySelector("#achievements-empty"),
  selectedCount: document.querySelector("#selected-count"),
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
  result: null,
  selectedBullets: new Set(),
  entrySequence: 0,
};

const entryDefinitions = {
  experience: {
    label: "Experiencia",
    list: elements.experiencesList,
    addButton: document.querySelector("#add-experience"),
    fields: [
      { name: "role", label: "Puesto", required: true, maxLength: 180 },
      { name: "company", label: "Empresa", required: true, maxLength: 180 },
      { name: "industry", label: "Industria", maxLength: 120 },
      { name: "start_date", label: "Fecha de inicio", date: true, hint: "Selecciona día, mes y año." },
      { name: "end_date", label: "Fecha de término", date: true, hint: "Selecciona día, mes y año." },
      { name: "bullets", label: "Logros y responsabilidades", multiline: true, fullWidth: true },
      { name: "skills_used", label: "Habilidades usadas", placeholder: "Python, liderazgo" },
    ],
  },
  education: {
    label: "Educación",
    list: elements.educationList,
    addButton: document.querySelector("#add-education"),
    fields: [
      { name: "institution", label: "Institución", required: true, maxLength: 180 },
      { name: "degree", label: "Título", maxLength: 180 },
      { name: "field", label: "Área de estudio", maxLength: 160 },
      { name: "start_year", label: "Año de inicio", number: true, min: 1900, max: 2100 },
      { name: "end_year", label: "Año de término", number: true, min: 1900, max: 2100 },
    ],
  },
  certification: {
    label: "Certificación",
    list: elements.certificationsList,
    addButton: document.querySelector("#add-certification"),
    fields: [
      { name: "name", label: "Nombre", required: true, maxLength: 180 },
    ],
  },
  project: {
    label: "Proyecto",
    list: elements.projectsList,
    addButton: document.querySelector("#add-project"),
    fields: [
      { name: "name", label: "Nombre del proyecto", required: true, maxLength: 180 },
      { name: "description", label: "Descripción", multiline: true, fullWidth: true },
      { name: "highlights", label: "Resultados o aportes", multiline: true, fullWidth: true },
      { name: "tech_stack", label: "Tecnologías", placeholder: "Python, PostgreSQL" },
      {
        name: "links",
        label: "Enlaces a proyectos o redes",
        multiline: true,
        fullWidth: true,
        hint: "Un enlace por línea: GitHub | https://github.com/usuario/proyecto. También puedes pegar solo la URL.",
      },
    ],
  },
  language: {
    label: "Idioma",
    list: elements.languagesList,
    addButton: document.querySelector("#add-language"),
    fields: [
      { name: "language", label: "Idioma", required: true, maxLength: 100 },
      { name: "proficiency", label: "Nivel", placeholder: "Ej. Intermedio", maxLength: 100 },
    ],
  },
};

const allowedProfileFields = new Set([
  "headline",
  "summary",
  "years_of_experience",
  "primary_industry",
  "skills",
  "experiences",
  "education",
  "certifications",
  "projects",
  "languages",
]);
const allowedEntryFields = {
  experience: new Set([
    "id",
    "role",
    "company",
    "industry",
    "start_date",
    "end_date",
    "is_current",
    "bullets",
    "skills_used",
  ]),
  education: new Set(["id", "institution", "degree", "field", "start_year", "end_year"]),
  certification: new Set(["name"]),
  project: new Set(["id", "name", "description", "highlights", "tech_stack", "links"]),
  language: new Set(["language", "proficiency"]),
};

const savedApiUrl = localStorage.getItem("folio-ats-api-url");
elements.apiBaseUrl.value = savedApiUrl || DEFAULT_API_URL;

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
    request.onerror = () => reject(request.error || new Error("No se pudo abrir el almacenamiento local."));
    request.onblocked = () => reject(new Error("Cierra otras pestañas de la aplicación e inténtalo de nuevo."));
  });
}

const database = openDatabase();

function readRecord(storeName, key) {
  return database.then((db) => new Promise((resolve, reject) => {
    const transaction = db.transaction(storeName, "readonly");
    const request = transaction.objectStore(storeName).get(key);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error("No se pudo leer el almacenamiento local."));
    transaction.onerror = () => reject(transaction.error || new Error("No se pudo leer el almacenamiento local."));
  }));
}

function readAllRecords(storeName) {
  return database.then((db) => new Promise((resolve, reject) => {
    const transaction = db.transaction(storeName, "readonly");
    const request = transaction.objectStore(storeName).getAll();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error("No se pudo leer el almacenamiento local."));
    transaction.onerror = () => reject(transaction.error || new Error("No se pudo leer el almacenamiento local."));
  }));
}

function writeRecord(storeName, record) {
  return database.then((db) => new Promise((resolve, reject) => {
    const transaction = db.transaction(storeName, "readwrite");
    transaction.objectStore(storeName).put(record);
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error || new Error("No se pudo guardar en el almacenamiento local."));
    transaction.onabort = () => reject(transaction.error || new Error("Se canceló el guardado local."));
  }));
}

function deleteRecord(storeName, key) {
  return database.then((db) => new Promise((resolve, reject) => {
    const transaction = db.transaction(storeName, "readwrite");
    transaction.objectStore(storeName).delete(key);
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error || new Error("No se pudo borrar del almacenamiento local."));
    transaction.onabort = () => reject(transaction.error || new Error("Se canceló el borrado local."));
  }));
}

function clearStore(storeName) {
  return database.then((db) => new Promise((resolve, reject) => {
    const transaction = db.transaction(storeName, "readwrite");
    transaction.objectStore(storeName).clear();
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error || new Error("No se pudo borrar el almacenamiento local."));
    transaction.onabort = () => reject(transaction.error || new Error("Se canceló el borrado local."));
  }));
}

function setProfileState(message, status = "") {
  elements.profileState.textContent = message;
  elements.profileState.className = `profile-state${status ? ` ${status}` : ""}`;
}

function createField(kind, definition, value = "") {
  const id = `profile-${kind}-${definition.name}-${++state.entrySequence}`;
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
    control.maxLength = 4000;
  } else {
    control.type = definition.date ? "date" : definition.number ? "number" : "text";
    if (definition.maxLength) control.maxLength = definition.maxLength;
    if (definition.min !== undefined) control.min = String(definition.min);
    if (definition.max !== undefined) control.max = String(definition.max);
  }
  if (definition.required) control.setAttribute("aria-required", "true");
  if (definition.placeholder) control.placeholder = definition.placeholder;
  const stringValue = kind === "project" && definition.name === "links" && Array.isArray(value)
    ? value.map((link) => `${link.label} | ${link.url}`).join("\n")
    : Array.isArray(value)
      ? value.join("\n")
      : value ?? "";
  if (definition.date && stringValue) {
    control.value = stringValue;
    if (control.value !== stringValue) {
      control.dataset.legacyValue = stringValue;
      control.dataset.dateTouched = "false";
      control.value = "";
    }
  } else {
    control.value = stringValue;
  }
  wrapper.append(label, control);
  if (definition.hint) {
    const hint = document.createElement("span");
    hint.className = "field-hint";
    hint.textContent = control.dataset.legacyValue
      ? `Fecha guardada: ${control.dataset.legacyValue}. Selecciona una fecha completa para actualizarla.`
      : definition.hint;
    wrapper.append(hint);
  }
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
    const fieldValue = value[field.name];
    const { wrapper, control } = createField(kind, field, fieldValue);
    if (field.name === "end_date" && value.is_current) {
      control.disabled = true;
      control.value = "";
    }
    grid.append(wrapper);
  });
  card.append(grid);

  const tools = document.createElement("div");
  tools.className = "entry-tools";
  if (kind === "experience") {
    const currentLabel = document.createElement("label");
    currentLabel.className = "entry-current";
    const currentInput = document.createElement("input");
    currentInput.type = "checkbox";
    currentInput.name = "is_current";
    currentInput.dataset.profileField = "is_current";
    currentInput.checked = Boolean(value.is_current);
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
      const emptyLabels = {
        experience: "experiencia",
        education: "estudios",
        certification: "certificaciones",
        project: "proyectos",
        language: "idiomas",
      };
      empty.textContent = `Todavía no has añadido ${emptyLabels[kind]}.`;
      definition.list.append(empty);
    } else if (hasEntries && empty) {
      empty.remove();
    }
  });
}

function renderProfileForm(profile = {}) {
  elements.profileHeadline.value = profile.headline || "";
  elements.profileYears.value = profile.years_of_experience || "";
  elements.profileSummary.value = profile.summary || "";
  elements.profileIndustry.value = profile.primary_industry || "";
  elements.profileSkills.value = Array.isArray(profile.skills) ? profile.skills.join(", ") : "";

  Object.entries(entryDefinitions).forEach(([kind, definition]) => {
    definition.list.replaceChildren();
    const key = kind === "experience"
      ? "experiences"
      : kind === "education"
        ? "education"
        : kind === "certification"
          ? "certifications"
        : kind === "project"
          ? "projects"
          : "languages";
    const entries = Array.isArray(profile[key]) ? profile[key] : [];
    entries.forEach((entry) => definition.list.append(createEntryCard(kind, entry)));
  });
  updateEmptyEntryState();
  elements.profileJson.value = JSON.stringify(profile, null, 2);
}

function getFieldValue(card, name) {
  const field = card.querySelector(`[data-profile-field="${name}"]`);
  return field ? field.value.trim() : "";
}

function splitList(value, separator = /[\n,;]+/) {
  return value.split(separator).map((part) => part.trim()).filter(Boolean);
}

function validateProjectUrl(value, context, field = null) {
  let url;
  try {
    url = new URL(value);
  } catch {
    field?.focus();
    throw new Error(`${context}: escribe una URL completa que empiece con http:// o https://.`);
  }
  if (!["http:", "https:"].includes(url.protocol)) {
    field?.focus();
    throw new Error(`${context}: solo se permiten enlaces http:// o https://.`);
  }
  return url;
}

function parseProjectLinks(card, projectIndex) {
  const field = card.querySelector('[data-profile-field="links"]');
  return field.value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, linkIndex) => {
      const separatorIndex = line.indexOf("|");
      const label = separatorIndex >= 0 ? line.slice(0, separatorIndex).trim() : "";
      const urlText = separatorIndex >= 0 ? line.slice(separatorIndex + 1).trim() : line;
      const context = `Enlace ${linkIndex + 1} del proyecto ${projectIndex + 1}`;
      const parsedUrl = validateProjectUrl(urlText, context, field);
      const linkLabel = label || parsedUrl.hostname.replace(/^www\./, "");
      if (!linkLabel || linkLabel.length > 80) {
        field.focus();
        throw new Error(`${context}: la etiqueta debe tener entre 1 y 80 caracteres.`);
      }
      return { label: linkLabel, url: urlText };
    });
}

function optionalText(value) {
  return value || null;
}

function buildEntry(kind, card, index) {
  const definition = entryDefinitions[kind];
  for (const field of definition.fields.filter((item) => item.required)) {
    const control = card.querySelector(`[data-profile-field="${field.name}"]`);
    if (!control.value.trim()) {
      control.focus();
      throw new Error(`Completa el campo «${field.label}» de ${definition.label.toLowerCase()} ${index + 1}.`);
    }
  }

  const entry = {};
  const entryId = card.dataset.entryId;
  if (entryId) entry.id = entryId;

  if (kind === "experience") {
    const isCurrent = card.querySelector('[data-profile-field="is_current"]').checked;
    entry.role = getFieldValue(card, "role");
    entry.company = getFieldValue(card, "company");
    entry.industry = optionalText(getFieldValue(card, "industry"));
    entry.start_date = optionalDateValue(card, "start_date");
    entry.end_date = isCurrent ? null : optionalDateValue(card, "end_date");
    entry.is_current = isCurrent;
    entry.bullets = splitList(getFieldValue(card, "bullets"), /\r?\n/);
    entry.skills_used = splitList(getFieldValue(card, "skills_used"));
  } else if (kind === "education") {
    entry.institution = getFieldValue(card, "institution");
    entry.degree = optionalText(getFieldValue(card, "degree"));
    entry.field = optionalText(getFieldValue(card, "field"));
    ["start_year", "end_year"].forEach((field) => {
      const rawValue = getFieldValue(card, field);
      if (rawValue) {
        const numericValue = Number(rawValue);
        const control = card.querySelector(`[data-profile-field="${field}"]`);
        if (!control.validity.valid || !Number.isInteger(numericValue)) {
          control.focus();
          throw new Error(`Revisa el año de ${definition.label.toLowerCase()} ${index + 1}.`);
        }
        entry[field] = numericValue;
      } else {
        entry[field] = null;
      }
    });
  } else if (kind === "project") {
    entry.name = getFieldValue(card, "name");
    entry.description = optionalText(getFieldValue(card, "description"));
    entry.highlights = splitList(getFieldValue(card, "highlights"), /\r?\n/);
    entry.tech_stack = splitList(getFieldValue(card, "tech_stack"));
    entry.links = parseProjectLinks(card, index);
  } else if (kind === "certification") {
    entry.name = getFieldValue(card, "name");
  } else {
    entry.language = getFieldValue(card, "language");
    entry.proficiency = optionalText(getFieldValue(card, "proficiency"));
  }
  return entry;
}

function optionalDateValue(card, fieldName) {
  const field = card.querySelector(`[data-profile-field="${fieldName}"]`);
  if (field.value) return field.value;
  if (field.dataset.legacyValue && field.dataset.dateTouched !== "true") {
    return field.dataset.legacyValue;
  }
  return null;
}

function buildProfile() {
  const yearsText = elements.profileYears.value.trim();
  if (yearsText && !elements.profileYears.validity.valid) {
    elements.profileYears.focus();
    throw new Error("Revisa los años de experiencia.");
  }

  const profile = {
    headline: optionalText(elements.profileHeadline.value.trim()),
    summary: optionalText(elements.profileSummary.value.trim()),
    years_of_experience: yearsText ? Number(yearsText) : 0,
    primary_industry: optionalText(elements.profileIndustry.value.trim()),
    skills: splitList(elements.profileSkills.value),
    experiences: [...elements.experiencesList.querySelectorAll(".entry-card")].map((card, index) =>
      buildEntry("experience", card, index)),
    education: [...elements.educationList.querySelectorAll(".entry-card")].map((card, index) =>
      buildEntry("education", card, index)),
    certifications: [...elements.certificationsList.querySelectorAll(".entry-card")].map((card, index) =>
      buildEntry("certification", card, index)),
    projects: [...elements.projectsList.querySelectorAll(".entry-card")].map((card, index) =>
      buildEntry("project", card, index)),
    languages: [...elements.languagesList.querySelectorAll(".entry-card")].map((card, index) =>
      buildEntry("language", card, index)),
  };

  const hasContent =
    profile.headline ||
    profile.summary ||
    profile.skills.length ||
    profile.experiences.length ||
    profile.education.length ||
    profile.certifications.length ||
    profile.projects.length ||
    profile.languages.length;
  if (!hasContent) {
    elements.profileHeadline.focus();
    throw new Error("Añade al menos una habilidad, experiencia, estudio, proyecto o idioma.");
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
    throw new Error(`${label} contiene campos que esta versión no reconoce: ${unknownFields.join(", ")}.`);
  }
}

function parseProfile(rawProfile) {
  if (!rawProfile.trim()) {
    throw new Error("Completa tu perfil o importa un archivo JSON.");
  }
  let profile;
  try {
    profile = JSON.parse(rawProfile);
  } catch {
    throw new Error("El perfil no es JSON válido. Revisa las comas y las comillas.");
  }
  assertKnownFields(profile, allowedProfileFields, "El perfil");
  ["headline", "summary", "primary_industry"].forEach((property) => {
    if (profile[property] !== undefined && profile[property] !== null && typeof profile[property] !== "string") {
      throw new Error(`La propiedad «${property}» debe ser texto.`);
    }
  });
  ["skills", "experiences", "education", "certifications", "projects", "languages"].forEach((property) => {
    if (profile[property] !== undefined && !Array.isArray(profile[property])) {
      throw new Error(`La propiedad «${property}» debe ser una lista.`);
    }
  });
  if (profile.skills && profile.skills.some((skill) => typeof skill !== "string")) {
    throw new Error("Cada habilidad del perfil debe ser texto.");
  }
  if (
    profile.years_of_experience !== undefined &&
    profile.years_of_experience !== null &&
    (typeof profile.years_of_experience !== "number" || profile.years_of_experience < 0)
  ) {
    throw new Error("Los años de experiencia deben ser un número igual o mayor que cero.");
  }
  const collections = [
    ["experiences", "experience"],
    ["education", "education"],
    ["certifications", "certification"],
    ["projects", "project"],
    ["languages", "language"],
  ];
  collections.forEach(([property, kind]) => {
    const entries = profile[property] ?? [];
    if (!Array.isArray(entries)) {
      throw new Error(`La propiedad «${property}» debe ser una lista.`);
    }
    entries.forEach((entry, index) => {
      assertKnownFields(entry, allowedEntryFields[kind], `${property} ${index + 1}`);
      const stringFields = {
        experience: ["id", "role", "company", "industry", "start_date", "end_date"],
        education: ["id", "institution", "degree", "field"],
        certification: ["name"],
        project: ["id", "name", "description"],
        language: ["language", "proficiency"],
      }[kind];
      stringFields.forEach((field) => {
        if (entry[field] !== undefined && entry[field] !== null && typeof entry[field] !== "string") {
          throw new Error(`${property} ${index + 1}: «${field}» debe ser texto.`);
        }
      });
      if (kind === "experience" && entry.is_current !== undefined && typeof entry.is_current !== "boolean") {
        throw new Error(`${property} ${index + 1}: «is_current» debe ser verdadero o falso.`);
      }
      if (kind === "education") {
        ["start_year", "end_year"].forEach((field) => {
          if (entry[field] !== undefined && entry[field] !== null && !Number.isInteger(entry[field])) {
            throw new Error(`${property} ${index + 1}: «${field}» debe ser un año entero.`);
          }
        });
      }
      const textLists = kind === "experience"
        ? ["bullets", "skills_used"]
        : kind === "project"
          ? ["highlights", "tech_stack"]
          : [];
      textLists.forEach((field) => {
        if (entry[field] !== undefined && (!Array.isArray(entry[field]) || entry[field].some((item) => typeof item !== "string"))) {
          throw new Error(`${property} ${index + 1}: «${field}» debe ser una lista de texto.`);
        }
      });
      if (kind === "project" && entry.links !== undefined) {
        if (!Array.isArray(entry.links)) {
          throw new Error(`${property} ${index + 1}: «links» debe ser una lista.`);
        }
        entry.links.forEach((link, linkIndex) => {
          const context = `${property} ${index + 1}, enlace ${linkIndex + 1}`;
          assertKnownFields(link, new Set(["label", "url"]), context);
          if (typeof link.label !== "string" || !link.label.trim() || link.label.length > 80) {
            throw new Error(`${context}: la etiqueta debe tener entre 1 y 80 caracteres.`);
          }
          if (typeof link.url !== "string") {
            throw new Error(`${context}: la URL debe ser texto.`);
          }
          validateProjectUrl(link.url, context);
        });
      }
    });
  });
  return profile;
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
  state.selectedBullets.clear();
  elements.resultsSection.hidden = true;
  elements.exportButton.disabled = true;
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

function getBulletKey(experienceIndex, bulletIndex) {
  return `${experienceIndex}:${bulletIndex}`;
}

function updateSelectedCount() {
  const count = state.selectedBullets.size;
  elements.selectedCount.textContent = `${count} ${count === 1 ? "incluido" : "incluidos"}`;
  elements.achievementsEmpty.hidden = state.result.matched_bullets.length !== 0;
}

function createAchievementItem(item, rank) {
  const experience = state.profile.experiences[item.experience_index];
  if (!experience || !Array.isArray(experience.bullets)) {
    throw new Error("La respuesta de la API hace referencia a una experiencia que no existe en el perfil.");
  }
  const bulletText = experience.bullets[item.bullet_index];
  if (typeof bulletText !== "string" || bulletText !== item.text) {
    throw new Error("Una viñeta de la respuesta no coincide con el perfil maestro. No se mostrará contenido alterado.");
  }

  const itemElement = document.createElement("li");
  itemElement.className = "achievement-item";
  const rankElement = document.createElement("span");
  rankElement.className = "achievement-rank";
  rankElement.setAttribute("aria-label", `Relevancia ${rank + 1}`);
  rankElement.textContent = String(rank + 1).padStart(2, "0");

  const copy = document.createElement("div");
  copy.className = "achievement-copy";
  const role = document.createElement("p");
  role.className = "achievement-role";
  [experience.role, experience.company].filter(Boolean).forEach((value) => {
    const label = document.createElement("span");
    label.textContent = value;
    role.append(label);
  });
  const sourceLabel = document.createElement("span");
  sourceLabel.className = "source-label";
  sourceLabel.textContent = "Texto fuente";
  const sourceText = document.createElement("p");
  sourceText.className = "achievement-source";
  sourceText.textContent = bulletText;
  const draftLabel = document.createElement("label");
  draftLabel.className = "source-label";
  draftLabel.textContent = "Propuesta adaptada · puedes editar";
  const draftText = document.createElement("textarea");
  draftText.className = "achievement-draft";
  draftText.rows = 3;
  draftText.maxLength = 2000;
  draftText.value = item.tailored_text || bulletText;
  draftLabel.htmlFor = `achievement-draft-${rank}`;
  draftText.id = `achievement-draft-${rank}`;
  draftText.setAttribute("aria-label", `Propuesta adaptada para: ${bulletText}`);
  draftText.addEventListener("input", () => {
    item.tailored_text = draftText.value;
  });
  const relevance = document.createElement("span");
  relevance.className = "relevance-label";
  relevance.textContent = item.tailored_text
    ? "La fuente original se conserva para comparar."
    : "Texto original seleccionado por relevancia.";
  copy.append(role, sourceLabel, sourceText, draftLabel, draftText, relevance);

  const key = getBulletKey(item.experience_index, item.bullet_index);
  const switchLabel = document.createElement("label");
  switchLabel.className = "switch-control";
  const switchInput = document.createElement("input");
  switchInput.type = "checkbox";
  switchInput.checked = true;
  switchInput.setAttribute("aria-label", `Incluir logro: ${bulletText}`);
  const switchTrack = document.createElement("span");
  switchTrack.className = "switch-track";
  switchTrack.setAttribute("aria-hidden", "true");
  const switchText = document.createElement("span");
  switchText.textContent = "Incluir";
  switchLabel.append(switchInput, switchTrack, switchText);

  state.selectedBullets.add(key);
  switchInput.addEventListener("change", () => {
    if (switchInput.checked) state.selectedBullets.add(key);
    else state.selectedBullets.delete(key);
    itemElement.classList.toggle("is-excluded", !switchInput.checked);
    updateSelectedCount();
  });

  itemElement.append(rankElement, copy, switchLabel);
  return itemElement;
}

function renderResult(result, job) {
  if (!result || !result.content) throw new Error("La API devolvió una respuesta incompleta.");
  state.result = result;
  state.selectedBullets.clear();

  const score = Math.max(0, Math.min(100, Number(result.initial_match_score) || 0));
  elements.scoreValue.textContent = String(Math.round(score));
  elements.scoreRing.style.setProperty("--score-angle", `${score * 3.6}deg`);
  elements.scoreRing.setAttribute("aria-label", `Afinidad estimada: ${Math.round(score)} por ciento`);
  elements.resultJobLabel.textContent = job.company_name
    ? `${job.job_title} · ${job.company_name}`
    : job.job_title;

  const matched = Array.isArray(result.matched_keywords) ? result.matched_keywords : [];
  const missing = Array.isArray(result.missing_keywords) ? result.missing_keywords : [];
  elements.matchedCount.textContent = String(matched.length);
  elements.missingCount.textContent = String(missing.length);
  appendTokens(elements.matchedKeywords, matched, "Sin coincidencias detectadas.");
  appendTokens(elements.missingKeywords, missing, "No hay palabras faltantes.");

  const summary = result.content.summary || "";
  elements.summaryText.value = summary;
  elements.summaryText.hidden = false;
  elements.summaryEmpty.hidden = Boolean(summary);
  const summarySource = result.summary_source || "";
  elements.summarySource.textContent = summarySource;
  elements.summarySource.hidden = !summarySource;
  elements.summarySourceLabel.hidden = !summarySource;
  const summaryEvidence = Array.isArray(result.summary_evidence)
    ? result.summary_evidence.map((item) => item.text)
    : [];
  elements.summaryEvidence.replaceChildren();
  summaryEvidence.forEach((text) => {
    const item = document.createElement("li");
    item.textContent = text;
    elements.summaryEvidence.append(item);
  });
  elements.summaryEvidencePanel.hidden = summaryEvidence.length === 0;

  elements.achievementList.replaceChildren();
  const bulletMatches = Array.isArray(result.matched_bullets) ? result.matched_bullets : [];
  bulletMatches.forEach((item, index) => {
    elements.achievementList.append(createAchievementItem(item, index));
  });
  elements.achievementsEmpty.hidden = bulletMatches.length > 0;
  updateSelectedCount();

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
    elements.resultsStale.hidden = true;
    setBusy(true, "Analizando la vacante", "Fragmentando el texto y comparando tu perfil.");
    scrollToElement(elements.loadingPanel, "nearest");
    const response = await postJson("/api/cv/tailor", {
      master_profile: profile,
      job_description: job,
    });
    const result = await response.json();
    renderResult(result, job);
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo analizar la vacante.");
  } finally {
    setBusy(false, "", "");
  }
}

function buildExportPayload() {
  const profile = getProfile();
  const job = buildJobDescription();
  const fullName = elements.fullName.value.trim();
  const email = elements.email.value.trim();
  if (!fullName) {
    elements.fullName.focus();
    throw new Error("Escribe el nombre que aparecerá en el CV.");
  }
  if (!email || !elements.email.checkValidity()) {
    elements.email.focus();
    throw new Error("Escribe un correo de contacto válido.");
  }

  const selectedBullets = [...state.selectedBullets].map((key) => {
    const [experienceIndex, bulletIndex] = key.split(":").map(Number);
    return { experience_index: experienceIndex, bullet_index: bulletIndex };
  });
  const format = document.querySelector('input[name="export-format"]:checked').value;
  return {
    master_profile: profile,
    job_description: job,
    tailored_result: state.result,
    pii_profile: {
      full_name: fullName,
      email,
      phone: elements.phone.value.trim() || null,
      location_text: elements.location.value.trim() || null,
      linkedin_url: elements.linkedin.value.trim() || null,
      portfolio_url: elements.portfolio.value.trim() || null,
      github_url: elements.github.value.trim() || null,
    },
    format,
    selected_bullets: selectedBullets,
  };
}

function triggerDownload(file, filename) {
  const downloadUrl = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = downloadUrl;
  link.download = filename;
  document.body.append(link);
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
    metadata.textContent = `${record.format.toUpperCase()} · ${formatHistoryDate(record.createdAt)} · Compatibilidad ${record.score}%`;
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
  renderHistory(records);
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
    setBusy(true, "Preparando tu archivo", `Generando una versión lineal en ${payload.format.toUpperCase()}.`);
    const response = await postJson("/api/cv/export", payload);
    const file = await response.blob();
    const fileName = `CV_Adaptado_ATS.${payload.format}`;
    triggerDownload(file, fileName);
    setApiStatus("CV descargado", "online");
    elements.loadingTitle.textContent = "Descarga lista";
    elements.loadingMessage.textContent = "El archivo se generó con el contenido que seleccionaste.";

    if (elements.saveExportHistory.checked) {
      const createdAt = Date.now();
      const record = {
        id: crypto.randomUUID ? crypto.randomUUID() : `${createdAt}-${Math.random().toString(16).slice(2)}`,
        file,
        fileName,
        format: payload.format,
        jobTitle: payload.job_description.job_title,
        company: payload.job_description.company_name,
        score: Math.round(state.result.initial_match_score),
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
    await writeRecord("profiles", {
      id: PROFILE_KEY,
      profile,
      updatedAt: Date.now(),
    });
    setProfileState("Perfil guardado en este navegador.", "is-ready");
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("Completa")) {
      showError(error.message);
    } else {
      showError(error instanceof Error ? error.message : "No se pudo guardar el perfil.");
    }
  }
}

async function clearSavedProfile() {
  if (!window.confirm("¿Borrar el perfil guardado de este navegador?")) return;
  try {
    await deleteRecord("profiles", PROFILE_KEY);
    renderProfileForm({});
    state.profile = null;
    invalidateResult();
    setProfileState("Perfil guardado borrado.", "");
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo borrar el perfil.");
  }
}

async function clearHistory() {
  if (!window.confirm("¿Borrar permanentemente todos los CV guardados en este navegador?")) return;
  try {
    await clearStore("history");
    await refreshHistory();
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo borrar el historial.");
  }
}

function importedLineText(line) {
  return String(line.text || "").trim();
}

function stripImportedBullet(text) {
  return text.replace(/^\s*(?:[-*•▪]\s+|\d+[.)]\s+)/, "").trim();
}

function splitImportedHeading(text) {
  const parts = text.split(/\s+\|\s+/, 2);
  return parts.length === 2 ? parts : [text, ""];
}

function groupImportedExperiences(lines) {
  const experiences = [];
  let current = null;
  const startExperience = (heading) => {
    const [role, company] = splitImportedHeading(heading);
    current = { role, company, bullets: [] };
  };
  const saveCurrent = () => {
    if (current && (current.role || current.company || current.bullets.length)) {
      experiences.push(current);
    }
  };

  lines.forEach((line) => {
    const text = importedLineText(line);
    if (!text) return;
    if (line.is_bullet || /^\s*(?:[-*•▪]\s+|\d+[.)]\s+)/.test(text)) {
      if (!current) current = { role: "", company: "", bullets: [] };
      current.bullets.push(stripImportedBullet(text));
      return;
    }
    if (!current) {
      startExperience(text);
    } else if (current.bullets.length || (current.role && current.company)) {
      saveCurrent();
      startExperience(text);
    } else if (!current.role) {
      startExperience(text);
    } else if (!current.company) {
      current.company = text;
    } else {
      current.bullets.push(text);
    }
  });
  saveCurrent();
  return experiences;
}

function isStandaloneHttpUrl(text) {
  try {
    return ["http:", "https:"].includes(new URL(text).protocol);
  } catch {
    return false;
  }
}

function groupImportedProjects(lines) {
  const projects = [];
  let current = null;
  const startProject = (name) => {
    current = { name, description: [], highlights: [], tech_stack: [], links: [] };
  };
  const saveCurrent = () => {
    if (current && (current.name || current.description.length || current.highlights.length)) {
      current.description = current.description.join("\n") || null;
      projects.push(current);
    }
  };

  lines.forEach((line) => {
    const text = importedLineText(line);
    if (!text) return;
    if (line.is_bullet || /^\s*(?:[-*•▪]\s+|\d+[.)]\s+)/.test(text)) {
      if (!current) startProject("");
      current.highlights.push(stripImportedBullet(text));
      return;
    }
    if (!current) {
      startProject(text);
    } else if (current.highlights.length) {
      saveCurrent();
      startProject(text);
    } else if (isStandaloneHttpUrl(text)) {
      const url = new URL(text);
      current.links.push({ label: url.hostname.replace(/^www\./, ""), url: text });
    } else {
      current.description.push(text);
    }
  });
  saveCurrent();
  return projects;
}

function mapImportedProfile(preview) {
  const sectionTexts = (section) => (preview[section] || [])
    .map(importedLineText)
    .filter(Boolean);
  const preamble = sectionTexts("preamble");
  const skills = sectionTexts("skills").flatMap((line) => splitList(stripImportedBullet(line)));
  const education = sectionTexts("education").map((line) => {
    const [institution, degree] = splitImportedHeading(line);
    return { institution, degree: degree || null };
  });
  const languages = sectionTexts("languages").map((line) => {
    const [language, proficiency] = splitImportedHeading(line);
    return { language, proficiency: proficiency || null };
  });

  return {
    headline: preamble.length > 1 ? preamble[1] : null,
    summary: sectionTexts("summary").join("\n") || null,
    years_of_experience: 0,
    primary_industry: null,
    skills,
    experiences: groupImportedExperiences(preview.experience || []),
    education,
    certifications: sectionTexts("certifications").map((line) => ({
      name: stripImportedBullet(line),
    })),
    projects: groupImportedProjects(preview.projects || []),
    languages,
  };
}

function getProfileSuggestionSections(profile) {
  if (!profile) return [];
  const sections = [];
  if (
    profile.headline ||
    profile.summary ||
    profile.primary_industry ||
    profile.years_of_experience
  ) sections.push("summary");
  if (profile.skills?.length) sections.push("skills");
  if (profile.experiences?.length) sections.push("experience");
  if (profile.education?.length) sections.push("education");
  if (profile.certifications?.length) sections.push("certifications");
  if (profile.projects?.length) sections.push("projects");
  if (profile.languages?.length) sections.push("languages");
  return sections;
}

function mergeProfileSuggestion(suggestion, fallback) {
  const profile = { ...fallback };
  Object.entries(suggestion || {}).forEach(([key, value]) => {
    if (Array.isArray(value)) {
      if (value.length) profile[key] = value;
    } else if (typeof value === "string") {
      if (value.trim()) profile[key] = value;
    } else if (typeof value === "number") {
      if (value > 0) profile[key] = value;
    }
  });
  return profile;
}

function normalizeImportedLabel(value) {
  return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
}

function extractImportedContact(preview) {
  const contactValues = {};
  const contactLabels = {
    nombre: "full_name",
    "nombre completo": "full_name",
    telefono: "phone",
    celular: "phone",
    phone: "phone",
    ubicacion: "location",
    location: "location",
    correo: "email",
    "correo electronico": "email",
    email: "email",
    "e mail": "email",
    linkedin: "linkedin",
    github: "github",
    portafolio: "portfolio",
    "portafolio web": "portfolio",
    portfolio: "portfolio",
    website: "portfolio",
  };
  const lines = [...(preview.preamble || []), ...(preview.contact || [])]
    .map(importedLineText)
    .filter(Boolean);
  const emailPattern = /\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b/i;
  const isContactValue = (text) =>
    emailPattern.test(text) ||
    /https?:\/\/\S+/i.test(text) ||
    /^\+?[\d(][\d\s().-]{6,}$/.test(text);

  lines.forEach((text) => {
    const separatorIndex = text.indexOf(":");
    if (separatorIndex < 0) return;
    const label = normalizeImportedLabel(text.slice(0, separatorIndex));
    const field = contactLabels[label];
    const value = text.slice(separatorIndex + 1).trim();
    if (field && value) contactValues[field] = value;
  });

  const emailLine = lines.find((line) => emailPattern.test(line));
  if (!contactValues.email && emailLine) {
    contactValues.email = emailLine.match(emailPattern)[0];
  }
  const nameCandidate = lines.find((line) => {
    const label = normalizeImportedLabel(line.split(":", 1)[0]);
    return (
      !contactLabels[label] &&
      !isContactValue(line) &&
      !emailPattern.test(line) &&
      !/https?:\/\//i.test(line)
    );
  });
  if (!contactValues.full_name && nameCandidate) {
    contactValues.full_name = nameCandidate;
  }

  ["linkedin", "github", "portfolio"].forEach((field) => {
    if (contactValues[field] && !isStandaloneHttpUrl(contactValues[field])) {
      delete contactValues[field];
    }
  });
  return contactValues;
}

function fillImportedContact(values) {
  const fields = {
    full_name: elements.fullName,
    email: elements.email,
    phone: elements.phone,
    location: elements.location,
    linkedin: elements.linkedin,
    portfolio: elements.portfolio,
    github: elements.github,
  };
  Object.entries(fields).forEach(([key, field]) => {
    if (values[key] && !field.value.trim()) field.value = values[key];
  });
}

function hasCurrentProfileContent() {
  return Boolean(
    elements.profileHeadline.value.trim() ||
    elements.profileYears.value.trim() ||
    elements.profileSummary.value.trim() ||
    elements.profileIndustry.value.trim() ||
    elements.profileSkills.value.trim() ||
    elements.certificationsList.querySelector(".entry-card") ||
    elements.profileCard.querySelector(".entry-card"),
  );
}

async function importDocx(event) {
  const fileInput = event.currentTarget;
  const [file] = fileInput.files;
  if (!file) return;
  clearError();

  if (!file.name.toLowerCase().endsWith(".docx")) {
    setProfileState("Selecciona un documento .docx. Los archivos .doc no son compatibles.", "is-error");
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
    !window.confirm("La importación reemplazará el contenido actual del formulario, pero no guardará cambios hasta que pulses «Guardar perfil». ¿Continuar?")
  ) {
    fileInput.value = "";
    return;
  }

  elements.cvImportState.textContent = "Leyendo el documento en el motor local…";
  elements.cvDocxFile.disabled = true;
  try {
    const response = await fetch(`${getApiBaseUrl()}/api/cv/import`, {
      method: "POST",
      headers: {
        "Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      },
      body: file,
    });
    if (!response.ok) throw new Error(await readError(response));
    const preview = await response.json();
    const unclassified = (preview.unclassified || []).map(importedLineText).filter(Boolean);
    elements.cvImportUnclassified.textContent = unclassified.join("\n");
    elements.cvImportReview.hidden = unclassified.length === 0;
    elements.cvImportReview.open = unclassified.length > 0;

    const profileSuggestion = preview.profile_suggestion || null;
    const detectedSections = [...new Set([
      ...(preview.detected_sections || []),
      ...getProfileSuggestionSections(profileSuggestion),
    ])];
    const importedContact = extractImportedContact(preview);
    fillImportedContact(importedContact);
    const profileSections = detectedSections.filter((section) => section !== "contact");
    if (!profileSections.length) {
      if (preview.profile_import_error) {
        elements.cvImportState.textContent = preview.profile_import_error;
        elements.cvImportState.className = "profile-state is-error";
        return;
      }
      if (Object.keys(importedContact).length) {
        elements.cvImportState.textContent =
          "Datos de contacto sugeridos en los campos de exportación. Revísalos; el perfil no se modificó.";
        elements.cvImportState.className = "profile-state is-ready";
        return;
      }
      elements.cvImportState.textContent =
        "No se reconocieron encabezados estándar. No cambiamos el formulario; revisa el texto sin clasificar.";
      elements.cvImportState.className = "profile-state is-error";
      return;
    }
    const hasExtractedContent = profileSections.some(
      (section) => Array.isArray(preview[section]) && preview[section].length > 0,
    ) || getProfileSuggestionSections(profileSuggestion).length > 0;
    if (!hasExtractedContent) {
      elements.cvImportState.textContent =
        "Se encontraron encabezados, pero no contenido para importar. No cambiamos el formulario.";
      elements.cvImportState.className = "profile-state is-error";
      return;
    }

    const labels = {
      contact: "contacto",
      summary: "resumen",
      skills: "habilidades",
      experience: "experiencia",
      education: "educación",
      certifications: "certificaciones",
      projects: "proyectos",
      languages: "idiomas",
    };
    const fallbackProfile = mapImportedProfile(preview);
    const importedProfile = mergeProfileSuggestion(profileSuggestion, fallbackProfile);
    if (hasExtractedContent) applyImportedProfile(importedProfile);
    const sectionList = detectedSections.map((section) => labels[section] || section).join(", ");
    if (preview.profile_import_error) {
      elements.cvImportState.textContent =
        `Ollama no pudo completar la extracción; se cargó el resultado por reglas. ${preview.profile_import_error} Revisa los campos antes de guardar.`;
      elements.cvImportState.className = "profile-state is-error";
    } else if (profileSuggestion) {
      elements.cvImportState.textContent =
        `Ollama propuso un perfil. Secciones detectadas: ${sectionList}. Revisa y corrige los campos antes de guardar.`;
      elements.cvImportState.className = "profile-state is-ready";
    } else {
      elements.cvImportState.textContent =
        `Se detectaron secciones: ${sectionList}. Revisa y corrige los campos antes de guardar.`;
      elements.cvImportState.className = "profile-state is-ready";
    }
    if (unclassified.length) elements.cvImportReview.open = true;
  } catch (error) {
    elements.cvImportState.textContent = "No se pudo importar el documento DOCX.";
    elements.cvImportState.className = "profile-state is-error";
    showError(error instanceof Error ? error.message : "No se pudo importar el documento DOCX.");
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

  if (!file.name.toLowerCase().endsWith(".docx")) {
    elements.jobImportState.textContent = "Selecciona un documento .docx. Los archivos .doc no son compatibles.";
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
    (elements.jobTitle.value.trim() || elements.companyName.value.trim() || elements.jobDescription.value.trim()) &&
    !window.confirm("La importación reemplazará los datos actuales de la vacante. ¿Continuar?")
  ) {
    fileInput.value = "";
    return;
  }

  elements.jobImportState.textContent = "Leyendo la vacante en el motor local…";
  elements.jobDocxFile.disabled = true;
  try {
    const response = await fetch(`${getApiBaseUrl()}/api/job/import`, {
      method: "POST",
      headers: {
        "Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      },
      body: file,
    });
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
    elements.jobImportState.textContent = "No se pudo importar la vacante DOCX.";
    elements.jobImportState.className = "profile-state is-error";
    showError(error instanceof Error ? error.message : "No se pudo importar la vacante DOCX.");
  } finally {
    elements.jobDocxFile.disabled = false;
    fileInput.value = "";
  }
}

function applyImportedProfile(profile) {
  renderProfileForm(profile);
  invalidateResult();
  const profileContent = [
    profile.headline,
    profile.summary,
    profile.primary_industry,
    ...(profile.skills || []),
    ...(profile.experiences || []).map((item) => `${item.role || ""} ${item.company || ""} ${(item.bullets || []).join(" ")}`),
    ...(profile.education || []).map((item) => `${item.institution || ""} ${item.degree || ""}`),
    ...(profile.certifications || []).map((item) => item.name || ""),
    ...(profile.projects || []).map((item) => `${item.name || ""} ${item.description || ""}`),
    ...(profile.languages || []).map((item) => `${item.language || ""} ${item.proficiency || ""}`),
  ].some((value) => Boolean(value));
  if (!profileContent) {
    setProfileState("Perfil importado. Añade información antes de analizar.", "is-error");
    return;
  }
  setProfileState("Perfil importado. Revisa la información y guárdalo para conservarlo.", "is-ready");
}

async function initializeLocalData() {
  try {
    const savedProfile = await readRecord("profiles", PROFILE_KEY);
    if (savedProfile?.profile) {
      renderProfileForm(savedProfile.profile);
      state.profile = savedProfile.profile;
      setProfileState("Perfil guardado cargado desde este navegador.", "is-ready");
    } else {
      updateEmptyEntryState();
    }
    await refreshHistory();
  } catch (error) {
    setProfileState("No se pudo abrir el almacenamiento local.", "is-error");
    showError(error instanceof Error ? error.message : "No se pudo abrir el almacenamiento local.");
  }
}

Object.entries(entryDefinitions).forEach(([kind, definition]) => {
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
  if (event.target.type === "date") event.target.dataset.dateTouched = "true";
  setProfileState("Tienes cambios sin guardar.", "");
  invalidateResult();
});
elements.profileCard.addEventListener("change", (event) => {
  if (event.target.matches('[data-profile-field="is_current"]')) {
    const card = event.target.closest(".entry-card");
    const endDate = card.querySelector('[data-profile-field="end_date"]');
    endDate.disabled = event.target.checked;
    if (event.target.checked) endDate.value = "";
  }
});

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
    const jsonFile = new Blob([JSON.stringify(profile, null, 2)], { type: "application/json" });
    triggerDownload(jsonFile, "master_profile.json");
  } catch (error) {
    showError(error instanceof Error ? error.message : "No se pudo exportar el perfil.");
  }
});
elements.cvDocxFile.addEventListener("change", importDocx);
elements.jobDocxFile.addEventListener("change", importJobDocx);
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
[
  elements.jobTitle,
  elements.companyName,
  elements.jobDescription,
  elements.requiredSkills,
].forEach((input) => input.addEventListener("input", invalidateResult));
elements.jobDescription.addEventListener("input", () => {
  elements.descriptionCount.textContent =
    `${elements.jobDescription.value.length.toLocaleString("es-MX")} / 30 000`;
});
elements.summaryText.addEventListener("input", () => {
  if (state.result) state.result.content.summary = elements.summaryText.value;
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
