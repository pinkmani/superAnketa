// Сайт ходит в два сервиса: анкеты на порту 8000 и отчёт на порту 8001.
const API = "http://localhost:8000";
const REPORTS = "http://localhost:8001";

const app = document.querySelector("#app");
// что сейчас введено в поиске и какую анкету редактируем
const state = {
  query: "",
  filter: "",
  editing: null,
  // пока запрос не закончился, повторное нажатие не должно слать второй ответ
  sending: false,
};

document.querySelector("#home").addEventListener("click", () => {
  loadList();
});

// кнопки на странице появляются заново, поэтому слушаем клики на всём блоке
app.addEventListener("click", onClick);
app.addEventListener("change", onChange);
app.addEventListener("submit", onSubmit);

loadList();

// иначе текст из базы может сломать разметку
function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDate(value) {
  return new Date(value).toLocaleString("ru-RU");
}

async function api(base, path, options = {}) {
  let response;
  try {
    response = await fetch(base + path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new Error("Сервис недоступен. Запустите контейнеры командой docker compose up.");
  }
  // при удалении сервер отвечает 204 и тела нет
  if (response.status === 204) {
    return null;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(errorText(data));
  }
  return data;
}

// собираем текст ошибки: общее сообщение и список полей
function errorText(data) {
  const parts = [];
  if (typeof data.detail === "string") {
    parts.push(data.detail);
  }
  if (Array.isArray(data.errors)) {
    parts.push(...data.errors);
  }
  return parts.join("\n") || "Запрос не выполнен";
}

function show(html) {
  app.innerHTML = html;
}

async function loadList() {
  show(`<p class="muted">Загрузка списка...</p>`);
  const params = new URLSearchParams();
  if (state.query.trim()) {
    params.set("q", state.query.trim());
  }
  if (state.filter) {
    params.set("has_responses", state.filter);
  }
  const query = params.toString();
  try {
    const surveys = await api(API, `/surveys${query ? `?${query}` : ""}`);
    renderList(surveys, "");
  } catch (error) {
    // список пустой, но ошибку всё равно показываем
    renderList([], error.message);
  }
}

function renderList(surveys, error) {
  const cards = surveys.length
    ? surveys.map((survey) => `
        <article class="card">
          <h2>${esc(survey.title)}</h2>
          <p>${esc(survey.description)}</p>
          <p class="muted">Вопросов: ${survey.questions.length}. Ответов: ${survey.response_count}.</p>
          <div class="row">
            <button type="button" class="button" data-action="open" data-id="${esc(survey.id)}">Открыть</button>
            <button type="button" class="button-quiet" data-action="edit" data-id="${esc(survey.id)}">Изменить</button>
            <button type="button" class="button-danger" data-action="delete" data-id="${esc(survey.id)}">Удалить</button>
          </div>
        </article>
      `).join("")
    : `<p class="muted">Анкет нет.</p>`;
  show(`
    <div class="stack">
      ${error ? `<p class="banner banner-error">${esc(error)}</p>` : ""}
      <form id="filters" class="row search">
        <input type="search" name="q" value="${esc(state.query)}" placeholder="Поиск по названию и описанию">
        <select name="filter">
          <option value="" ${state.filter === "" ? "selected" : ""}>Все</option>
          <option value="true" ${state.filter === "true" ? "selected" : ""}>С ответами</option>
          <option value="false" ${state.filter === "false" ? "selected" : ""}>Без ответов</option>
        </select>
        <button class="button" type="submit">Найти</button>
        <button class="button" type="button" data-action="create">Новая анкета</button>
      </form>
      ${cards}
    </div>
  `);
}

function blankQuestion(type) {
  return {
    text: "",
    type,
    // у выбора сразу два пустых варианта, меньше сервер не примет
    options: type === "single_choice" ? ["", ""] : [],
  };
}

function renderEditor(message) {
  const editing = state.editing;
  const locked = editing.locked;
  const questions = editing.questions.map((question, index) => {
    const disabled = locked ? "disabled" : "";
    const options = question.type === "single_choice"
      ? `<div class="stack">
          ${question.options.map((option, optionIndex) => `
            <div class="option-row">
              <input name="option" value="${esc(option)}" placeholder="Вариант" ${disabled}>
              ${locked ? "" : `<button type="button" class="button-quiet" data-action="remove-option" data-question="${index}" data-option="${optionIndex}">Убрать</button>`}
            </div>
          `).join("")}
          ${locked ? "" : `<button type="button" class="button-quiet" data-action="add-option" data-question="${index}">Добавить вариант</button>`}
        </div>`
      : "";
    return `
      <fieldset class="question">
        <legend>Вопрос ${index + 1}</legend>
        <label class="stack">Текст
          <textarea name="text" ${disabled}>${esc(question.text)}</textarea>
        </label>
        <label class="stack">Тип
          <select name="type" data-question="${index}" ${disabled}>
            <option value="text" ${question.type === "text" ? "selected" : ""}>Свободный текст</option>
            <option value="single_choice" ${question.type === "single_choice" ? "selected" : ""}>Один вариант из списка</option>
          </select>
        </label>
        ${options}
        ${locked ? "" : `<button type="button" class="button-danger" data-action="remove-question" data-question="${index}">Удалить вопрос</button>`}
      </fieldset>
    `;
  }).join("");
  show(`
    <form id="editor" class="stack panel">
      <h2>${editing.id ? "Изменение анкеты" : "Новая анкета"}</h2>
      ${message ? `<p class="banner banner-error">${esc(message)}</p>` : ""}
      ${locked ? `<p class="muted">Ответы уже есть, поэтому вопросы менять нельзя. Название и описание сохранить можно.</p>` : ""}
      <label class="stack">Название
        <input name="title" type="text" value="${esc(editing.title)}" required>
      </label>
      <label class="stack">Описание
        <textarea name="description" required>${esc(editing.description)}</textarea>
      </label>
      ${questions}
      ${locked ? "" : `
        <div class="row">
          <button type="button" class="button-quiet" data-action="add-question" data-type="text">Добавить текстовый вопрос</button>
          <button type="button" class="button-quiet" data-action="add-question" data-type="single_choice">Добавить вопрос с вариантами</button>
        </div>
      `}
      <div class="row">
        <button class="button" type="submit">Сохранить</button>
        <button class="button-quiet" type="button" data-action="cancel">Отмена</button>
      </div>
    </form>
  `);
}

// перед перерисовкой забираем то, что уже набрали в форме
function readEditor() {
  const form = document.querySelector("#editor");
  const questions = [...form.querySelectorAll(".question")].map((block) => {
    const type = block.querySelector("[name=type]").value;
    return {
      text: block.querySelector("[name=text]").value,
      type,
      options: type === "single_choice"
        ? [...block.querySelectorAll("[name=option]")].map((input) => input.value)
        : [],
    };
  });
  state.editing = {
    ...state.editing,
    title: form.title.value,
    description: form.description.value,
    questions,
  };
}

function payloadFromEditor() {
  return {
    title: state.editing.title.trim(),
    description: state.editing.description.trim(),
    questions: state.editing.questions.map((question) => {
      if (question.type === "text") {
        return { text: question.text.trim(), type: "text" };
      }
      return {
        text: question.text.trim(),
        type: "single_choice",
        // пустые варианты не отправляем
        options: question.options.map((option) => option.trim()).filter(Boolean),
      };
    }),
  };
}

function renderSurvey(survey, responses, report, reportError, message, formError) {
  const form = survey.questions.map((question) => {
    if (question.type === "text") {
      return `
        <label class="stack">${esc(question.text)}
          <textarea name="answer" data-question-id="${esc(question.id)}" required></textarea>
        </label>
      `;
    }
    const radios = question.options.map((option) => `
      <label class="radio">
        <input type="radio" name="q-${esc(question.id)}" value="${esc(option)}" required>
        <span>${esc(option)}</span>
      </label>
    `).join("");
    return `<fieldset><legend>${esc(question.text)}</legend><div class="stack">${radios}</div></fieldset>`;
  }).join("");

  const answerCards = responses.length
    ? responses.map((response) => `
        <article class="card">
          <p class="muted">${esc(formatDate(response.submitted_at))}</p>
          <ul class="answers">
            ${response.answers.map((answer) => {
              const question = survey.questions.find((item) => item.id === answer.question_id);
              return `<li class="answer"><span>${esc(question ? question.text : "Вопрос")}</span><b>${esc(answer.value)}</b></li>`;
            }).join("")}
          </ul>
        </article>
      `).join("")
    : `<p class="muted">Пока никто не заполнил анкету.</p>`;

  let reportHtml = "";
  if (reportError) {
    reportHtml = `<p class="banner banner-error">${esc(reportError)}</p>`;
  } else if (!report.questions.length) {
    reportHtml = `<p class="muted">В анкете нет вопросов с выбором варианта.</p>`;
  } else {
    reportHtml = report.questions.map((question) => {
      // ширина полоски относительно самого частого варианта
      const max = Math.max(...question.options.map((option) => option.count), 1);
      return `
        <article class="card">
          <h3>${esc(question.text)}</h3>
          <div class="stack">
            ${question.options.map((option) => `
              <div class="bar-row">
                <span>${esc(option.value)}</span>
                <span class="bar"><span style="width: ${(option.count / max) * 100}%"></span></span>
                <b>${option.count}</b>
              </div>
            `).join("")}
          </div>
        </article>
      `;
    }).join("");
  }

  show(`
    <div class="stack">
      ${message ? `<p class="banner banner-ok">${esc(message)}</p>` : ""}
      ${formError ? `<p class="banner banner-error">${esc(formError)}</p>` : ""}
      <section class="panel">
        <div class="row spread">
          <h2>${esc(survey.title)}</h2>
          <button type="button" class="button-quiet" data-action="edit" data-id="${esc(survey.id)}">Изменить</button>
        </div>
        <p>${esc(survey.description)}</p>
        <p class="muted">Ответов: ${survey.response_count}.</p>
      </section>
      <form id="fill" class="stack panel" data-id="${esc(survey.id)}">
        <h2>Заполнить</h2>
        ${form}
        <button class="button" type="submit"${state.sending ? " disabled" : ""}>${state.sending ? "Отправка..." : "Отправить"}</button>
      </form>
      <section class="stack">
        <h2>Ответы</h2>
        ${answerCards}
      </section>
      <section class="stack">
        <h2>Отчёт по вариантам</h2>
        ${reportHtml}
      </section>
    </div>
  `);
}

async function openSurvey(id, message, formError) {
  show(`<p class="muted">Загрузка анкеты...</p>`);
  try {
    const survey = await api(API, `/surveys/${id}`);
    const responses = await api(API, `/surveys/${id}/responses`);
    let report = { questions: [] };
    let reportError = "";
    try {
      // отчёт с другого порта, если он не ответил — анкету всё равно показываем
      report = await api(REPORTS, `/reports/${id}`);
    } catch (error) {
      reportError = error.message;
    }
    renderSurvey(survey, responses, report, reportError, message || "", formError || "");
  } catch (error) {
    show(`<p class="banner banner-error">${esc(error.message)}</p>`);
  }
}

async function openEditor(id) {
  // без id открываем пустую форму новой анкеты
  if (!id) {
    state.editing = {
      id: null,
      title: "",
      description: "",
      questions: [blankQuestion("text")],
      locked: false,
    };
    renderEditor("");
    return;
  }
  show(`<p class="muted">Загрузка анкеты...</p>`);
  try {
    const survey = await api(API, `/surveys/${id}`);
    state.editing = {
      id: survey.id,
      title: survey.title,
      description: survey.description,
      locked: survey.response_count > 0,
      questions: survey.questions.map((question) => ({
        text: question.text,
        type: question.type,
        options: question.options ? [...question.options] : [],
      })),
    };
    renderEditor("");
  } catch (error) {
    show(`<p class="banner banner-error">${esc(error.message)}</p>`);
  }
}

async function saveEditor() {
  readEditor();
  const payload = payloadFromEditor();
  try {
    // если id уже есть — это правка, иначе создание
    const saved = state.editing.id
      ? await api(API, `/surveys/${state.editing.id}`, { method: "PUT", body: JSON.stringify(payload) })
      : await api(API, "/surveys", { method: "POST", body: JSON.stringify(payload) });
    state.editing = null;
    await openSurvey(saved.id, "Анкета сохранена.");
  } catch (error) {
    renderEditor(error.message);
  }
}

async function submitAnswers(form) {
  if (state.sending) {
    return;
  }
  state.sending = true;
  const id = form.dataset.id;
  const answers = [];
  // текстовые вопросы лежат в textarea с id вопроса
  for (const question of form.querySelectorAll("[data-question-id]")) {
    answers.push({ question_id: question.dataset.questionId, value: question.value.trim() });
  }
  // у вариантов имя радиокнопки вида q-<id>, первые два символа отрезаем
  for (const field of form.querySelectorAll("fieldset")) {
    const checked = field.querySelector("input:checked");
    const name = field.querySelector("input")?.name || "";
    answers.push({ question_id: name.slice(2), value: checked ? checked.value : "" });
  }
  if (answers.some((answer) => !answer.value)) {
    state.sending = false;
    await openSurvey(id, "", "Ответьте на все вопросы.");
    return;
  }
  const button = form.querySelector("button[type=submit]");
  if (button) {
    button.disabled = true;
    button.textContent = "Отправка...";
  }
  try {
    await api(API, `/surveys/${id}/responses`, { method: "POST", body: JSON.stringify({ answers }) });
    state.sending = false;
    await openSurvey(id, "Ответ сохранён.");
  } catch (error) {
    state.sending = false;
    await openSurvey(id, "", error.message);
  }
}

function onClick(event) {
  const button = event.target.closest("[data-action]");
  if (!button) {
    return;
  }
  const action = button.dataset.action;
  if (action === "create") {
    openEditor(null);
  }
  if (action === "open") {
    openSurvey(button.dataset.id);
  }
  if (action === "edit") {
    openEditor(button.dataset.id);
  }
  if (action === "cancel") {
    state.editing?.id ? openSurvey(state.editing.id) : loadList();
  }
  if (action === "delete") {
    removeSurvey(button.dataset.id);
  }
  // сначала сохраняем введённое, иначе после перерисовки текст пропадёт
  if (action === "add-question" || action === "remove-question" || action === "add-option" || action === "remove-option") {
    readEditor();
  }
  if (action === "add-question") {
    state.editing.questions.push(blankQuestion(button.dataset.type));
    renderEditor("");
  }
  if (action === "remove-question") {
    if (state.editing.questions.length === 1) {
      renderEditor("В анкете должен остаться хотя бы один вопрос.");
      return;
    }
    state.editing.questions.splice(Number(button.dataset.question), 1);
    renderEditor("");
  }
  if (action === "add-option") {
    state.editing.questions[Number(button.dataset.question)].options.push("");
    renderEditor("");
  }
  if (action === "remove-option") {
    const question = state.editing.questions[Number(button.dataset.question)];
    if (question.options.length <= 2) {
      renderEditor("Для выбора нужно оставить хотя бы два варианта.");
      return;
    }
    question.options.splice(Number(button.dataset.option), 1);
    renderEditor("");
  }
}

function onChange(event) {
  if (event.target.name !== "type") {
    return;
  }
  readEditor();
  const question = state.editing.questions[Number(event.target.dataset.question)];
  // переключили на выбор — сразу даём два поля под варианты
  if (question.type === "single_choice" && question.options.length < 2) {
    question.options = ["", ""];
  }
  renderEditor("");
}

function onSubmit(event) {
  event.preventDefault();
  if (event.target.id === "filters") {
    state.query = event.target.q.value;
    state.filter = event.target.filter.value;
    loadList();
  }
  if (event.target.id === "editor") {
    saveEditor();
  }
  if (event.target.id === "fill") {
    submitAnswers(event.target);
  }
}

async function removeSurvey(id) {
  if (!window.confirm("Удалить анкету и все её ответы?")) {
    return;
  }
  try {
    await api(API, `/surveys/${id}`, { method: "DELETE" });
    await loadList();
  } catch (error) {
    show(`<p class="banner banner-error">${esc(error.message)}</p>`);
  }
}
