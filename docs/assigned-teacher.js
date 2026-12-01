"use strict";

function mountMapAssignedTeacher(anchor, client, paperTitle) {
  anchor.innerHTML = `
    <h2 id="assigned-teacher-title">布置测试</h2>
    <form class="map-form map-assigned-form" id="assigned-teacher-form" novalidate hidden>
      <label>学生姓名拼音缩写 <input id="assigned-teacher-student" maxlength="16" autocomplete="off" spellcheck="false" required></label>
      <fieldset class="map-assigned-fields">
        <legend>科目</legend>
        <div id="assigned-teacher-subjects" class="map-assigned-checks"></div>
      </fieldset>
      <fieldset class="map-assigned-fields">
        <legend>难度</legend>
        <div id="assigned-teacher-levels" class="map-assigned-checks"></div>
      </fieldset>
      <fieldset class="map-assigned-fields">
        <legend id="assigned-teacher-paper-heading">勾选试卷</legend>
        <div id="assigned-teacher-papers" class="map-assigned-papers"></div>
      </fieldset>
      <p id="assigned-teacher-count" class="map-muted" aria-live="polite"></p>
      <button id="assigned-teacher-create" class="map-button map-primary" type="submit" disabled>布置测试</button>
      <p id="assigned-teacher-create-status" class="map-status" role="status"></p>
    </form>
    <section class="map-assigned-report" aria-labelledby="assigned-teacher-report-title">
      <h3 id="assigned-teacher-report-title">测试成绩</h3>
      <div class="map-toolbar">
        <label>选择已布置测试 <select id="assigned-teacher-tests" disabled></select></label>
        <button id="assigned-teacher-refresh" class="map-button" type="button">刷新测试成绩</button>
        <button id="assigned-teacher-export" class="map-button" type="button" disabled>导出逐题 CSV</button>
      </div>
      <p id="assigned-teacher-report-status" class="map-status" role="status"></p>
      <div id="assigned-teacher-report"></div>
    </section>`;

  const get = id => anchor.querySelector("#assigned-teacher-" + id);
  const form = get("form");
  const student = get("student");
  const create = get("create");
  const createStatus = get("create-status");
  const picker = get("tests");
  const refreshButton = get("refresh");
  const reportStatus = get("report-status");
  const reportContent = get("report");
  const exportButton = get("export");
  const pickedPapers = new Set();
  const subjects = ["Reading", "Language Usage"];
  const levels = ["Basic", "Proficient", "Advanced"];
  const aliasPattern = /^[A-Z]{1,12}[0-9]{0,4}$/;
  let currentGrade = "";
  let gradePapers = [];
  let tests = [];
  let report = null;
  let listRevision = 0;
  let reportRevision = 0;
  let creating = false;

  function checked(name) {
    return Array.from(form.querySelectorAll(`input[name="${name}"]:checked`), input => input.value);
  }

  function checkbox(name, value, label, selected) {
    const item = mapElement("label", "", "map-assigned-check");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = name;
    input.value = value;
    input.checked = selected;
    input.disabled = creating;
    item.append(input, mapElement("span", label));
    return item;
  }

  function updateSelection() {
    const count = gradePapers.filter(paper => pickedPapers.has(paper.id));
    const questionCount = count.reduce((total, paper) => total + paper.questions.length, 0);
    get("count").textContent = `已选 ${count.length} 套卷 · ${questionCount} 道题`;
    create.disabled = creating || !count.length || !aliasPattern.test(student.value.trim().toUpperCase());
  }

  function renderPapers() {
    const chosenSubjects = checked("assigned-subject");
    const chosenLevels = checked("assigned-level");
    const eligible = gradePapers.filter(paper => chosenSubjects.includes(paper.subject) && chosenLevels.includes(paper.difficulty));
    const eligibleIds = new Set(eligible.map(paper => paper.id));
    for (const id of pickedPapers) {
      if (!eligibleIds.has(id)) pickedPapers.delete(id);
    }
    const list = get("papers");
    list.replaceChildren(...eligible.map(paper => {
      const row = checkbox("assigned-paper", paper.id, paperTitle(paper) + ` · ${paper.questions.length} 题`, pickedPapers.has(paper.id));
      row.classList.add("map-assigned-paper");
      return row;
    }));
    if (!eligible.length) list.append(mapElement("p", gradePapers.length ? "勾选科目和难度后显示可选试卷。" : "当前年级暂无可布置试卷。", "map-muted"));
    updateSelection();
  }

  function setGrade(grade, papers) {
    const reset = currentGrade !== grade || !gradePapers.length;
    const previousSubjects = checked("assigned-subject");
    const previousLevels = checked("assigned-level");
    currentGrade = grade;
    gradePapers = papers.filter(paper => /^en(?:-|$)/i.test(paper.locale ?? "en") && subjects.includes(paper.subject)
      && paper.questions.length >= 1 && paper.questions.length <= 100);
    if (reset) {
      pickedPapers.clear();
      createStatus.textContent = "";
    }
    get("paper-heading").textContent = `勾选试卷 · Grade ${grade}`;
    const availableSubjects = subjects.filter(subject => gradePapers.some(paper => paper.subject === subject));
    const availableLevels = levels.filter(level => gradePapers.some(paper => paper.difficulty === level));
    get("subjects").replaceChildren(...availableSubjects.map(subject =>
      checkbox("assigned-subject", subject, mapTeacherSubjectLabel(subject), reset || previousSubjects.includes(subject))));
    get("levels").replaceChildren(...availableLevels.map(level =>
      checkbox("assigned-level", level, level, reset ? level === availableLevels[0] : previousLevels.includes(level))));
    renderPapers();
  }

  function setCreating(value) {
    creating = value;
    student.readOnly = value;
    for (const control of form.querySelectorAll('input[type="checkbox"]')) control.disabled = value;
    updateSelection();
  }

  function dateLabel(iso) {
    const date = new Date(iso);
    return Number.isNaN(date.getTime()) ? "" : mapClock.format(date);
  }

  function score(questions) {
    const correct = questions.filter(question => question.mark === "correct").length;
    const total = questions.filter(question => question.mark !== "unscored").length;
    const rate = total ? `${(correct / total * 100).toFixed(1)}%` : "—";
    return { rate, label: `${correct} / ${total} · ${rate}` };
  }

  function stemText(markup) {
    const template = document.createElement("template");
    template.innerHTML = markup || "";
    for (const node of template.content.querySelectorAll("script,style,noscript,iframe")) node.remove();
    for (const image of template.content.querySelectorAll("img")) image.replaceWith(image.alt ? ` [${image.alt}] ` : " [题图] ");
    for (const lineBreak of template.content.querySelectorAll("br")) lineBreak.replaceWith(" ");
    for (const block of template.content.querySelectorAll("p,div,li,td,th,figcaption")) block.append(" ");
    return template.content.textContent.replace(/\s+/g, " ").trim();
  }

  function resultRows(paper) {
    return paper.questions.map(question => [question.number, stemText(question.stem), question.answer || "未答",
      question.key?.join(" / ") || "—", mapMarks[question.mark] || "—"]);
  }

  function paperResults(paper, openPapers) {
    const details = document.createElement("details");
    details.dataset.paper = paper.id;
    details.open = openPapers.has(paper.id);
    details.append(mapElement("summary", `${paperTitle(paper)} · ${score(paper.questions).label}`));
    const wrap = mapElement("div", "", "map-table-wrap");
    const table = mapElement("table", "", "map-table");
    const heading = table.createTHead().insertRow();
    for (const label of ["卷内题号", "题目", "学生答案", "正确答案", "判定"]) {
      const cell = mapElement("th", label);
      cell.scope = "col";
      heading.append(cell);
    }
    const body = table.createTBody();
    for (const result of resultRows(paper)) {
      const row = body.insertRow();
      for (const value of result) row.append(mapElement("td", String(value)));
    }
    wrap.append(table);
    details.append(wrap);
    return details;
  }

  function showReport(value, openPapers) {
    report = value;
    exportButton.disabled = !value.submitted_at;
    if (!value.submitted_at) {
      reportContent.replaceChildren(mapElement("p", `待整场交卷 · ${value.papers.length} 套卷`, "map-muted"));
      return;
    }
    const questions = value.papers.flatMap(paper => paper.questions);
    const summary = mapElement("p", `${value.student} · 整场成绩 ${score(questions).label} · ${dateLabel(value.submitted_at)} 交卷`);
    reportContent.replaceChildren(summary, ...value.papers.map(paper => paperResults(paper, openPapers)));
  }

  async function loadReport(id) {
    const revision = ++reportRevision;
    const openPapers = new Set(report?.id === id
      ? Array.from(reportContent.querySelectorAll("details[open]"), item => item.dataset.paper) : []);
    report = null;
    exportButton.disabled = true;
    reportContent.replaceChildren();
    if (!id) return;
    reportStatus.textContent = "正在读取成绩…";
    try {
      const { data, error } = await client.rpc("map_g6_teacher_test_report", { p_test_id: id });
      if (revision !== reportRevision) return;
      if (error) throw error;
      showReport(data, openPapers);
      reportStatus.textContent = "";
    } catch (error) {
      if (revision === reportRevision) reportStatus.textContent = "读取测试成绩失败。" + mapMessage(error);
    }
  }

  async function refresh(preferred = "") {
    const revision = ++listRevision;
    refreshButton.disabled = true;
    reportStatus.textContent = "正在读取已布置测试…";
    try {
      const { data, error } = await client.rpc("map_g6_teacher_tests");
      if (revision !== listRevision) return;
      if (error) throw error;
      form.hidden = false;
      const requested = preferred || picker.value;
      tests = data || [];
      picker.replaceChildren(...tests.map(test => new Option(
        `${test.student} · ${dateLabel(test.created_at)} · ${test.paper_count} 套 · ${test.submitted_at ? "已交卷" : "待交卷"}`, test.id)));
      picker.disabled = !tests.length;
      if (tests.some(test => test.id === requested)) picker.value = requested;
      await loadReport(picker.value);
      if (!tests.length) reportStatus.textContent = "暂无已布置测试。";
    } catch (error) {
      if (revision !== listRevision) return;
      if (error?.code === "PGRST202") {
        form.hidden = true;
        picker.replaceChildren();
        picker.disabled = true;
        loadReport("");
        reportStatus.textContent = "布置测试待启用。请在原 Supabase 运行 assigned-tests.sql，再点「刷新测试成绩」。";
      } else {
        reportStatus.textContent = "读取已布置测试失败。" + mapMessage(error);
      }
    } finally {
      if (revision === listRevision) refreshButton.disabled = false;
    }
  }

  form.addEventListener("input", event => {
    if (event.target === student) updateSelection();
  });

  form.addEventListener("change", event => {
    const { name, value, checked: isChecked } = event.target;
    if (name === "assigned-paper") {
      if (isChecked) pickedPapers.add(value);
      else pickedPapers.delete(value);
      updateSelection();
    } else if (name === "assigned-subject" || name === "assigned-level") {
      renderPapers();
    }
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (creating || form.hidden) return;
    const alias = student.value.trim().toUpperCase();
    const ids = gradePapers.filter(paper => pickedPapers.has(paper.id)).map(paper => paper.id);
    if (!ids.length || !aliasPattern.test(alias)) return;
    setCreating(true);
    createStatus.textContent = "正在布置测试…";
    try {
      const { data, error } = await client.rpc("map_g6_create_test", { p_student: alias, p_paper_ids: ids });
      if (error) throw error;
      if (!data?.id) throw new Error("未收到测试编号。请先刷新已布置测试。");
      pickedPapers.clear();
      renderPapers();
      createStatus.textContent = `已为 ${alias} 布置 ${ids.length} 套卷。`;
      await refresh(data.id);
    } catch (error) {
      createStatus.textContent = "布置失败。" + mapMessage(error);
    } finally {
      setCreating(false);
    }
  });

  picker.addEventListener("change", () => loadReport(picker.value));
  refreshButton.addEventListener("click", () => refresh());
  exportButton.addEventListener("click", () => {
    if (!report?.submitted_at) return;
    const rows = [["学生", "测试编号", "科目", "难度", "试卷", "整场正确率", "本卷正确率", "题号", "卷内题号", "题目", "学生答案", "正确答案", "判定"]];
    const total = score(report.papers.flatMap(paper => paper.questions)).rate;
    let order = 0;
    for (const paper of report.papers) {
      const paperRate = score(paper.questions).rate;
      for (const [number, ...fields] of resultRows(paper)) {
        rows.push([report.student, report.id, mapTeacherSubjectLabel(paper.subject), paper.difficulty,
          paperTitle(paper), total, paperRate, ++order, number, ...fields]);
      }
    }
    const csv = rows.map(row => row.map(value => {
      const text = String(value ?? "");
      const safe = /^\s*[=+\-@]|^[\t\r\n]/.test(text) ? "'" + text : text;
      return '"' + safe.replaceAll('"', '""') + '"';
    }).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `MAP测试-${report.student}-${report.id}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  anchor.hidden = false;
  return { setGrade, refresh };
}
