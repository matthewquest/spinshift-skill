const fs = require("node:fs"),
  vm = require("node:vm"),
  assert = require("node:assert/strict");
const path = require("node:path");
const html = fs.readFileSync(
  path.join(__dirname, "../skills/spinshift/assets/start.html"),
  "utf8",
);
const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];
let focused,
  selected,
  clipboard,
  legacy = false;
const elem = (id, props) => ({
  id,
  value: "",
  dataset: {},
  style: {},
  validity: { badInput: false },
  scrollHeight: 80,
  events: {},
  setAttribute(k, v) {
    this[k] = v;
  },
  getAttribute(k) {
    return this[k];
  },
  get selectedIndex() {
    return this.options.findIndex((o) => o.value === this.value);
  },
  addEventListener(k, f) {
    this.events[k] = f;
  },
  focus() {
    focused = id;
  },
  select() {
    selected = this.value;
  },
  setSelectionRange() {},
  pause() {
    this.paused = true;
  },
  classList: {
    toggle(k, v) {
      this[k] = v;
    },
  },
  ...props,
});
const E = Object.fromEntries(
  [...html.matchAll(/\sid="([^"]+)"/g)].map((m) => [m[1], elem(m[1])]),
);
for (let m of html.matchAll(/<select id="([^"]+)">(.+?)<\/select>/g)) {
  const select = E[m[1]];
  select.options = Array.from(
    m[2].matchAll(/<option value="([^"]+)"/g),
    (opt) => elem(opt[1], { value: opt[1] }),
  );
  select.value = select.options[0].value;
}
const {
  form,
  topic,
  motion,
  language,
  style,
  plan,
  count,
  out,
  status,
  other,
  guestDemo,
  movie,
  ring,
} = E;
const jumps = [...html.matchAll(/data-at="([^"]+)"/g)].map((m) =>
  elem("jump", { dataset: { at: m[1] } }),
);
const navigator = {
  language: "en-US",
  clipboard: { writeText: async (message) => (clipboard = message) },
};
const document = {
  documentElement: {},
  getElementById: (id) => {
    assert(E[id]);
    return E[id];
  },
  querySelectorAll: (q) => (q === ".chapters button" ? jumps : []),
  execCommand: (k) => {
    if (legacy) clipboard = selected;
    return legacy;
  },
};
vm.runInNewContext(js, { document, navigator });
const click = (id) => E[id].events.click();
const submit = () => form.events.submit({ preventDefault() {} });
const cases = [];
function ok(n, value) {
  assert(value, n);
  cases.push(n);
}
(async () => {
  await submit();
  ok("Empty input has no generated prompt", focused === "topic" && !clipboard);
  await click("installCopy");
  ok(
    "English setup prompt",
    clipboard.includes("skills/spinshift") &&
      clipboard.includes("install") &&
      clipboard.includes("back it up"),
  );
  await click("ex2");
  await submit();
  ok("Public skill command", clipboard.includes("$spinshift"));
  ok(
    "One-word topic",
    clipboard.endsWith("Moon phases") &&
      clipboard.includes("rotating carousel") &&
      clipboard.includes("cover to close"),
  );
  const draft = "A comparison of <i>local</i> figures.\nQ1,Q2\n128,99";
  topic.value = draft;
  await submit();
  ok("Verbatim notes with line breaks", clipboard.endsWith(draft));
  await click("ex1");
  await click("ex0");
  await click("restore");
  ok("Restore original material", topic.value === draft);
  await click("ex3");
  ok("Non-round example", topic.value.includes("portrait concert posters"));
  await click("restore");
  const before = out.value;
  await click("poster");
  await click("where");
  ok(
    "Swap posters without touching the draft",
    E.stage.classList.venue &&
      !E.posterDemo.hidden &&
      E.timeCopy.hidden &&
      out.value === before,
  );
  await click("when");
  ok(
    "Go back to the first question",
    E.venueCopy.hidden && !E.stage.classList.venue && !E.timeCopy.hidden,
  );
  await click("manager");
  await click("speed");
  ok(
    "Demo does not change request",
    ring.classList.fast && guestDemo.hidden && out.value === before,
  );
  await click("guest");
  for (let b of jumps) {
    b.events.click();
    movie.events.timeupdate();
    assert(b.classList.active && movie.currentTime < 26.169);
  }
  ok("Video chapters", jumps.length === 4);
  count.value = "0";
  await submit();
  ok("Invalid count", focused === "count" && !out.value);
  count.value = "6";
  language.value = "zh";
  style.value = "Students";
  E.goal.value = "Locals learning to read maps";
  motion.value = "spin";
  plan.checked = true;
  await submit();
  ok(
    "Custom motion, count, language and approval",
    clipboard.includes("6 slides") &&
      clipboard.includes("Chinese") &&
      clipboard.includes("carousel") &&
      clipboard.includes("wait for approval"),
  );
  ok(
    "Audience goal in the prompt",
    clipboard.includes("Locals learning to read maps"),
  );
  await click("editDeck");
  ok("Separate editing goal", !E.goal.value);
  await click("ex0");
  await submit();
  ok(
    "Existing deck isolation",
    clipboard.includes("slide 2") &&
      clipboard.includes("editable copy") &&
      clipboard.includes("within the requested transitions") &&
      !/Chinese|Students|cover to close|approval|6 slides/.test(clipboard),
  );
  await click("lang");
  await click("ex1");
  await submit();
  ok(
    "Chinese copy request",
    clipboard.includes("另存") &&
      clipboard.includes("减少") &&
      !clipboard.includes("10 页"),
  );
  await click("newDeck");
  ok(
    "New deck state restored",
    topic.value === draft &&
      E.goal.value === "Locals learning to read maps" &&
      count.value === "6" &&
      language.value === "zh" &&
      plan.checked &&
      motion.value === "spin",
  );
  language.value = "other";
  await submit();
  ok("Missing language", focused === "other" && !out.value);
  other.value = "Русский";
  motion.value = "low";
  navigator.clipboard = null;
  await submit();
  ok(
    "No clipboard access",
    selected.includes("Русский") &&
      selected.includes("减少动态") &&
      status.textContent.includes("Ctrl+C"),
  );
  legacy = true;
  await submit();
  ok(
    "Legacy copy fallback",
    clipboard === out.value && status.textContent.includes("已复制"),
  );
  form.events.reset({ preventDefault() {} });
  ok(
    "Reset in new mode",
    !topic.value && !out.value && motion.value === "auto" && !count.value,
  );
  await click("editDeck");
  ok(
    "Edit remains after resetting new mode",
    topic.value.includes("减少") && !out.value.includes("6 页"),
  );
  await click("newDeck");
  topic.value = "月相";
  await submit();
  ok(
    "中文默认转盘",
    clipboard.includes("旋入同一主位") && clipboard.endsWith("月相"),
  );
  const str = "我只需要 3 页中文，保留原始数据，不旋转。";
  await click("newDeck");
  topic.value = str;
  await submit();
  ok(
    "No forced choices",
    clipboard.endsWith(str) && !/英文|10 页|转盘/.test(clipboard),
  );
  console.log("Passed", cases.length, "page-logic cases");
})();
