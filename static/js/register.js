// Kayıt sayfası: kurum seçilince logo, renkler ve e-posta ipucu anında değişir;
// öğrenci / öğretim üyesi sekmelerine geçerken seçili kurum korunur.
// Asıl denetim sunucuda yapılır (apps/accounts/institutions.py); bu yalnızca kullanıcıya yardımdır.
(function () {
  const dataEl = document.getElementById("institutions-data");
  const select = document.getElementById("id_institution");
  if (!dataEl || !select) return;

  const institutions = JSON.parse(dataEl.textContent);
  const hint = document.getElementById("email-hint");
  const logo = document.getElementById("brand-logo");
  const brandText = document.getElementById("brand-text");
  const brandName = document.getElementById("brand-name");
  const tabs = document.querySelectorAll(".segmented a");
  const root = document.documentElement;
  const vars = { "--primary": "primary", "--primary-dark": "primary_dark", "--accent": "accent", "--on-primary": "on_primary" };
  const defaults = {};
  Object.keys(vars).forEach((v) => (defaults[v] = getComputedStyle(root).getPropertyValue(v)));

  function apply() {
    const inst = institutions.find((i) => i.code === select.value);

    Object.entries(vars).forEach(([cssVar, key]) =>
      root.style.setProperty(cssVar, inst ? inst[key] : defaults[cssVar])
    );

    const hasLogo = Boolean(inst && inst.logo);
    if (logo) {
      logo.hidden = !hasLogo;
      if (hasLogo) {
        logo.src = inst.logo;
        logo.alt = inst.name;
      }
    }
    if (brandText) brandText.hidden = hasLogo;
    if (brandName) {
      brandName.hidden = !(inst && inst.show_name);
      brandName.textContent = inst ? inst.name : "";
    }

    if (hint) {
      hint.textContent = inst
        ? "E-posta adresiniz " + inst.domains.map((d) => "@" + d).join(" veya ") + " ile bitmelidir."
        : "";
    }

    tabs.forEach((tab) => {
      const url = new URL(tab.href, window.location.href);
      if (inst) url.searchParams.set("kurum", inst.code);
      else url.searchParams.delete("kurum");
      tab.href = url.pathname + url.search;
    });
  }

  select.addEventListener("change", apply);
  apply();
})();
