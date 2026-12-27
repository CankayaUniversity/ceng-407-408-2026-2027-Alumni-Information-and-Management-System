"use strict";
const each = (sel, fn, root = document) => root.querySelectorAll(sel).forEach(fn);

// Fotoğraf seçilmeden gönderme düğmesi kapalı kalır. Aynı kuralı sunucu da uygular.
each("form[data-foto]", (form) => {
  const input = form.querySelector("input[type=file]");
  const send = form.querySelector("[data-gonder]");
  const preview = form.querySelector("[data-onizleme]");
  const update = () => {
    const file = input.files[0];
    send.disabled = !file;
    if (preview) {
      preview.hidden = !file;
      if (file) preview.src = URL.createObjectURL(file);
    }
  };
  input.addEventListener("change", update);
  update();
});

// Toplu işlem: seçim sayısı ve düğme durumu.
each("form[data-toplu]", (form) => {
  // Satır kutuları form="…" özniteliğiyle bağlıdır, yani formun içinde değil form.elements içindedir.
  const boxes = [...form.elements].filter((el) => el.name === "secim");
  const all = form.querySelector("[data-hepsi]");
  const update = () => {
    const n = boxes.filter((b) => b.checked).length;
    each("[data-secili]", (el) => (el.textContent = n), form);
    each("[data-toplu-dugme]", (el) => (el.disabled = !n), form);
    if (all) { all.checked = n > 0 && n === boxes.length; all.indeterminate = n > 0 && n < boxes.length; }
  };
  if (all) all.addEventListener("change", () => { boxes.forEach((b) => (b.checked = all.checked)); update(); });
  boxes.forEach((b) => b.addEventListener("change", update));
  update();
});

// İl seçilince ilçe listesi.
each("[data-il]", (il) => {
  const form = il.closest("form");
  const ilce = form.querySelector("[data-ilce]");
  const list = document.createElement("datalist");
  list.id = il.id + "-ilceler";
  form.append(list);
  ilce.setAttribute("list", list.id);
  const load = async () => {
    const res = await fetch("/ilceler/?il=" + encodeURIComponent(il.value));
    list.replaceChildren(...(await res.json()).ilceler.map((name) => new Option(name, name)));
  };
  il.addEventListener("change", () => { ilce.value = ""; load(); });
  if (il.value) load();
});

each("[data-otomatik]", (el) => el.addEventListener("change", () => el.form.submit()));
each("form[data-onay]", (form) => form.addEventListener("submit", (e) => { if (!confirm(form.dataset.onay)) e.preventDefault(); }));
