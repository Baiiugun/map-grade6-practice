"use strict";

const MAP_PRACTICE_SUBJECTS = [
  ["Reading", "Reading"],
  ["Language Usage", "Language Use"],
];

function mapPracticeSubjectLabel(value) {
  return MAP_PRACTICE_SUBJECTS.find(([subject]) => subject === value)?.[1] || value;
}

const MAP_READING_SUPPLEMENTS = new Map([
  ["6", "reading/grade-6.html#/grade/6/skills"],
]);

function renderMapReadingResources(grade, subject) {
  const visible = subject === "Reading";
  const route = visible ? MAP_READING_SUPPLEMENTS.get(grade) : undefined;
  const link = document.getElementById("reading-supplement");

  document.getElementById("reading-resources").hidden = !visible;
  link.hidden = !route;
  for (const id of ["resource-zh", "resource-en", "resource-original-zh"]) document.getElementById(id).hidden = !visible || grade !== "6";
  if (route) {
    link.href = route;
    link.textContent = "Grade " + grade + " 原有专项练习";
  } else {
    link.removeAttribute("href");
  }
  document.getElementById("reading-supplement-status").textContent =
    visible && !route ? "Grade " + grade + " 暂无补充阅读练习。" : "";
}

function mapStudentCloud(classCode, student) {
  const queues = new Map();
  const loaded = new Map();
  const statuses = new Map();
  const status = document.getElementById("sync-status");
  let visibleId = null;

  function report(id, message) {
    statuses.set(id, message);
    if (id === visibleId) status.textContent = message;
  }

  function rpc(name, args = {}, keepalive = false) {
    return mapPublicRpc(name, { p_class_code: classCode, ...args }, keepalive);
  }

  function payload(record, submit) {
    return {
      p_id: record.id,
      p_token: record.token,
      p_student: student,
      p_paper_id: record.paperId,
      p_question_ids: record.questionIds,
      p_answers: { ...record.answers },
      p_revision: record.revision,
      p_submit: submit,
    };
  }

  function schedule(queue, delay) {
    clearTimeout(queue.timer);
    queue.timer = setTimeout(() => flush(queue), delay);
  }

  function flush(queue, keepalive = false) {
    if (queue.inflight || !queue.pending || queue.submitting) return;
    const job = queue.pending;
    const id = job.p_id;
    queue.pending = null;
    let delay = 0;
    report(id, "正在同步作答…");
    queue.inflight = rpc("map_g6_save", job, keepalive).then(() => {
      report(id, "进度已同步到老师端");
    }).catch(error => {
      report(id, "进度已留在本机。" + mapMessage(error));
      if (!queue.submitting && !/^MAP_|^PGRST20/.test(error.message) && !["PGRST202", "PGRST205"].includes(error.code)) {
        queue.pending ??= job;
        delay = 4000;
      }
    }).finally(() => {
      queue.inflight = null;
      if (queue.pending && !queue.submitting) schedule(queue, delay);
    });
  }

  function queueFor(id) {
    if (!queues.has(id)) queues.set(id, { pending: null, inflight: null, submitting: false, timer: null });
    return queues.get(id);
  }

  window.addEventListener("pagehide", () => {
    for (const queue of queues.values()) flush(queue, true);
  });

  return {
    classCode,
    student,
    async catalog() {
      return rpc("map_g6_catalog");
    },
    async assignedTests() {
      return rpc("map_g6_student_tests", { p_student: student });
    },
    async submitAssignedTest(id, answers) {
      return rpc("map_g6_submit_test", { p_student: student, p_test_id: id, p_answers: answers });
    },
    async paper(id) {
      if (!loaded.has(id)) {
        loaded.set(id, rpc("map_g6_get_paper", { p_paper_id: id }).then(result => {
          if (!result?.paper) throw new Error("这份原卷还没有导入。");
          return { ...result, paper: mapReadingChoiceNotation(result.paper) };
        }).catch(error => {
          loaded.delete(id);
          throw error;
        }));
      }
      return loaded.get(id);
    },
    show(record) {
      visibleId = record?.id || null;
      status.textContent = statuses.get(visibleId) || (
        record?.submittedAt ? "已交卷，老师可以查看"
          : record?.submitRequested ? "等待确认交卷，请点击重试"
          : record ? "作答保存在当前浏览器，正在同步" : ""
      );
    },
    save(record) {
      const queue = queueFor(record.id);
      queue.pending = payload(record, false);
      schedule(queue, 300);
    },
    async submit(record) {
      const queue = queueFor(record.id);
      queue.submitting = true;
      clearTimeout(queue.timer);
      queue.pending = null;
      report(record.id, "正在交卷，请稍等…");
      try {
        await queue.inflight;
        const result = await rpc("map_g6_save", payload(record, true), true);
        if (!result?.submitted_at || result.marks?.length !== record.questionIds.length) {
          throw new Error("尚未收到完整的交卷回执。");
        }
        report(record.id, "已交卷，老师可以查看");
        return result;
      } catch (error) {
        report(record.id, "交卷待确认。" + mapMessage(error) + " 请在本机重试。");
        throw error;
      } finally {
        queue.submitting = false;
      }
    },
  };
}

