const $ = (id) => document.getElementById(id);

async function api(path, method = "GET", body) {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body && JSON.stringify(body),
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  const detail = Array.isArray(data.detail)
    ? data.detail.map(describe).join(". ")
    : data.detail;
  throw new Error(detail || "The server could not complete the request");
}

const label = (field) => {
  const words = String(field).replace(/_/g, " ").replace("isbn", "ISBN");
  return words[0].toUpperCase() + words.slice(1);
};

// Turns one validation error from the API into a readable sentence.
function describe(error) {
  if (error.type === "string_too_short") return `${label(error.loc.at(-1))} is required`;
  if (error.type === "value_error" && error.msg.startsWith("Value error, ")) {
    return error.msg.replace("Value error, ", "");
  }
  return `${label(error.loc.at(-1))}: ${error.msg}`;
}

const day = (iso) =>
  new Date(`${iso}T00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

// Text is always inserted with textContent, never as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const views = {
  loans: {
    add: "Lend a book",
    columns: ["Book", "Member", "Borrowed", "Due", "Returned", "Fine#"],
    load: () => api(`/loans?status=${$("status").value}`),
    empty: "No loans here.",
    cells: (l) => [
      l.book_title,
      l.member_name,
      day(l.borrowed_on),
      l.overdue ? el("span", { className: "alert" }, `${day(l.due_on)} (overdue)`) : day(l.due_on),
      l.returned_on ? day(l.returned_on) : "–",
      Number(l.fine).toFixed(2),
    ],
    actions: (l) => (l.returned_on ? [] : [["Return", () => returnBook(l)]]),
    form: lendForm,
  },
  books: {
    add: "Add book",
    search: "Search title, author, category or ISBN",
    columns: ["Title", "Author", "Category", "ISBN", "Available#"],
    load: () => api(`/books?search=${encodeURIComponent($("search").value)}`),
    empty: "No books found.",
    cells: (b) => [b.title, b.author, b.category || "–", b.isbn, `${b.available_copies} of ${b.total_copies}`],
    actions: (b) => [["Edit", () => bookForm(b)], ["Delete", () => remove("books", b.id, b.title)]],
    form: () => bookForm(),
  },
  members: {
    add: "Add member",
    search: "Search name, student number or email",
    columns: ["Name", "Student number", "Email", "Status", "Books borrowed#"],
    load: () => api(`/members?search=${encodeURIComponent($("search").value)}`),
    empty: "No members found.",
    cells: (m) => [m.name, m.student_number, m.email, m.active ? "Active" : "Inactive", m.books_borrowed],
    actions: (m) => [["Edit", () => memberForm(m)], ["Delete", () => remove("members", m.id, m.name)]],
    form: () => memberForm(),
  },
};

let current = "loans";
let latest = 0;

async function refresh() {
  const view = views[current];
  const request = ++latest;
  try {
    const [stats, items] = await Promise.all([api("/dashboard"), view.load()]);
    if (request !== latest) return; // a newer search has already started
    showStats(stats);
    $("head").replaceChildren(
      el("tr", {},
        ...view.columns.map((c) => el("th", { className: c.endsWith("#") ? "num" : "" }, c.replace("#", ""))),
        el("th", { ariaLabel: "Actions" })),
    );
    $("rows").replaceChildren(...items.map((item) => row(view, item)));
    $("empty").textContent = view.empty;
    $("empty").hidden = items.length > 0;
  } catch (error) {
    toast(error.message);
  }
}

function row(view, item) {
  const cells = view.cells(item).map((value, i) =>
    el("td", { className: view.columns[i].endsWith("#") ? "num" : "" }, value));
  const buttons = view.actions(item).map(([text, onclick]) => el("button", { onclick }, text));
  return el("tr", {}, ...cells, el("td", { className: "row-actions" }, ...buttons));
}

function showStats(s) {
  const items = [["Titles", s.titles], ["Copies", s.copies], ["Members", s.members],
    ["On loan", s.on_loan], ["Overdue", s.overdue]];
  $("stats").replaceChildren(...items.map(([name, value]) =>
    el("div", {}, el("dt", {}, name),
      el("dd", { className: name === "Overdue" && value ? "alert" : "" }, value))));
}

function show(name) {
  current = name;
  const view = views[name];
  document.querySelectorAll("nav button").forEach((b) => {
    if (b.dataset.view === name) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $("search").value = "";
  $("search").hidden = !view.search;
  $("search").placeholder = view.search || "";
  $("search").ariaLabel = view.search || "";
  $("status").hidden = name !== "loans";
  $("add").textContent = view.add;
  refresh();
}

// ---------- Forms ----------

function openForm({ title, save, fields, submit, done }) {
  $("dialog-title").textContent = title;
  $("save").textContent = save;
  $("form-error").textContent = "";
  $("fields").replaceChildren(...fields);
  $("form").onsubmit = async (event) => {
    event.preventDefault();
    $("save").disabled = true;
    try {
      await submit(new FormData($("form")));
      $("dialog").close();
      toast(done);
      refresh();
    } catch (error) {
      $("form-error").textContent = error.message;
    } finally {
      $("save").disabled = false;
    }
  };
  $("dialog").showModal();
}

const input = (name, text, value = "", type = "text") =>
  el("label", {}, text, el("input", { name, type, value }));

function bookForm(book) {
  openForm({
    title: book ? "Edit book" : "Add book",
    save: "Save book",
    done: "Book saved",
    fields: [
      input("title", "Title", book?.title),
      input("author", "Author", book?.author),
      input("isbn", "ISBN", book?.isbn),
      input("category", "Category (optional)", book?.category),
      input("total_copies", "Total copies", book?.total_copies ?? 1, "number"),
    ],
    submit: (data) =>
      api(book ? `/books/${book.id}` : "/books", book ? "PUT" : "POST", Object.fromEntries(data)),
  });
}

function memberForm(member) {
  const active = el("input", { name: "active", type: "checkbox", checked: member?.active ?? true });
  openForm({
    title: member ? "Edit member" : "Add member",
    save: "Save member",
    done: "Member saved",
    fields: [
      input("name", "Name", member?.name),
      input("student_number", "Student number", member?.student_number),
      input("email", "Email", member?.email, "email"),
      el("label", { className: "check" }, active, "Active (can borrow books)"),
    ],
    submit: (data) =>
      api(member ? `/members/${member.id}` : "/members", member ? "PUT" : "POST",
        { ...Object.fromEntries(data), active: active.checked }),
  });
}

async function lendForm() {
  try {
    const [books, members] = await Promise.all([api("/books"), api("/members")]);
    const available = books.filter((b) => b.available_copies > 0);
    const borrowers = members.filter((m) => m.active);
    if (!available.length || !borrowers.length) {
      toast("Lending needs an available book and an active member");
      return;
    }
    const select = (name, text, options) =>
      el("label", {}, text, el("select", { name }, ...options.map(([value, t]) => el("option", { value }, t))));
    openForm({
      title: "Lend a book",
      save: "Lend book",
      done: "Book lent",
      fields: [
        select("book_id", "Book", available.map((b) => [b.id, `${b.title} (${b.available_copies} available)`])),
        select("member_id", "Member", borrowers.map((m) => [m.id, `${m.name} (${m.student_number})`])),
      ],
      submit: (data) => api("/loans", "POST", Object.fromEntries(data)),
    });
  } catch (error) {
    toast(error.message);
  }
}

async function returnBook(loan) {
  try {
    const result = await api(`/loans/${loan.id}/return`, "POST");
    const fine = Number(result.fine);
    toast(fine ? `Returned late. Fine: ${fine.toFixed(2)}` : "Book returned");
  } catch (error) {
    toast(error.message);
  }
  refresh();
}

async function remove(kind, id, name) {
  if (!confirm(`Delete “${name}”?`)) return;
  try {
    await api(`/${kind}/${id}`, "DELETE");
    toast(`Deleted “${name}”`);
  } catch (error) {
    toast(error.message);
  }
  refresh();
}

let toastTimer;
function toast(message) {
  $("toast").textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").textContent = ""), 5000);
}

let searchTimer;
$("search").oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(refresh, 200);
};
$("status").onchange = refresh;
$("add").onclick = () => views[current].form();
$("cancel").onclick = () => $("dialog").close();
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => show(b.dataset.view)));
show("loans");
