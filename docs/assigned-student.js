"use strict";

const mapAssignedTags = new Set([
  "b", "blockquote", "br", "caption", "code", "dd", "del", "details", "div", "dl", "dt", "em", "figcaption",
  "figure", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "img", "li", "mark", "ol", "p", "pre", "q",
  "s", "small", "span", "strong", "sub", "summary", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
]);
const mapAssignedClasses = new Set(["asset", "image-text", "material-block", "plain-text", "table-scroll"]);
const mapAssignedAttributes = new Set(["alt", "aria-label", "class", "colspan", "height", "open", "rowspan", "scope", "start", "tabindex", "type", "width"]);

function mapAssignedRich(markup, images) {
  const content = mapElement("div", "", "rich");
  const fragment = document.createElement("template");
  fragment.innerHTML = typeof markup === "string" ? markup : "";
  for (const element of fragment.content.querySelectorAll("*")) {
    if (element.namespaceURI !== "http://www.w3.org/1999/xhtml" || !mapAssignedTags.has(element.localName)) {
      element.remove();
      continue;
    }
    const imageKey = element.dataset.image;
    for (const attribute of element.getAttributeNames()) {
      if (!mapAssignedAttributes.has(attribute)) element.removeAttribute(attribute);
    }
    element.className = [...element.classList].filter(name => mapAssignedClasses.has(name)).join(" ");
    if (element.localName === "img") {
      const image = images && Object.hasOwn(images, imageKey) ? images[imageKey] : null;
      if (typeof image === "string" && /^data:image\/(?:png|webp|jpeg|gif);base64,/i.test(image)) element.src = image;
    }
  }
  content.append(fragment.content);
  return content;
}

function mapAssignedPaperTitle(paper) {
  const domain = paper.domain === "Comprehensive" ? "综合" : paper.domain;
  return [domain, [paper.kind, paper.number].filter(Boolean).join(" ")].filter(Boolean).join(" · ") || paper.id;
}

