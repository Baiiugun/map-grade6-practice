"""Build the GitHub Pages entries from the local MAP templates."""

import argparse
import base64
import hashlib
import html
import json
import re
from pathlib import Path
from textwrap import indent
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "practice_src"
SITE = ROOT / "docs"
MAP_MATERIALS = ROOT.parent.parent
READING_SOURCE = MAP_MATERIALS / "Reading-补充阅读及练习"


def read(path):
    return path.read_text(encoding="utf-8")


def swap(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Local template changed at {before[:85]!r}")
    return text.replace(before, after, 1)


def replace_function(source, name, replacement):
    pattern = rf"^function {name}\([^\n]*\) \{{\n.*?^\}}\n"
    source, count = re.subn(pattern, lambda _: replacement.strip() + "\n" if replacement else "", source, flags=re.M | re.S)
    if count != 1:
        raise ValueError(f"Local function changed: {name}")
    return source


STUDENT_GATE = """
    <section id="join-view" class="map-card map-gate" aria-labelledby="join-title">
      <h1 id="join-title">进入练习</h1>
      <form id="join-form" class="map-form">
        <div class="map-entry-identity">
          <label>姓名拼音缩写 <input id="student-name" maxlength="16" placeholder="例如 HQ" autocapitalize="characters" spellcheck="false" required></label>
          <div id="class-code-field">
            <label>班级码 <input id="class-code" maxlength="36" placeholder="粘贴老师给的班级码" autocomplete="off" spellcheck="false" required></label>
          </div>
        </div>
        <fieldset class="map-entry-choice">
          <legend>科目</legend>
          <div id="join-subject" class="map-entry-subjects">
            <button class="map-button" type="button" data-subject="Reading" aria-pressed="true">Reading</button>
            <button class="map-button" type="button" data-subject="Language Usage" aria-pressed="false">Language Use</button>
          </div>
        </fieldset>
        <fieldset class="map-entry-choice">
          <legend>年级</legend>
          <div id="join-grade" class="map-entry-grades"></div>
          <p class="map-entry-scroll">左右滑动查看全部年级</p>
        </fieldset>
        <button class="map-button map-primary map-entry-submit" id="join-button" type="submit">进入题库</button>
      </form>
      <p id="join-status" class="map-status" role="status"></p>
      <div id="join-reading-resources" hidden>
        <button class="map-button" id="reading-mode" type="button">Reading 中文原卷题库</button>
        <nav class="supplement-links" aria-label="补充阅读练习">
          <a href="reading/supplement-zh.html">补充阅读练习中文翻译</a>
          <a href="reading/supplement-en.html">补充阅读练习英文原版</a>
        </nav>
      </div>
    </section>
    <p id="sync-status" class="map-status" role="status"></p>
    <div id="practice-app" hidden>
"""

READING_RESOURCES = """      <section id="reading-resources" class="map-card" aria-labelledby="reading-resources-title" hidden>
        <h2 id="reading-resources-title">Reading 学习资源</h2>
        <div class="map-toolbar">
          <a class="map-button" href="reading/skills.html" target="_blank" rel="noopener">能力知识图谱（Grade 6）</a>
          <a class="map-button" id="resource-original-zh" href="?reading=zh#subject=Reading&amp;grade=6" hidden>Reading 中文原卷题库</a>
          <a class="map-button" id="reading-supplement" target="_blank" rel="noopener" hidden>补充阅读练习</a>
          <a class="map-button" id="resource-zh" href="reading/supplement-zh.html" hidden>补充阅读练习中文翻译</a>
          <a class="map-button" id="resource-en" href="reading/supplement-en.html" hidden>补充阅读练习英文原版</a>
        </div>
        <p class="map-status" id="reading-supplement-status" role="status"></p>
      </section>
"""

STUDENT_QUIZ_STYLE = """
main:has(> #practice-app:not([hidden]) > :is(#quiz-view, #assigned-quiz):not([hidden])) { max-width: 1520px; }
.map-quiz-columns, .map-quiz-prompt { display: grid; gap: 14px; min-width: 0; }
.map-quiz-columns { align-items: start; }
.map-quiz-prompt > .panel, .map-quiz-options { min-width: 0; }
.map-quiz-prompt .material-panel { margin-bottom: 0; }
.map-quiz-options .choice-set { margin-top: 0; }
.map-quiz-options .choice-set legend {
  margin-bottom: 9px;
  padding: 0;
  color: var(--blue);
  font-size: 17px;
  font-weight: 700;
}
.map-quiz-options .question-actions .button { gap: 4px; padding-inline: 8px; }
@media (min-width: 640px) {
  .map-quiz-columns { grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); }
}
@media (min-width: 640px) and (min-height: 520px) {
  .map-quiz-options {
    position: sticky;
    top: 16px;
    max-height: calc(100vh - 32px);
    max-height: calc(100dvh - 32px);
    overflow-y: auto;
  }
}
"""

TEACHER_WORKSPACE = """
    <section id="teacher-login" class="map-card map-gate">
      <h1>老师登录</h1>
      <p class="map-muted">使用 DET 作答记录的老师账号。</p>
      <form id="teacher-login-form" class="map-form">
        <label>邮箱 <input id="teacher-email" type="email" autocomplete="username" required></label>
        <label>密码 <input id="teacher-password" type="password" autocomplete="current-password" required></label>
        <button class="map-button map-primary" id="teacher-sign-in" type="submit">登录</button>
      </form>
    </section>
    <p id="teacher-status" class="map-status" role="status"></p>
    <div id="teacher-workspace" hidden>
      <section class="map-card">
        <div class="map-toolbar">
          <strong id="teacher-who"></strong>
          <label>科目 <select id="worksheet-subject"><option value="Reading">Reading</option><option value="Language Usage">Language Use</option></select></label>
          <label>年级 <select id="worksheet-grade"></select></label>
          <button class="map-button" id="share-entry" disabled>复制本年级学生链接</button>
          <button class="map-button" id="share-paper" disabled>复制当前原卷链接</button>
          <button class="map-button" id="teacher-sign-out">退出</button>
        </div>
        <input id="share-link" class="map-share" aria-label="学生链接" readonly hidden>
        <p id="share-status" class="map-status" role="status"></p>
        <details id="import-bank">
          <summary id="import-summary">题库导入</summary>
          <form id="import-form" class="map-form">
            <label>选择要导入的 MAP 本地老师版 HTML <input id="bank-file" type="file" accept=".html,text/html" required></label>
            <button class="map-button map-primary" id="import-button" type="submit">导入 Supabase</button>
          </form>
          <p id="import-status" class="map-status" role="status"></p>
        </details>
      </section>
      <section class="map-card" id="teacher-assigned-tests" aria-label="指定学生测试" hidden></section>
      <section class="map-card" id="supplement-report" aria-labelledby="supplement-heading" hidden>
        <h2 id="supplement-heading">补充阅读进度</h2>
        <p class="map-muted">首次正确率按每道题的第一次作答计算。订正后，待订正题数会更新。</p>
        <div class="map-toolbar">
          <label>学生代号 <input type="search" id="supplement-filter" maxlength="40"></label>
          <button type="button" class="map-button" id="supplement-refresh">刷新阅读进度</button>
        </div>
        <p id="supplement-status" class="map-status" role="status">正在读取阅读进度…</p>
        <div class="map-table-wrap"><table class="map-table" id="supplement-table" hidden>
          <thead><tr><th>学生 / 详情</th><th>版本</th><th>已答 / 总题数</th><th>首次正确率</th><th>待订正</th><th>最近进度</th><th>最近活动时间</th></tr></thead>
          <tbody id="supplement-rows"></tbody>
        </table></div>
        <section id="reading-detail" class="reading-detail" hidden aria-labelledby="reading-detail-title">
          <h3 id="reading-detail-title" tabindex="-1">学生阅读详情</h3>
          <label>查看题目 <select id="reading-detail-question"></select></label>
          <div id="reading-detail-content"></div>
        </section>
      </section>
      <section class="map-card" aria-labelledby="attempt-title">
        <h2 id="attempt-title">实时作答</h2>
        <div class="map-toolbar">
          <label>学生缩写 <input id="filter-student" type="search" maxlength="16"></label>
          <label>状态 <select id="filter-state">
            <option value="">全部</option><option value="live">作答中</option>
            <option value="inactive">已暂停或离开</option><option value="submitted">已交卷</option>
          </select></label>
          <button class="map-button" id="refresh-attempts">刷新</button>
        </div>
        <p id="attempt-status" class="map-status" role="status"></p>
        <p id="attempt-empty" class="map-muted" hidden>这个筛选范围内暂无作答。</p>
        <div class="map-table-wrap">
          <table id="attempt-table" class="map-table" hidden>
            <thead><tr><th scope="col">学生</th><th scope="col">原卷</th><th scope="col">状态</th><th scope="col">进度／分数</th><th scope="col">最后活动</th><th scope="col">操作</th></tr></thead>
            <tbody id="attempt-rows"></tbody>
          </table>
        </div>
        <button class="map-button" id="more-attempts" hidden>显示更多作答</button>
      </section>
      <section id="selected-attempt" class="map-card map-toolbar" hidden>
        <strong id="selected-summary"></strong>
        <button class="map-button" id="clear-attempt">返回纯讲义</button>
      </section>
      <div id="teacher-worksheet" hidden>
        <p id="worksheet-status" class="map-status" role="status"></p>
"""

GRADE_DIALOG = """
  <dialog id="grade-dialog" class="map-dialog" aria-labelledby="grade-title">
    <form id="grade-form" class="map-form">
      <h2 id="grade-title"></h2>
      <p class="map-muted">批改仅老师可见。投屏时可在讲义里展示点评。</p>
      <label>本题判定
        <select id="grade-mark">
          <option value="">沿用自动判定</option><option value="correct">算对</option>
          <option value="incorrect">算错</option><option value="unscored">不计分</option>
        </select>
      </label>
      <label>讲解点评 <textarea id="grade-note" rows="5" maxlength="2000"></textarea></label>
      <p id="grade-status" class="map-status" role="status"></p>
      <div class="map-toolbar">
        <button id="save-grade" class="map-button map-primary" type="submit">保存批改</button>
        <button id="cancel-grade" class="map-button" type="button">取消</button>
      </div>
    </form>
  </dialog>
"""


def student_quiz_columns(template):
    material_start = template.index('      <section class="panel material-panel"')
    question_start = template.index('      <section class="panel question-panel"', material_start)
    choices_start = template.index('        <fieldset class="choice-set">', question_start)
    section_close = "      </section>\n"
    question_end = template.index(section_close + "    </section>", choices_start)
    materials = template[material_start:question_start]
    question = template[question_start:choices_start] + section_close
    choices = swap(template[choices_start:question_end],
                   '<legend class="visually-hidden">选择一个答案</legend>', '<legend>作答选项</legend>')
    columns = "".join((
        '      <div class="map-quiz-columns">\n'
        '        <div class="map-quiz-prompt">\n',
        indent(question + materials, "    "),
        '        </div>\n'
        '        <section class="panel question-panel map-quiz-options" id="answer-panel" aria-label="作答区">\n',
        indent(choices, "  "),
        '        </section>\n'
        '      </div>\n',
    ))
    return template[:material_start] + columns + template[question_end + len(section_close):]


def student_template():
    template = read(SOURCE / "practice.template.html")
    template = student_quiz_columns(template)
    template = swap(template, "@@STYLE@@", "@@STYLE@@\n" + STUDENT_QUIZ_STYLE)
    template = swap(template, "<span>MAP 本地练习</span>", "<span>MAP 在线练习</span>")
    template = swap(template, "按科目、年级和难度，找到要练习的原卷。", "先选科目，再选年级和原卷。")
    template = swap(template, '<nav class="site-nav" aria-label="主要导航">', '<nav id="student-controls" class="site-nav" aria-label="主要导航" hidden>')
    template = swap(template, '<button id="nav-history" type="button">练习记录</button>', '<button id="nav-history" type="button">练习记录</button><button id="change-student" type="button">更换学生</button>')
    template = swap(template, "  <main>\n", "  <main>\n" + STUDENT_GATE)
    template = swap(template, '    <section id="setup-view" aria-labelledby="setup-title">\n',
                    '    <section id="setup-view" aria-labelledby="setup-title">\n'
                    '      <section class="map-card" id="student-assigned-tests" aria-label="老师布置的测试" hidden></section>\n')
    template = swap(template, '    <section id="history-view" aria-labelledby="history-title" hidden>',
                    '    <section id="assigned-quiz" aria-label="老师布置的测试" hidden></section>\n\n'
                    '    <section id="history-view" aria-labelledby="history-title" hidden>')
    template = swap(template, "  </main>", '    </div>\n    <footer class="map-footer"><a href="作答记录-老师登录版本.html">老师入口</a></footer>\n  </main>')
    template = swap(template, '      <p class="local-note">作答进度和练习记录保存在当前浏览器。</p>',
                    READING_RESOURCES + '      <p class="local-note">MAP 原卷的作答进度自动同步给老师。使用当前浏览器继续上次练习。</p>')
    return swap(template, "这里显示当前浏览器中这份 HTML 的练习记录。", "这里显示当前学生在这个浏览器中的练习记录。")


def student_script():
    source = read(SOURCE / "practice.js")
    source = swap(source, 'const bank = JSON.parse(document.getElementById("practice-bank").textContent);\nconst teacherEdition = bank.edition === "teacher";\n', "")
    source = swap(source, "const prefix = `map-local-practice-v1:${bank.edition}:`;", "const prefix = `map-g6-v1:${cloud.classCode}:${student}:${chinese ? 'reading-zh:' : ''}`;")
    source = swap(source, "const encoder = new TextEncoder();\n", "")
    source = swap(source, '''  const subjects = [...new Set(bank.papers.map(paper => paper.subject))];
  selection.subject = fillSelect(get("subject"), subjects.map(subject => [subject, subject]), selection.subject, "选择科目");
  const inSubject = bank.papers.filter(paper => paper.subject === selection.subject);
  const grades = [...new Set(inSubject.map(paper => paper.grade))].sort((a, b) => a - b);
  selection.grade = fillSelect(get("grade"), grades.map(grade => [String(grade), `Grade ${grade}`]), selection.grade, "选择年级");''', '''  selection.subject = fillSelect(get("subject"), chinese
    ? [["Reading", bank.papers[0]?.display?.subject || "Reading"]]
    : MAP_PRACTICE_SUBJECTS, selection.subject, "选择科目");
  const inSubject = bank.papers.filter(paper => paper.subject === selection.subject);
  selection.grade = fillSelect(get("grade"), chinese
    ? [...new Set(inSubject.map(paper => String(paper.grade)))].map(value => [value, value + " 年级"])
    : selection.subject ? mapGradeOptions(inSubject) : [], selection.grade, "选择年级");
  if (!chinese) renderMapReadingResources(selection.grade, selection.subject);''')
    source = swap(source, '    get("selection-caption").textContent = "请选择科目、年级、难度和原卷。";', '''    get("selection-caption").textContent = selection.grade && !inGrade.length
      ? `${mapPracticeSubjectLabel(selection.subject)} · Grade ${selection.grade} 暂无原卷。`
      : "请选择科目、年级、难度和原卷。";''')
    source = swap(source, "let active = null;", "let active = null;\nlet opening = 0;\nlet finishing = false;")
    source = swap(source, 'function showView(name) {\n', 'function showView(name) {\n  if (name !== "quiz") { opening += 1; cloud.show(null); }\n')
    source = swap(source, '  for (const view of ["setup", "history"]) {',
                  '  get("assigned-quiz").hidden = name !== "assigned";\n'
                  '  if (name !== "assigned") assigned.leave();\n'
                  '  for (const view of ["setup", "history"]) {')
    source = swap(source, 'function showSetup() {\n  renderSetup();\n  showView("setup");\n}',
                  'function showSetup() {\n  renderSetup();\n  showView("setup");\n  assigned.refresh();\n}')
    source = swap(source, 'id: now.toString(36) + "-" + Math.random().toString(36).slice(2),', "id: crypto.randomUUID(),\n    token: crypto.randomUUID(),\n    revision: 0,")
    source = replace_function(source, "saveAttempt", """
function saveAttempt(record) {
  record.revision += 1;
  save("attempt:" + record.id, record);
  cloud.save(record);
}
""")
    source = swap(source, "function openAttempt(record) {\n  const paper = papers.get(record.paperId);", """
async function openAttempt(record) {
  const request = ++opening;
  const status = get("sync-status");
  status.textContent = "正在加载原卷…";
  let paper;
  try {
    const result = await cloud.paper(record.paperId);
    if (request !== opening) return;
    paper = result.paper;
    Object.assign(bank.images, result.images);
    papers.set(paper.id, paper);
  } catch (error) {
    if (request === opening) status.textContent = mapMessage(error);
    return;
  }
""".strip())
    source = swap(source, '  showView("quiz");\n  renderQuiz();', '  showView("quiz");\n  cloud.show(record);\n  syncPresence();\n  renderQuiz();')
    source = swap(source, 'function requestFinish() {', '''function syncPresence() {
  const record = active?.record;
  if (!record || document.hidden || get("quiz-view").hidden || record.submittedAt || record.submitRequested) return;
  const latest = load("attempt:" + record.id);
  if (latest?.revision > record.revision) return;
  saveAttempt(record);
}

window.setInterval(syncPresence, 25000);
document.addEventListener("visibilitychange", syncPresence);

function requestFinish() {''')
    source = replace_function(source, "answerMark", "")
    source = replace_function(source, "renderTeacher", "")
    source = swap(source, '  renderTeacher(question, reviewed);\n', "")
    source = swap(source, '  renderChoices(question);\n}', '  renderChoices(question);\n  get("answer-panel").scrollTop = 0;\n}')
    source = swap(source, '    input.disabled = reviewed;', '    input.disabled = reviewed || Boolean(record.submitRequested);')
    source = swap(source, '    if (reviewed && teacherEdition && question.key.includes(label)) row.classList.add("teacher-key");\n    if (!reviewed) {', '    if (!input.disabled) {')
    source = swap(source, '  if (!active.record.submittedAt) {', '  if (!active.record.submittedAt && !active.record.submitRequested) {')
    source = swap(source, '  get("submit-quiz").hidden = reviewed;', '''
  get("submit-quiz").hidden = reviewed;
  get("submit-quiz").disabled = finishing;
  get("submit-quiz").textContent = record.submitRequested ? "重试交卷" : "交卷";'''.lstrip("\n"))
    source = replace_function(source, "finishAttempt", """
async function finishAttempt() {
  const { record } = active;
  if (record.submittedAt || finishing) return;
  if (!record.submitRequested) {
    record.submitRequested = true;
    record.revision += 1;
    save("attempt:" + record.id, record);
  }
  finishing = true;
  renderQuiz();
  try {
    const result = await cloud.submit(record);
    record.marks = result.marks;
    record.submittedAt = Date.parse(result.submitted_at);
    record.updatedAt = record.submittedAt;
    delete record.submitRequested;
    save("attempt:" + record.id, record);
    if (active.record.id === record.id) {
      active.record = record;
      active.index = 0;
      setNumberGrid(true);
    }
  } catch {
    // Keep the same attempt ID and revision so an unacknowledged submit can be retried.
  } finally {
    finishing = false;
    if (!get("quiz-view").hidden) renderQuiz();
    else if (!get("history-view").hidden) showHistory();
  }
}
""")
    source = swap(source, "function requestFinish() {\n", "function requestFinish() {\n  if (finishing) return;\n  if (active.record.submitRequested) { finishAttempt(); return; }\n")
    source = swap(source, '  const record = saved || newAttempt(paper, set);\n  saveAttempt(record);', '  const record = saved || newAttempt(paper, set);\n  if (!saved) saveAttempt(record);')
    source = swap(source, 'document.body.dataset.edition = bank.edition;\nget("edition").textContent = teacherEdition ? "老师版" : "学生版";', '''
const linkedPaper = papers.get(initialPaperId);
if (linkedPaper) {
  Object.assign(selection, {
    subject: linkedPaper.subject,
    grade: String(linkedPaper.grade),
    difficulty: linkedPaper.difficulty,
    paper: linkedPaper.id,
    range: "0",
  });
} else if (initialSubject !== selection.subject || initialGrade !== selection.grade) {
  Object.assign(selection, { subject: initialSubject, grade: initialGrade, difficulty: "", paper: "", range: "0" });
  save("selection", selection);
}'''.strip())
    source = swap(source, "function paperTitle(paper) {", "function paperTitle(paper) {\n  if (chinese) return `${paper.display.domain} · ${paper.display.kind} ${paper.number}`;")
    source = swap(source, "levels.map(level => [level, level])", "levels.map(level => [level, chinese ? inSubject.find(paper => paper.difficulty === level).display.difficulty : level])")
    source = swap(source, "`${paper.subject} · Grade ${paper.grade}`", "(chinese ? `${paper.display.subject} · ${paper.grade} 年级` : `${mapPracticeSubjectLabel(paper.subject)} · Grade ${paper.grade}`)")
    source = swap(source, "`${paper.difficulty} · ${rangeLabel(questions)}", "`${chinese ? paper.display.difficulty : paper.difficulty} · ${rangeLabel(questions)}")
    source = swap(source, "`${paper.subject} · Grade ${paper.grade} · ${paper.difficulty}`", "(chinese ? `${paper.display.subject} · ${paper.grade} 年级 · ${paper.display.difficulty}` : `${mapPracticeSubjectLabel(paper.subject)} · Grade ${paper.grade} · ${paper.difficulty}`)")
    source = swap(source, '  element.innerHTML = markup;', '  element.innerHTML = markup;\n  if (chinese) {\n    for (const details of element.querySelectorAll("details.image-text")) details.open = true;\n  }')
    source = swap(source, '\nshowSetup();', '\nconst assigned = mountMapAssignedStudent({ cloud, showView, showSetup, initialTests });\nshowSetup();')
    return "function startMapPractice(bank, cloud, student, initialPaperId, initialSubject, initialGrade, chinese, initialTests) {\n" + source + "}\nmountMapStudent();"


def teacher_template():
    template = read(SOURCE / "teacher.template.html")
    template = swap(template, "MAP 教师讲义", "MAP 作答与讲义")
    template = swap(template, '<section class="picker" aria-label="选择原卷">', '<section class="picker" id="worksheet-filters" aria-label="选择原卷">')
    template = swap(template, """      <div class="picker-row">
        <span class="picker-label" id="subject-label">科目</span>
        <div class="tabs" id="subject-tabs" role="tablist" aria-labelledby="subject-label"></div>
      </div>
""", "")
    template = swap(template, "<span>能力要求</span>", '<span class="skill-heading">考点与能力</span>')
    template = swap(template, "@@STYLE@@", """@@STYLE@@
.worksheet:not(.has-skills) {
  --grid: minmax(0, 1.04fr) minmax(0, .85fr) minmax(0, 1.16fr);
}
.worksheet:not(.has-skills) .skill-heading,
.worksheet:not(.has-skills) .skill-cell { display: none; }
@media (min-width: 731px) and (max-width: 1250px) {
  .worksheet:not(.has-skills) .column-headings { display: grid; }
  .worksheet:not(.has-skills) .question-row { grid-template-columns: var(--grid); }
  .worksheet:not(.has-skills) .question-row .explanation-cell { border-left: 1px solid var(--line); border-top: 0; }
  .worksheet:not(.has-skills) .mobile-label { display: none; }
}
""")
    template = swap(template, "  <main>\n", "  <main>\n" + TEACHER_WORKSPACE)
    return swap(template, "  </main>", '      </div>\n    </div>\n    <footer class="map-footer"><a href="./">学生入口</a></footer>\n  </main>\n' + GRADE_DIALOG)


def teacher_script():
    source = read(SOURCE / "teacher.js")
    source = swap(source, "function titleFor(paper) {", 'function titleFor(paper) {\n  if (paper.locale === "zh-CN") return `${paper.display.domain} · ${paper.display.kind} ${paper.number}（中文版）`;')
    source = swap(source, 'const bank = JSON.parse(document.getElementById("practice-bank").textContent);\n', "")
    source = swap(source, '  cell.append(node("p", "mobile-label", "能力要求"));', '  cell.append(node("p", "mobile-label", "考点与能力"));')
    source = swap(source, '    activePaper.subject, "Grade "', '    mapTeacherSubjectLabel(activePaper.subject), "Grade "')
    source = swap(source, "    activePaper = paper;\n    location.hash = paper.id;", "    onPaperChange();\n    activePaper = paper;\n    location.hash = paper.id;")
    source = swap(source, '  row.append(stem, optionCell, explanation', '  explanation.append(node("div", "map-overlay"));\n  row.append(stem, optionCell, explanation')
    source = swap(source, '  get("worksheet-rows").replaceChildren(sheet);', '  get("worksheet-rows").replaceChildren(sheet);\n  renderedPaper = paper;\n  refreshOverlay();')
    source = swap(source, '  get("instructions").hidden = !activePaper.instructions;\n  rich(get("instructions"), activePaper.instructions);\n  renderWorksheet(activePaper);', '  showWorksheet(activePaper.id);')
    source = swap(source, '''  const subject = activePaper.subject;
  const level = activePaper.difficulty;
  const subjects = [...new Set(bank.papers.map(paper => paper.subject))];
  renderTabs(
    get("subject-tabs"), subjects.map(value => ({ value, label: value })), subject,
    (value, tabs) => activate(
      bank.papers.find(paper => paper.subject === value && paper.difficulty === level)
        || bank.papers.find(paper => paper.subject === value),
      tabs,
    ),
  );
  const inSubject = bank.papers.filter(paper => paper.subject === subject);''', '''  get("worksheet-filters").hidden = !activePaper;
  get("paper-panel").hidden = !activePaper;
  get("share-paper").disabled = !activePaper;
  if (!activePaper) {
    loading += 1;
    renderedPaper = null;
    get("worksheet-rows").replaceChildren();
    get("worksheet-status").textContent = "这个科目和年级暂无原卷。";
    return;
  }
  get("worksheet-rows").closest(".worksheet").classList.toggle("has-skills", activePaper.subject === "Language Usage");
  const level = activePaper.difficulty;
  const inSubject = bank.papers;''')
    source = source[:source.index('window.addEventListener("hashchange"')]
    source += """
let renderedPaper = null;
let loading = 0;
function refreshOverlay() {
  for (const question of renderedPaper?.questions || []) {
    const holder = get("question-" + question.number).querySelector(".map-overlay");
    const content = overlay(question);
    holder.replaceChildren(...(content ? [content] : []));
  }
}

async function showWorksheet(id) {
  const request = ++loading;
  const message = get("worksheet-status");
  message.textContent = "正在加载讲义…";
  get("instructions").hidden = true;
  get("worksheet-rows").replaceChildren();
  renderedPaper = null;
  try {
    const { paper, images } = await loadPaper(id);
    if (request !== loading) return;
    Object.assign(bank.images, images);
    get("instructions").hidden = !paper.instructions;
    rich(get("instructions"), paper.instructions);
    renderWorksheet(paper);
    message.textContent = "";
  } catch (error) {
    if (request === loading) message.textContent = mapMessage(error);
  }
}

function setCatalog(catalog) {
  bank.papers = catalog;
  papers.clear();
  for (const paper of catalog) papers.set(paper.id, paper);
  activePaper = papers.get(location.hash.slice(1)) || papers.get(activePaper?.id)
    || catalog[0] || null;
  render();
}

setCatalog(bank.papers);
return {
  refreshOverlay,
  setCatalog,
  activeId: () => activePaper?.id,
  open(id, writeHash = true) {
    const paper = papers.get(id);
    if (!paper || id === activePaper?.id) return;
    activePaper = paper;
    if (writeHash) location.hash = paper.id;
    render();
  },
};
"""
    return "function startMapWorksheet(bank, loadPaper, overlay, onPaperChange) {\n" + source + "}\nmountMapTeacher();"


def public_config(det_page):
    match = re.search(r"supabase\.createClient\('(https://[^']+)','(eyJ[^']+)'\)", read(det_page))
    if not match:
        raise ValueError("Cannot find the public Supabase connection in the DET page.")
    url, key = match.groups()
    payload = key.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    parts = urlsplit(url)
    if claims.get("role") != "anon" or not re.fullmatch(r"[a-z0-9.-]+", parts.netloc) or parts.path:
        raise ValueError("Only the browser-safe DET anon connection is supported.")
    return {"url": url, "key": key}


def asset_url(name):
    # Pages serves Git's LF-normalized text even in a Windows checkout.
    version = hashlib.sha256(read(SITE / name).encode("utf-8")).hexdigest()[:12]
    return f"{name}?v={version}"


def build(filename, name, title, template, script, config):
    script = '"use strict";\nconst MAP_CONFIG = ' + json.dumps(config) + ";\n" + script
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    teacher = name == "teacher"
    report_origin = "'self' " if teacher else ""
    csp = (
        f"default-src 'none'; script-src 'self' 'sha256-{digest}' https://cdn.jsdelivr.net; "
        f"connect-src {report_origin}{config['url']} {config['url'].replace('https:', 'wss:', 1)}; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'"
    )
    head = f'  <meta http-equiv="Content-Security-Policy" content="{html.escape(csp, quote=True)}">\n'
    head += f'  <meta name="referrer" content="no-referrer">\n  <link rel="stylesheet" href="{asset_url("cloud.css")}">\n'
    template = swap(template, "  <title>", head + "  <title>")
    template = swap(template, "@@STYLE@@", read(SOURCE / f"{name}.css"))
    template = swap(template, "@@TITLE@@", title)
    loader = ""
    if teacher:
        loader = (
            '  <script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.89.0/dist/umd/supabase.js" '
            'integrity="sha384-sddcMIX7Ar6auuLM3TihDPYO6uOeMYsjtmZKfi8V83eeqdFWdnpAtk90odEwbXjh" crossorigin="anonymous"></script>\n'
        )
    loader += f'  <script src="{asset_url("cloud.js")}"></script>\n'
    if teacher:
        loader += f'  <script src="{asset_url("reading/supplement-report.js")}"></script>\n'
    test_module = "assigned-teacher.js" if teacher else "assigned-student.js"
    loader += f'  <script src="{asset_url(test_module)}"></script>\n'
    loader += f'  <script src="{asset_url(name.replace("practice", "student") + "-cloud.js")}"></script>'
    template = swap(template, '  <script id="practice-bank" type="application/json">@@BANK@@</script>', loader)
    template = swap(template, "@@SCRIPT@@", script)
    (SITE / filename).write_text(template, encoding="utf-8", newline="\n")


def reading_graph():
    source = MAP_MATERIALS / "MAP_能力知识图谱_Reading.html"
    page = read(source if source.exists() else MAP_MATERIALS / "MAP_Reading_能力知识图谱.html")
    teacher_filename = "MAP_本地练习_老师版.html"
    teacher_url = quote(teacher_filename)
    markdown_url = quote("MAP_Reading_能力知识图谱.md")
    teacher_link = f'<a href="{teacher_url}" target="_blank" rel="noopener">'
    markdown_link = f'<a href="{markdown_url}" target="_blank" rel="noopener">'
    for before, after in (
        ("MAP G6 / TEACHER’S READING MAP", "MAP G6 / READING SKILLS"),
        (teacher_link + "查看老师版原卷 ↗</a>", '<a href="../">返回 MAP 在线练习</a>'),
        (markdown_link + "Markdown 版 ↗</a>", '<a href="grade-6.html#/grade/6/skills">Grade 6 补充练习</a>'),
        (f'。也可阅读同文件夹的 <a href="{markdown_url}">Markdown 完整版</a>。', "。"),
        ("依据本地老师版 Reading 整理", "依据 Grade 6 MAP Reading 题库整理"),
        (teacher_link + "老师版原卷</a>", '<a href="../">MAP 在线练习</a>'),
        (f'"sourceName":"{teacher_filename}","sourceHref":"{teacher_url}",', ""),
        ("return DATA.sourceHref+'#'+q.paperId;", "return '../#paper='+encodeURIComponent(q.paperId);"),
    ):
        page = swap(page, before, after)
    return page


def reading_grade_6():
    # Reuse the existing practice UI and published question set from their source.
    corpus = json.loads(read(READING_SOURCE / "data" / "reading6.json"))
    data = {key: corpus[key] for key in ("version", "grades", "modules", "skills", "passages", "questions")}
    if [grade["grade"] for grade in data["grades"] if grade["ready"]] != [6]:
        raise ValueError("The Grade 6 page needs the completed Spectrum Reading Grade 6 corpus.")
    for passage in data["passages"]:
        del passage["originalQuestions"]

    source = READING_SOURCE / "src"
    shell = read(source / "shell.html")
    shell = swap(shell, '<button type="button" class="brand" data-action="levels" aria-label="返回级别选择">',
                 '<a class="brand" href="../" aria-label="返回 MAP 在线练习">')
    shell = swap(shell, '</small></span></button><nav class="steps"', '</small></span></a><nav class="steps"')
    noscript = re.search(r'<noscript>.*?</noscript>', shell).group()
    shell = swap(shell, noscript, '<noscript><p class="noscript">此练习需要启用 JavaScript。</p></noscript>')

    app = read(source / "app.js")
    app = swap(app, "function currentRoute(){const a",
               "function currentRoute(){if(!location.hash)return {view:'map'};const a")
    app = swap(app, '<button class="back-link" type="button" data-action="levels">← 重新选择级别</button>',
               '<a class="back-link" href="../">← 返回 MAP 在线练习</a>')
    app = swap(app, """<a href="'+encodeURI(DATA.mappingFile)+'" target="_blank" rel="noopener">篇章与题型映射 ↗</a>""",
               '<a href="skills.html">能力知识图谱</a>')
    pdf_link = """<a href="'+esc(DATA.book.pdfHref+'#page='+p.pdfPage)+'" target="_blank" rel="noopener" title="PDF 阅读器第 '+p.pdfPage+' 页">原 PDF ↗</a>"""
    app = swap(app, pdf_link, "")
    archive = next(line for line in app.splitlines(keepends=True) if line.startswith("function archiveMarkup(p){"))
    app = swap(app, archive, "")
    app = swap(app, "+archiveMarkup(p)+", "+")
    app = swap(app, "if(b.dataset.archiveSkill){navigate(practiceLink(b.dataset.archiveSkill,b.dataset.archivePage));return;}", "")

    embedded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")
    css = read(source / "styles.css") + "\n.brand { text-decoration: none; }\n"
    return swap(swap(swap(shell, "__STYLES__", css), "__DATA__", embedded), "__APP__", app)


def supplement_page(source, config):
    page = read(source)
    # Replace the offline, same-browser report with the authenticated classroom page.
    start = page.index("const files={en:")
    end = page.index("function go(hash)", start)
    page = page[:start] + page[end:]
    asset = asset_url("reading/supplement-sync.js").removeprefix("reading/")
    page = swap(page, "<script>", f'<script src="{asset}"></script>\n<script>')
    page = swap(page, '<main id="content"', '<div class="wrap toolbar"><a href="../">← MAP</a>'
                '<span id="supplement-sync" class="meta" role="status"></span></div>\n<main id="content"')
    page = swap(page, "'supplement.reading.1/'", "'map-g6/supplement.reading.1/'")
    page = swap(page, "const alias=()=>get('alias','本机学生');", """let tabStudent=get('alias','本机学生');
try {
 tabStudent=sessionStorage.getItem(NS+'alias')||tabStudent;
 if(tabStudent!=='本机学生')sessionStorage.setItem(NS+'alias',tabStudent);
} catch {}
const alias=()=>tabStudent;""")
    page = swap(page, "put('alias',name);closeAlias();", """tabStudent=name;put('alias',name);
 try{sessionStorage.setItem(NS+'alias',name)}catch{}closeAlias();""")
    page = swap(page, "const dateKey=", "const recordProgress=startSupplementSync("
                + json.dumps(config) + ",BOOK,get,prefix);\nconst dateKey=")
    page = swap(page, "put(prefix(rt.l)+'last-read',p.id);",
                "put(prefix(rt.l)+'last-read',p.id);recordProgress(alias(),rt.l,{page:p.id,status:'reading',at:Date.now()});")
    page = swap(page, "pos:run.idx+1,total:run.list.length,at:Date.now(),status});",
                "pos:run.idx+1,total:run.list.length,page:run.q.pages.includes(presentedPage)?presentedPage:run.q.pages[0],at:Date.now(),status});\n"
                " recordProgress(alias(),rt.l,get(prefix(rt.l)+'active'));")
    page = swap(page, "s.choice=Number(t.value);put(qkey(run.q),s);",
                "s.choice=Number(t.value);put(qkey(run.q),s);markActive(run,'working');")
    page = swap(page, "lastRoute=location.hash;shell();",
                "lastRoute=location.hash;shell();\n"
                " if(['skills','library'].includes(rt.v))recordProgress(alias(),rt.l,{status:'selecting',at:Date.now()});")
    page = swap(page, "presentedPage=target.dataset.page;highlight=target.dataset.key;",
                "presentedPage=target.dataset.page;highlight=target.dataset.key;\n"
                "  if(rt.v==='practice'){const run=currentRun();if(run)markActive(run,counts(run).done===run.list.length?'finished':'working')}")
    page = swap(page, "  if(rt.v==='practice'){const r=currentRun();if(r)markActive",
                "  if(rt.v==='read')recordProgress(alias(),rt.l,{page:currentPage().id,status:'reading',at:Date.now()});\n"
                "  if(rt.v==='practice'){const r=currentRun();if(r)markActive")
    page = swap(page, "const old=rt;rt=parse();", """const old=rt;rt=parse();
 if(rt.v==='report'){location.replace('../作答记录-老师登录版本.html#supplement-report');return}
 if(alias()==='本机学生'&&!['teacher','sources'].includes(rt.v)){
  shell();app.replaceChildren();if(!$('#alias-box').open)showAlias();return;
 }""")
    page = swap(page, "const render={library,read,skills:skillPage,practice,result,teacher,sources,report};",
                "const render={library,read,skills:skillPage,practice,result,teacher,sources};")
    page = swap(page, " if(rt.v==='report')fetchPartner();\n", "")
    page = swap(page, " if(t.id==='report-person'){reportPerson=t.value;refreshReport()}\n", "")
    page = swap(page, "window.addEventListener('storage',()=>{if(rt.v==='report'&&!isBridge)refreshReport()});",
                """$('#alias-box').addEventListener('close',()=>{
 if(alias()==='本机学生'&&!['teacher','sources'].includes(rt.v))location.assign('../');
});""")
    page = swap(page, "  if(rt.v==='report'){refreshReport();if(channelToken)$('#progress-bridge')?.contentWindow?.postMessage({type:'supplement-read-progress',token:channelToken},postTarget())}\n", "")
    page = swap(page, "const isBridge=location.hash==='#activity-bridge';\n", "")
    page = swap(page, ",reportPerson='';", ";")
    page = swap(page, "let otherRecords=null,bridgeRequested=false,channelToken='',bridgeTimer=0,lastRoute='';",
                "let lastRoute='';")
    page = swap(page, " if(isBridge)return;\n", "")
    page = swap(page, "if(!isBridge){\n paint();", "paint();")
    page = swap(page, "}else{document.body.hidden=true}", "")
    page = swap(page, """const name=$('#alias-input').value.trim().slice(0,40)||'本机学生';""",
                """const field=$('#alias-input'),name=field.value.trim().slice(0,40);
 if(!name||name==='本机学生'){field.setCustomValidity(tr('请输入学生代号','Enter your student name or code'));field.reportValidity();return}
 """)
    page = swap(page, " if(ev.target.id==='find-reading')", " if(ev.target.id==='alias-input')ev.target.setCustomValidity('');\n if(ev.target.id==='find-reading')")
    return page


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map-materials", type=Path, help="MAP materials directory containing MAP_G6_OCR")
    parser.add_argument("--det-page", type=Path, required=True, help="Path to the existing DET wp.html")
    parser.add_argument("--student-only", action="store_true", help="Build the student entry and Reading resources.")
    args = parser.parse_args()
    if args.map_materials:
        MAP_MATERIALS = args.map_materials.resolve()
        SOURCE = MAP_MATERIALS / "MAP_G6_OCR" / "practice_src"
        READING_SOURCE = MAP_MATERIALS / "Reading-补充阅读及练习"
    config = public_config(args.det_page)
    student_page = (student_template(), student_script())
    reading_pages = {"skills.html": reading_graph(), "grade-6.html": reading_grade_6()}
    supplement_dir = MAP_MATERIALS / "备课-Reading-阅读能力提升讲解"
    for lang, filename in [("en", "07-补充阅读材料-英文原版.html"), ("zh", "08-补充阅读材料-中文翻译版.html")]:
        reading_pages[f"supplement-{lang}.html"] = supplement_page(supplement_dir / filename, config)
    teacher_page = None if args.student_only else (teacher_template(), teacher_script())

    build("index.html", "practice", "MAP 在线练习", *student_page, config)
    reading_site = SITE / "reading"
    reading_site.mkdir(exist_ok=True)
    for name, page in reading_pages.items():
        (reading_site / name).write_text(page, encoding="utf-8", newline="\n")
    if teacher_page:
        build("作答记录-老师登录版本.html", "teacher", "MAP 作答记录 · 老师登录版本", *teacher_page, config)