async function mountMapStudent() {
  const get = id => document.getElementById(id);
  const savedKey = "map-g6-identity";
  const saved = mapReadLocal(savedKey) || {};
  const link = new URLSearchParams(location.hash.slice(1));
  const url = new URL(location.href);
  const linkedId = link.get("paper") || "";
  const classCodePattern = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
  const linkedCode = (link.get("class") || "").trim().toLowerCase();
  let hasLinkedCode = classCodePattern.test(linkedCode);
  let chinese = url.searchParams.get("reading") === "zh" || linkedId.endsWith(":zh-cn");
  let usePaperLink = Boolean(linkedId);
  let joining = false;
  const toggle = get("reading-mode");
  const code = get("class-code");
  const name = get("student-name");
  const subjectButtons = [...get("join-subject").querySelectorAll("button")];
  const gradeRow = get("join-grade");
  const gradeOptions = mapGradeOptions();
  const gradeButtons = gradeOptions.map(([grade, label]) => {
    const button = mapButton(grade, () => chooseScope(selectedSubject, grade));
    button.dataset.grade = grade;
    button.setAttribute("aria-label", label);
    return button;
  });
  gradeRow.append(...gradeButtons);
  const form = get("join-form");
  const hint = get("join-status");
  const start = get("join-button");
  const linkedSubject = link.get("subject") === "Language Use" ? "Language Usage" : link.get("subject");
  const linkedGrade = link.get("grade");
  let selectedSubject = !chinese && MAP_PRACTICE_SUBJECTS.some(([subject]) => subject === linkedSubject)
    ? linkedSubject : "Reading";
  let selectedGrade = !chinese && gradeOptions.some(([grade]) => grade === linkedGrade) ? linkedGrade : "6";
  const invalidLinkedCode = link.has("class") && !hasLinkedCode;
  const savedCode = (saved.code || "").trim().toLowerCase();
  code.value = hasLinkedCode ? linkedCode : invalidLinkedCode ? "" : savedCode;
  name.value = savedCode === code.value && code.value ? saved.name || "" : "";
  if (invalidLinkedCode) hint.textContent = "链接中的班级码格式不对，请粘贴老师给的班级码。";

  function renderEntry() {
    for (const button of subjectButtons) {
      button.setAttribute("aria-pressed", button.dataset.subject === selectedSubject);
      button.disabled = joining || (chinese && button.dataset.subject !== "Reading");
    }
    for (const button of gradeButtons) {
      button.setAttribute("aria-pressed", button.dataset.grade === selectedGrade);
      button.disabled = joining || (chinese && button.dataset.grade !== "6");
    }
    get("join-title").textContent = chinese ? "Reading 中文原卷题库" : "进入练习";
    get("join-reading-resources").hidden = selectedSubject !== "Reading" || selectedGrade !== "6";
    get("class-code-field").hidden = hasLinkedCode;
    code.required = !hasLinkedCode;
    code.readOnly = joining;
    name.readOnly = joining;
    toggle.textContent = chinese ? "返回 Reading 英文题库" : "Reading 中文原卷题库";
    toggle.disabled = joining;
    start.disabled = joining;
    const bankLabel = selectedSubject === "Language Usage" ? "Language Use 题库"
      : chinese ? "Reading 中文原卷题库" : "Reading 英文题库";
    start.textContent = usePaperLink ? "进入指定原卷" : "进入 " + bankLabel;
  }

  function chooseScope(subject, grade) {
    if (selectedSubject === subject && selectedGrade === grade) return;
    selectedSubject = subject;
    selectedGrade = grade;
    usePaperLink = false;
    hint.textContent = "";
    renderEntry();
  }

  for (const button of subjectButtons) {
    button.addEventListener("click", () => chooseScope(button.dataset.subject, selectedGrade));
  }

  function updateEntryUrl() {
    url.hash = link.toString();
    history.replaceState(null, "", url);
  }

  toggle.onclick = () => {
    chinese = !chinese;
    if (chinese) url.searchParams.set("reading", "zh");
    else url.searchParams.delete("reading");
    link.delete("paper");
    link.set("subject", "Reading");
    link.set("grade", "6");
    updateEntryUrl();
    selectedSubject = "Reading";
    selectedGrade = "6";
    usePaperLink = false;
    hint.textContent = "";
    renderEntry();
  };

  async function join() {
    if (joining) return;
    const student = name.value.trim().toUpperCase();
    const classCode = hasLinkedCode ? linkedCode : code.value.trim().toLowerCase();
    if (!/^[A-Z]{1,12}[0-9]{0,4}$/.test(student)) {
      hint.textContent = "请输入姓名拼音缩写，例如 HQ 或 HQ2。";
      name.focus();
      return;
    }
    if (!classCodePattern.test(classCode)) {
      hint.textContent = "请粘贴班级码，或打开老师发的学生入口。";
      code.focus();
      return;
    }
    joining = true;
    renderEntry();
    hint.textContent = "正在连接题库…";
    try {
      const cloud = mapStudentCloud(classCode, student);
      const [catalog, initialTests] = await Promise.all([
        cloud.catalog(),
        cloud.assignedTests().catch(() => []),
      ]);
      const hasPendingTest = Array.isArray(initialTests) && initialTests.some(test => !test.submitted_at);
      const papers = (catalog || []).filter(paper => chinese
        ? paper.locale === "zh-CN" && paper.subject === "Reading"
        : paper.locale !== "zh-CN");
      if (!papers.length && !hasPendingTest) throw new Error(chinese ? "中文阅读题库尚未导入，请联系老师。" : "题库尚未导入，请联系老师。");
      const linkedPaper = usePaperLink ? papers.find(paper => paper.id === linkedId) : undefined;
      if (usePaperLink && !linkedPaper) {
        usePaperLink = false;
        if (!hasPendingTest) throw new Error("找不到链接里的原卷，请选择科目和年级后重试。");
      }
      const initialSubject = linkedPaper?.subject || selectedSubject;
      const initialGrade = linkedPaper ? String(linkedPaper.grade) : selectedGrade;
      if (!hasPendingTest && !papers.some(paper => paper.subject === initialSubject && String(paper.grade) === initialGrade)) {
        throw new Error(`${mapPracticeSubjectLabel(initialSubject)} · Grade ${initialGrade} 暂无题库，请选择其他年级。`);
      }
      const readingLink = get("resource-original-zh");
      const readingHash = new URLSearchParams({ class: classCode, subject: "Reading", grade: "6" });
      readingLink.href = "?reading=zh#" + readingHash;
      mapWriteLocal(savedKey, { code: classCode, name: student });
      get("join-view").hidden = true;
      get("practice-app").hidden = false;
      get("student-controls").hidden = false;
      get("edition").textContent = student + (chinese ? " · 中文阅读" : " · 学生版");
      get("change-student").onclick = () => {
        mapWriteLocal(savedKey, { code: classCode, name: "" });
        location.reload();
      };
      startMapPractice({ papers, images: {} }, cloud, student, linkedPaper?.id, initialSubject, initialGrade, chinese, initialTests);
    } catch (error) {
      get("join-view").hidden = false;
      get("practice-app").hidden = true;
      get("student-controls").hidden = true;
      if (hasLinkedCode && error.message?.includes("MAP_CLASS_CODE")) {
        hasLinkedCode = false;
        code.value = "";
        link.delete("class");
        updateEntryUrl();
        hint.textContent = "链接中的班级码无效，请粘贴老师给的班级码。";
      } else {
        hint.textContent = mapMessage(error);
      }
    } finally {
      joining = false;
      renderEntry();
    }
  }

  // Existing original-paper links may omit subject and grade; the catalog supplies both.
  renderEntry();
  const selectedGradeButton = gradeRow.querySelector('[aria-pressed="true"]');
  gradeRow.scrollLeft += Math.max(0, selectedGradeButton.getBoundingClientRect().right - gradeRow.getBoundingClientRect().right + 3);
  form.noValidate = true;
  form.addEventListener("submit", event => {
    event.preventDefault();
    join();
  });
  if (hasLinkedCode && name.value) await join();
}