function mountMapAssignedStudent({ cloud, showView, showSetup, initialTests }) {
  const panel = document.getElementById("student-assigned-tests");
  const quiz = document.getElementById("assigned-quiz");
  const dateFormat = new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeStyle: "short" });
  const drafts = new Map();
  let tests = [];
  let active = null;
  let listRequest = 0;

  function button(label, action, appearance = "secondary") {
    const control = mapElement("button", label, "button " + appearance);
    control.type = "button";
    control.addEventListener("click", action);
    return control;
  }

  function draftKey(id) {
    return `map-g6-assigned-v1:${cloud.classCode}:${cloud.student}:${id}`;
  }

  function getDraft(id) {
    return drafts.get(id) || mapReadLocal(draftKey(id));
  }

  function saveDraft(state) {
    const draft = { position: state.position, answers: state.answers };
    drafts.set(state.test.id, draft);
    mapWriteLocal(draftKey(state.test.id), draft);
  }

  function clearDraft(id) {
    drafts.delete(id);
    mapWriteLocal(draftKey(id), null);
  }

  function renderTests(showError = false) {
    panel.hidden = !tests.length;
    const title = mapElement("h2", "老师布置的测试");
    const list = mapElement("div", "", "map-assigned-list");
    for (const test of tests) {
      const card = mapElement("article", "", "map-assigned-card");
      const questions = test.papers.reduce((total, paper) => total + paper.question_count, 0);
      const summary = mapElement("h3", `${test.papers.length} 套原卷 · ${questions} 题`);
      const assignedAt = Date.parse(test.created_at);
      const status = test.submitted_at ? "已交卷" : "待完成";
      const meta = Number.isFinite(assignedAt) ? `${status} · ${dateFormat.format(assignedAt)} 布置` : status;
      const papers = mapElement("ul", "", "map-assigned-papers");
      for (const paper of test.papers) {
        papers.append(mapElement("li", `${mapPracticeSubjectLabel(paper.subject)} · Grade ${paper.grade} · ${paper.difficulty} · ${mapAssignedPaperTitle(paper)}`));
      }
      card.append(summary, mapElement("p", meta, "map-muted"), papers);
      if (!test.submitted_at) {
        const caption = getDraft(test.id) ? "继续测试" : "开始测试";
        card.append(button(caption, () => openTest(test), "primary"));
      } else {
        clearDraft(test.id);
      }
      list.append(card);
    }
    panel.replaceChildren(title, list);
    if (showError) panel.append(mapElement("p", "暂时无法更新老师布置的测试。", "map-status"));
  }

  async function refresh() {
    const request = ++listRequest;
    try {
      const response = Array.isArray(initialTests) ? initialTests : await cloud.assignedTests();
      initialTests = null;
      if (request !== listRequest) return;
      tests = Array.isArray(response) ? response : [];
      renderTests();
    } catch {
      if (request === listRequest) renderTests(true);
    }
  }

  function openTest(test) {
    if (test.submitted_at) return;
    let total = 0;
    const sequence = test.papers.map(paper => {
      const step = { paper, offset: total };
      total += paper.question_count;
      return step;
    });
    const previous = getDraft(test.id);
    const answers = Object.create(null);
    for (const { paper } of sequence) {
      const saved = previous?.answers?.[paper.id];
      const rows = saved && typeof saved === "object" && !Array.isArray(saved) ? Object.entries(saved) : [];
      answers[paper.id] = Object.assign(Object.create(null), Object.fromEntries(rows.filter(([, label]) => /^[A-Z]$/.test(label))));
    }
    const resume = Number.isInteger(previous?.position) && previous.position >= 0 && previous.position < total ? previous.position : 0;
    const state = { test, sequence, total, answers, position: resume, message: "", current: null };
    active = state;
    showView("assigned");
    saveDraft(state);
    move(state, resume);
  }

  async function move(state, position) {
    if (state !== active || state.loading || state.submitting || position < 0 || position >= state.total) return;
    state.loading = true;
    state.message = "正在加载题目…";
    renderQuestion(state);
    try {
      const step = state.sequence.findLast(item => item.offset <= position);
      const { paper, images } = await cloud.paper(step.paper.id);
      const question = paper.questions[position - step.offset];
      if (paper.questions.length !== step.paper.question_count || !Array.isArray(question?.options) || !question.options.length
        || question.options.some(option => !Array.isArray(option) || !/^[A-Z]$/.test(option[0]))) {
        throw new Error("这套试卷的题目有变动，请联系老师核对本次测试。");
      }
      if (state !== active) return;
      state.position = position;
      state.current = { paper, images, question };
      state.message = "";
      saveDraft(state);
    } catch (error) {
      state.message = mapMessage(error);
    } finally {
      if (state === active) {
        state.loading = false;
        renderQuestion(state);
        quiz.querySelector("[data-question-heading]")?.focus({ preventScroll: true });
        window.scrollTo(0, 0);
      }
    }
  }

  function addReferences(container, paper, question, images) {
    for (const number of question.references || []) {
      const reference = paper.questions.find(item => item.number === number);
      if (!reference) continue;
      const details = mapElement("details", "", "related-context");
      details.append(mapElement("summary", `查看关联的原卷第 ${number} 题`), mapAssignedRich(reference.stem, images));
      for (const id of reference.materials || []) {
        if (!(question.materials || []).includes(id)) details.append(mapAssignedRich(paper.materials?.[id], images));
      }
      const options = mapElement("ul");
      for (const [label, markup] of reference.options || []) {
        const item = mapElement("li", label + ". ");
        item.append(mapAssignedRich(markup, images));
        options.append(item);
      }
      details.append(options);
      container.append(details);
    }
  }

  function renderQuestion(state) {
    const header = mapElement("header", "", "map-assigned-heading");
    header.append(mapElement("h1", "老师布置的测试"), button("回到选题", showSetup));
    const status = mapElement("p", state.message, "map-status");
    status.setAttribute("role", "status");
    quiz.replaceChildren(header, status);
    if (!state.current) {
      if (!state.loading) quiz.append(button("重试加载", () => move(state, state.position)));
      return;
    }

    const { paper, images, question } = state.current;
    const progress = mapElement("p", `第 ${state.position + 1} / ${state.total} 题 · ${mapPracticeSubjectLabel(paper.subject)} · ${mapAssignedPaperTitle(paper)}`, "map-assigned-progress");
    quiz.append(progress);
    if (paper.instructions) {
      const instructions = mapAssignedRich(paper.instructions, images);
      instructions.classList.add("instructions");
      quiz.append(instructions);
    }
    const columns = mapElement("div", "", "map-quiz-columns");
    const left = mapElement("div", "", "map-quiz-prompt");
    const prompt = mapElement("section", "", "panel question-panel");
    const heading = mapElement("h2", `第 ${state.position + 1} 题`);
    heading.tabIndex = -1;
    heading.dataset.questionHeading = "";
    prompt.append(heading, mapAssignedRich(question.stem, images));
    addReferences(prompt, paper, question, images);
    left.append(prompt);
    if (question.materials?.length) {
      const materials = mapElement("section", "", "panel material-panel");
      const body = mapElement("div", "", "material-body");
      for (const id of question.materials) body.append(mapAssignedRich(paper.materials?.[id], images));
      materials.append(mapElement("h2", "阅读材料", "blue-bar"), body);
      left.append(materials);
    }

    const choices = mapElement("fieldset", "", "choice-set");
    choices.append(mapElement("legend", "作答选项"));
    const paperAnswers = state.answers[paper.id];
    const final = state.position + 1 === state.total;
    const onward = button(final ? "整场交卷" : "下一题 →", () => {
      if (final) confirm(state);
      else move(state, state.position + 1);
    }, "primary");
    onward.disabled = state.loading || state.submitting || !question.options.some(([label]) => label === paperAnswers[question.id]);
    const rows = [];
    for (const [label, markup] of question.options) {
      const row = mapElement("div", "", "choice interactive map-assigned-option");
      const input = mapElement("input");
      input.type = "radio";
      input.name = "assigned-choice";
      input.value = label;
      input.checked = paperAnswers[question.id] === label;
      input.disabled = state.loading || state.submitting;
      const letter = mapElement("span", label + ".", "option-letter");
      const description = mapAssignedRich(markup, images);
      description.classList.add("option-content");
      letter.id = `assigned-option-letter-${rows.length}`;
      description.id = `assigned-option-text-${rows.length}`;
      input.setAttribute("aria-labelledby", `${letter.id} ${description.id}`);
      row.classList.toggle("selected", input.checked);
      row.append(input, letter, description);
      choices.append(row);
      rows.push({ row, input });
      input.addEventListener("change", () => {
        paperAnswers[question.id] = label;
        for (const choice of rows) choice.row.classList.toggle("selected", choice.input.checked);
        onward.disabled = false;
        saveDraft(state);
      });
      row.addEventListener("click", event => {
        if (!input.disabled && !event.target.closest("input, details, summary")) {
          input.focus();
          input.click();
        }
      });
    }
    const actions = mapElement("div", "", "question-actions map-assigned-actions");
    const back = button("← 上一题", () => move(state, state.position - 1));
    back.disabled = state.position === 0 || state.loading || state.submitting;
    actions.append(back, onward);
    const right = mapElement("section", "", "panel question-panel map-quiz-options");
    right.append(choices, actions);
    columns.append(left, right);
    quiz.append(columns);
  }

  function confirm(state) {
    if (state !== active || state.loading || state.submitting) return;
    const missing = state.sequence.find(({ paper }) => Object.keys(state.answers[paper.id]).length !== paper.question_count);
    if (missing) {
      move(state, missing.offset);
      return;
    }
    const dialog = mapElement("dialog", "", "map-assigned-confirm");
    const title = mapElement("h2", "确认整场交卷？");
    title.id = "map-assigned-confirm-title";
    dialog.setAttribute("aria-labelledby", title.id);
    const actions = mapElement("div", "", "dialog-actions");
    actions.append(button("继续作答", () => dialog.close()), button("确认交卷", () => dialog.close("submit"), "primary"));
    dialog.append(title, mapElement("p", `已完成 ${state.total} 题。交卷后老师可以查看本次测试结果。`), actions);
    dialog.addEventListener("close", () => {
      if (dialog.returnValue === "submit") submit(state);
      dialog.remove();
    });
    quiz.append(dialog);
    dialog.showModal();
  }

  async function submit(state) {
    if (state !== active || state.submitting) return;
    state.submitting = true;
    state.message = "正在提交完整测试…";
    renderQuestion(state);
    try {
      const result = await cloud.submitAssignedTest(state.test.id, state.answers);
      if (result?.id !== state.test.id || !result.submitted_at) throw new Error("还没有收到完整的交卷确认，请重试。");
      clearDraft(state.test.id);
      state.test.submitted_at = result.submitted_at;
      refresh();
      if (state !== active) return;
      const receipt = mapElement("section", "", "panel setup-panel map-assigned-card");
      const receiptStatus = mapElement("p", `已提交整场 ${state.total} 题。老师现在可以查看结果。`);
      receiptStatus.setAttribute("role", "status");
      receipt.append(mapElement("h1", "测试已交卷"), receiptStatus, button("回到选题", showSetup, "primary"));
      quiz.replaceChildren(receipt);
      window.scrollTo(0, 0);
    } catch (error) {
      state.submitting = false;
      state.message = mapMessage(error);
      if (state === active) renderQuestion(state);
    }
  }

  return {
    refresh,
    leave() { active = null; },
  };
}
